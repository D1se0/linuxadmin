"""Pruebas de integración REALES: crean usuarios, grupos, discos loop, ACL... y lo limpian todo. Requieren root."""
import grp
import json
import os
import pwd
import stat
import subprocess
import tarfile
import time
import unittest

from tests.common import *  # noqa
from linuxadmin import backup, core, disk, distro, lab, perms, reports, search, security, system, users
from linuxadmin.core import AdminError


@needs_root
class TestUserLifecycle(Base):
    def test_create_full_attributes(self):
        r = self.mkuser("lat_full", full_name="Prueba Completa", password="Abc#12345xyz", shell="/bin/sh", groups=["lat_ga", "lat_gb"],
                        primary_group="lat_gp", expire_date="2031-05-20", force_change=True, max_days=60, min_days=1, warn_days=7,
                        home_mode="750", sudo=True)
        p = pwd.getpwnam("lat_full")
        self.assertEqual(p.pw_shell, "/bin/sh")
        self.assertEqual(p.pw_gecos, "Prueba Completa")
        self.assertEqual(grp.getgrgid(p.pw_gid).gr_name, "lat_gp")
        self.assertTrue(os.path.isdir(p.pw_dir))
        self.assertEqual(stat.S_IMODE(os.stat(p.pw_dir).st_mode), 0o750)
        u = users.get_user("lat_full")
        self.assertIn("lat_ga", u.groups)
        self.assertIn("lat_gb", u.groups)
        self.assertIn(distro.current().admin_group, u.groups)
        self.assertEqual(u.expire_date, "2031-05-20")
        self.assertEqual(u.max_days, 60)
        self.assertEqual(u.min_days, 1)
        self.assertEqual(u.warn_days, 7)
        self.assertEqual(u.last_change, 0)           # forzado a cambiar clave
        self.assertTrue(u.pw_field.startswith("$"))  # hash real
        self.assertEqual(r.password, "Abc#12345xyz")
        self.assertTrue(any("creado" in w for w in r.warnings))

    def test_password_actually_valid(self):
        import crypt  # noqa  (deprecado pero presente en 3.12)
        self.mkuser("lat_pw", password="S3cret!pass:with:colons")
        h = users.get_user("lat_pw").pw_field
        self.assertEqual(crypt.crypt("S3cret!pass:with:colons", h), h)
        self.assertNotEqual(crypt.crypt("otra", h), h)
        users.set_password("lat_pw", "Nueva#Clave99", snapshot=False)
        h2 = users.get_user("lat_pw").pw_field
        self.assertEqual(crypt.crypt("Nueva#Clave99", h2), h2)

    def test_generated_password_returned_and_works(self):
        import crypt
        r = self.mkuser("lat_gen", generate_password=True)
        self.assertGreaterEqual(len(r.password), 12)
        h = users.get_user("lat_gen").pw_field
        self.assertEqual(crypt.crypt(r.password, h), h)

    def test_no_password_user_is_not_passwordless(self):
        self.mkuser("lat_nopw")
        u = users.get_user("lat_nopw")
        self.assertFalse(u.no_password)
        self.assertTrue(u.pw_field.startswith("!"))

    def test_lock_unlock_cycle(self):
        self.mkuser("lat_lock", password="Abc#12345xyz")
        self.assertEqual(users.get_user("lat_lock").status, "activa")
        users.lock_user("lat_lock", snapshot=False)
        u = users.get_user("lat_lock")
        self.assertEqual(u.status, "bloqueada")
        self.assertTrue(u.locked)
        self.assertTrue(u.pw_field.startswith("!$"))
        self.assertEqual(u.expire_day, users.LOCK_EXPIRE_DAY)
        chage = core.run(["chage", "-l", "lat_lock"], root=True).out
        self.assertIn("Jan 02, 1970", chage)
        users.unlock_user("lat_lock", snapshot=False)
        u = users.get_user("lat_lock")
        self.assertEqual(u.status, "activa")
        self.assertFalse(u.pw_field.startswith("!"))
        self.assertIn("never", core.run(["chage", "-l", "lat_lock"], root=True).out.split("Account expires")[1].splitlines()[0])

    def test_lock_password_only_keeps_expiry(self):
        self.mkuser("lat_lockp", password="Abc#12345xyz", expire_date="2035-01-01")
        users.lock_user("lat_lockp", full=False, snapshot=False)
        u = users.get_user("lat_lockp")
        self.assertTrue(u.locked)
        self.assertEqual(u.expire_date, "2035-01-01")
        users.unlock_user("lat_lockp", snapshot=False)
        self.assertEqual(users.get_user("lat_lockp").expire_date, "2035-01-01")

    def test_cannot_unlock_passwordless(self):
        self.mkuser("lat_unl")
        users.lock_user("lat_unl", snapshot=False)
        # sin contraseña real: desbloquear debe funcionar sin dejar cuenta vacía o advertir
        try:
            users.unlock_user("lat_unl", snapshot=False)
        except AdminError as e:
            self.assertIn("sin", str(e).lower())
        self.assertFalse(users.get_user("lat_unl").no_password)

    def test_lock_kills_sessions(self):
        self.mkuser("lat_kill", password="Abc#12345xyz")
        proc = subprocess.Popen(["sudo", "-u", "lat_kill", "sleep", "300"])
        time.sleep(0.5)
        self.assertTrue(users.user_processes("lat_kill"))
        users.lock_user("lat_kill", kill_sessions=True, snapshot=False)
        proc.wait(timeout=5)
        self.assertEqual(users.user_processes("lat_kill"), [])

    def test_delete_with_home_and_backup(self):
        self.mkuser("lat_del", password="Abc#12345xyz")
        home = users.get_user("lat_del").home
        with open(os.path.join(home, "datos.txt"), "w") as fh:
            fh.write("importante")
        bk = os.path.join(self.tmp, "bk")
        msg = users.delete_user("lat_del", remove_home=True, backup_home=bk, snapshot=False)
        self.assertFalse(users.user_exists("lat_del"))
        self.assertFalse(os.path.exists(home))
        tars = os.listdir(bk)
        self.assertEqual(len(tars), 1)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(bk, tars[0])).st_mode), 0o600)
        with tarfile.open(os.path.join(bk, tars[0])) as t:
            self.assertTrue(any(m.name.endswith("datos.txt") for m in t.getmembers()))
        self.assertIn("copia del home", msg)

    def test_delete_keep_home(self):
        self.mkuser("lat_delk")
        home = users.get_user("lat_delk").home
        users.delete_user("lat_delk", remove_home=False, snapshot=False)
        self.assertFalse(users.user_exists("lat_delk"))
        self.assertTrue(os.path.isdir(home))
        sh("rm", "-rf", home)

    def test_delete_kills_processes_and_cron(self):
        self.mkuser("lat_delp", password="Abc#12345xyz")
        proc = subprocess.Popen(["sudo", "-u", "lat_delp", "sleep", "300"])
        time.sleep(0.4)
        users.delete_user("lat_delp", kill=True, snapshot=False)
        proc.wait(timeout=5)
        self.assertFalse(users.user_exists("lat_delp"))

    def test_protected_deletions(self):
        for who in ("root",):
            with self.assertRaises(AdminError):
                users.delete_user(who)
            with self.assertRaises(AdminError):
                users.lock_user(who)
        with self.assertRaises(AdminError):
            users.delete_user("daemon")      # cuenta de sistema sin force
        with self.assertRaises(AdminError):
            users.delete_user("lat_noexiste")
        self.assertTrue(users.user_exists("root"))

    def test_rename_user(self):
        self.mkuser("lat_old", password="Abc#12345xyz")
        users.rename_user("lat_old", "lat_new")
        self.assertFalse(users.user_exists("lat_old"))
        u = users.get_user("lat_new")
        self.assertEqual(u.home, "/home/lat_new")
        self.assertTrue(os.path.isdir("/home/lat_new"))
        self.assertTrue(users.group_exists("lat_new"))
        with self.assertRaises(AdminError):
            users.rename_user("lat_new", "Bad Name")

    def test_modify_attributes(self):
        self.mkuser("lat_mod")
        users.modify("lat_mod", shell="/bin/sh", comment="Nuevo: nombre", uid=48123, expire="2040-02-02", snapshot=False)
        p = pwd.getpwnam("lat_mod")
        self.assertEqual((p.pw_shell, p.pw_uid), ("/bin/sh", 48123))
        self.assertNotIn(":", p.pw_gecos)
        self.assertEqual(users.get_user("lat_mod").expire_date, "2040-02-02")
        users.modify("lat_mod", expire="", snapshot=False)
        self.assertEqual(users.get_user("lat_mod").expire_date, "nunca")
        with self.assertRaises(AdminError):
            users.modify("lat_mod", shell="/no/existe")
        with self.assertRaises(AdminError):
            users.modify("lat_mod", uid=0)        # UID de root
        with self.assertRaises(AdminError):
            users.modify("lat_mod")               # sin cambios
        with self.assertRaises(AdminError):
            users.modify("lat_mod", expire="2040-99-99")

    def test_groups_add_remove(self):
        self.mkuser("lat_grp")
        users.add_to_groups("lat_grp", ["lat_x1", "lat_x2"], create_missing=True)
        self.assertEqual(set(users.get_user("lat_grp").groups) >= {"lat_x1", "lat_x2"}, True)
        users.remove_from_group("lat_grp", "lat_x1")
        self.assertNotIn("lat_x1", users.get_user("lat_grp").groups)
        with self.assertRaises(AdminError):
            users.remove_from_group("lat_grp", "lat_grp")   # grupo principal
        with self.assertRaises(AdminError):
            users.add_to_groups("lat_grp", ["lat_inexistente"])

    def test_aging_and_force_change(self):
        self.mkuser("lat_age", password="Abc#12345xyz")
        users.set_aging("lat_age", max_days=45, min_days=2, warn_days=9, inactive_days=5)
        u = users.get_user("lat_age")
        self.assertEqual((u.max_days, u.min_days, u.warn_days, u.inactive_days), (45, 2, 9, 5))
        users.force_password_change("lat_age")
        self.assertEqual(users.get_user("lat_age").last_change, 0)
        self.assertIn("password must be changed", users.aging_report("lat_age").lower())

    def test_expired_status(self):
        self.mkuser("lat_exp", password="Abc#12345xyz")
        users.modify("lat_exp", expire="2001-01-01", snapshot=False)
        self.assertEqual(users.get_user("lat_exp").status, "expirada")

    def test_validation_errors(self):
        self.mkuser("lat_dup")
        bad = [users.UserSpec("lat_dup"), users.UserSpec("Bad Name"), users.UserSpec("lat_v1", uid=0), users.UserSpec("lat_v2", shell="/no/shell"),
               users.UserSpec("lat_v3", home="relativo"), users.UserSpec("lat_v4", expire_date="mañana"), users.UserSpec("lat_v5", password="a\nb"),
               users.UserSpec("lat_v6", ssh_key="basura"), users.UserSpec("lat_v7", home_mode="999"), users.UserSpec("lat_v8", groups=["Bad G"]),
               users.UserSpec("lat_v9", primary_group="lat_nogroup", create_groups=False)]
        for spec in bad:
            with self.assertRaises(AdminError, msg=spec.name):
                users.create_user(spec, snapshot=False)
        for n in ("lat_v1", "lat_v2", "lat_v3", "lat_v4", "lat_v5", "lat_v6", "lat_v7", "lat_v8", "lat_v9"):
            self.assertFalse(users.user_exists(n), n)

    def test_system_user_nologin(self):
        self.mkuser("lat_svc", system=True, shell=distro.current().nologin)
        u = users.get_user("lat_svc")
        self.assertTrue(u.is_system)
        self.assertFalse(u.has_login_shell)
        self.assertEqual(u.status, "sin login")

    def test_custom_uid_and_home(self):
        self.mkuser("lat_uid", uid=47001, home=os.path.join(self.tmp, "hh"))
        u = users.get_user("lat_uid")
        self.assertEqual(u.uid, 47001)
        self.assertTrue(os.path.isdir(os.path.join(self.tmp, "hh")))
        with self.assertRaises(AdminError):
            self.mkuser("lat_uid2", uid=47001)

    def test_search_and_listing(self):
        self.mkuser("lat_srch", full_name="Zoquete Raro")
        self.assertEqual([u.name for u in users.search_users("zoquete")], ["lat_srch"])
        self.assertIn("lat_srch", [u.name for u in users.list_users(include_system=False)])
        self.assertNotIn("daemon", [u.name for u in users.list_users(include_system=False)])
        self.assertIn("daemon", [u.name for u in users.list_users(include_system=True)])


@needs_root
class TestGroupsAndSudo(Base):
    def test_group_crud(self):
        users.create_group("lat_g1", gid=47500, snapshot=False)
        self.assertEqual(grp.getgrnam("lat_g1").gr_gid, 47500)
        with self.assertRaises(AdminError):
            users.create_group("lat_g1")
        users.rename_group("lat_g1", "lat_g1b")
        self.assertTrue(users.group_exists("lat_g1b"))
        users.set_group_gid("lat_g1b", 47501)
        self.assertEqual(grp.getgrnam("lat_g1b").gr_gid, 47501)
        users.delete_group("lat_g1b")
        self.assertFalse(users.group_exists("lat_g1b"))

    def test_cannot_delete_primary_or_critical_group(self):
        self.mkuser("lat_pg")
        with self.assertRaises(AdminError):
            users.delete_group("lat_pg")
        with self.assertRaises(AdminError):
            users.delete_group("root")
        with self.assertRaises(AdminError):
            users.delete_group(distro.current().admin_group)

    def test_list_groups_members(self):
        self.mkuser("lat_m1", groups=["lat_lg"])
        g = next(x for x in users.list_groups() if x.name == "lat_lg")
        self.assertEqual(g.members, ["lat_m1"])

    def test_sudo_grant_revoke(self):
        self.mkuser("lat_sd", password="Abc#12345xyz")
        self.assertFalse(users.is_admin("lat_sd"))
        users.grant_sudo("lat_sd", snapshot=False)
        self.assertTrue(users.is_admin("lat_sd"))
        r = core.run(["sudo", "-l", "-U", "lat_sd"], root=True)
        self.assertIn("ALL", r.out)
        users.revoke_sudo("lat_sd")
        self.assertFalse(users.is_admin("lat_sd"))

    def test_sudo_nopasswd_file(self):
        self.mkuser("lat_np", password="Abc#12345xyz")
        users.set_sudo_nopasswd("lat_np", True)
        f = users.sudoers_file("lat_np")
        self.assertTrue(os.path.exists(f))
        self.assertEqual(stat.S_IMODE(os.stat(f).st_mode), 0o440)
        self.assertTrue(core.run(["visudo", "-cf", f]).ok)
        self.assertTrue(any("lat_np" in r for _, r in users.list_sudo_rules()))
        users.set_sudo_nopasswd("lat_np", False)
        self.assertFalse(os.path.exists(f))

    def test_delete_user_removes_sudoers_file(self):
        self.mkuser("lat_np2", password="Abc#12345xyz")
        users.set_sudo_nopasswd("lat_np2", True)
        users.delete_user("lat_np2", snapshot=False)
        self.assertFalse(os.path.exists(users.sudoers_file("lat_np2")))

    def test_sudoers_syntax_never_broken(self):
        r = core.run(["visudo", "-c"], root=True)
        self.assertTrue(r.ok, r.text)


@needs_root
class TestSSH(Base):
    KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl test@host"

    def test_add_key_perms_and_idempotent(self):
        self.mkuser("lat_ssh")
        users.add_ssh_key("lat_ssh", self.KEY)
        users.add_ssh_key("lat_ssh", self.KEY)
        u = users.get_user("lat_ssh")
        ssh = os.path.join(u.home, ".ssh")
        self.assertEqual(stat.S_IMODE(os.stat(ssh).st_mode), 0o700)
        ak = os.path.join(ssh, "authorized_keys")
        self.assertEqual(stat.S_IMODE(os.stat(ak).st_mode), 0o600)
        self.assertEqual(os.stat(ak).st_uid, u.uid)
        self.assertEqual(users.list_ssh_keys("lat_ssh"), [self.KEY])

    def test_generate_keypair(self):
        self.mkuser("lat_ssh2")
        priv, pub = users.generate_ssh_key("lat_ssh2")
        self.assertTrue(os.path.exists(priv))
        self.assertEqual(stat.S_IMODE(os.stat(priv).st_mode), 0o600)
        self.assertTrue(users.valid_ssh_key(pub))
        self.assertEqual(len(users.list_ssh_keys("lat_ssh2")), 1)
        with self.assertRaises(AdminError):
            users.generate_ssh_key("lat_ssh2")  # no sobrescribe

    def test_key_with_shell_metacharacters_is_safe(self):
        self.mkuser("lat_ssh3")
        k = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl $(touch /tmp/lat_pwn);`id`"
        users.add_ssh_key("lat_ssh3", k)
        self.assertFalse(os.path.exists("/tmp/lat_pwn"))
        self.assertEqual(users.list_ssh_keys("lat_ssh3"), [k])

    def test_fix_ssh_dir_perms(self):
        self.mkuser("lat_ssh4")
        u = users.get_user("lat_ssh4")
        users.add_ssh_key("lat_ssh4", self.KEY)
        ssh = os.path.join(u.home, ".ssh")
        os.chmod(ssh, 0o777)
        os.chmod(os.path.join(ssh, "authorized_keys"), 0o666)
        perms.fix_ssh_dir(u.home, u.uid, u.gid)
        self.assertEqual(stat.S_IMODE(os.stat(ssh).st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(ssh, "authorized_keys")).st_mode), 0o600)


@needs_root
class TestDryRun(Base):
    def test_nothing_changes(self):
        n_snap = len(backup.list_snapshots())
        core.State.dry_run = True
        try:
            r = users.create_user(users.UserSpec("lat_dry", generate_password=True, sudo=True, groups=["lat_dryg"]))
            self.assertTrue(r.simulated)
            users.create_group("lat_dryg2")
            users.delete_user("lat_noexiste_dry")
            perms.chmod(self.tmp, "700")
        finally:
            core.State.dry_run = False
        self.assertFalse(users.user_exists("lat_dry"))
        self.assertFalse(users.group_exists("lat_dryg"))
        self.assertFalse(users.group_exists("lat_dryg2"))
        self.assertEqual(len(backup.list_snapshots()), n_snap)
        self.assertEqual(stat.S_IMODE(os.stat(self.tmp).st_mode), 0o755)

    def test_bulk_dry_run(self):
        specs = lab.random_specs(5, "lat_dr")
        core.State.dry_run = True
        try:
            res = lab.bulk_create(specs)
        finally:
            core.State.dry_run = False
        self.assertTrue(all(r["estado"] == "SIMULADO" for r in res))
        self.assertFalse(any(users.user_exists(s.name) for s in specs))


@needs_root
class TestBulk(Base):
    def test_import_120_users_from_csv(self):
        csvp = os.path.join(self.tmp, "masivo.csv")
        lab.generate_csv_for_import(csvp, 120, "lat_b", ["lat_bg1", "lat_bg2", "lat_bg3"], seed=11)
        # añade filas con errores intencionados y una con contraseña dada
        with open(csvp, "a") as fh:
            fh.write("MAL USUARIO,,,,,,,,,no,si,,no,\n")
            fh.write("lat_bconpw,Fija#Clave77,Con Clave,lat_bgx,,,,,2032-01-01,si,no,30,no,\n")
        specs, errs = lab.parse_csv(csvp)
        self.assertEqual(len(specs), 121)
        self.assertEqual(len(errs), 1)
        t0 = time.time()
        out = os.path.join(self.tmp, "res.csv")
        res = lab.bulk_create(specs, results_path=out)
        elapsed = time.time() - t0
        ok = [r for r in res if r["estado"] == "OK"]
        self.assertEqual(len(ok), 121, [r for r in res if r["estado"] != "OK"][:3])
        self.assertLess(elapsed, 120, f"importación demasiado lenta: {elapsed:.1f}s")
        self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o600)
        import csv as _csv
        rows = list(_csv.DictReader(open(out, encoding="utf-8")))
        self.assertEqual(len(rows), 121)
        self.assertTrue(all(r["contrasena"] for r in rows))
        u = users.get_user("lat_bconpw")
        self.assertTrue(u.sudo if hasattr(u, "sudo") else users.is_admin("lat_bconpw"))
        self.assertEqual(u.max_days, 30)
        self.assertEqual(u.expire_date, "2032-01-01")
        self.assertEqual(sum(1 for x in users.list_users(False) if x.name.startswith("lat_b")), 121)
        for g in ("lat_bg1", "lat_bg2", "lat_bg3", "lat_bgx"):
            self.assertTrue(users.group_exists(g))
        # todas con cambio de clave forzado salvo la de contraseña fija
        forced = sum(1 for x in users.list_users(False) if x.name.startswith("lat_b") and x.last_change == 0)
        self.assertGreaterEqual(forced, 100)
        # acciones masivas
        names = [r["usuario"] for r in rows][:30]
        lock = lab.bulk_apply("lock", names)
        self.assertTrue(all(r["estado"] == "OK" for r in lock))
        self.assertTrue(all(users.get_user(n).locked for n in names))
        unl = lab.bulk_apply("unlock", names)
        self.assertTrue(all(r["estado"] == "OK" for r in unl))
        rp = lab.bulk_apply("reset_password", names[:3])
        self.assertTrue(all("nueva contraseña" in r["detalle"] for r in rp))
        bad = lab.bulk_apply("lock", ["lat_noexiste1"])
        self.assertEqual(bad[0]["estado"], "ERROR")
        dele = lab.bulk_apply("delete", [r["usuario"] for r in rows] + ["lat_bconpw"])
        self.assertEqual(sum(r["estado"] == "OK" for r in dele), 121)
        self.assertEqual(sum(1 for x in users.list_users(False) if x.name.startswith("lat_b")), 0)

    def test_import_continues_after_failures(self):
        self.mkuser("lat_pre")
        specs = [users.UserSpec("lat_ok1", generate_password=True), users.UserSpec("lat_pre"), users.UserSpec("lat_ok2", generate_password=True)]
        res = lab.bulk_create(specs)
        self.assertEqual([r["estado"] for r in res], ["OK", "ERROR", "OK"])
        self.assertTrue(users.user_exists("lat_ok2"))

    def test_read_name_list(self):
        p = os.path.join(self.tmp, "names.txt")
        open(p, "w").write("# c\nusuario\nana\nluis,otro\n\nana\n")
        self.assertEqual(lab.read_name_list(p), ["ana", "luis"])


@needs_root
class TestLab(Base):
    def test_random_users_and_clean(self):
        specs = lab.random_specs(15, "lab_", ["lab_gx", "lab_gy"], sudo_pct=100, seed=4, expire_days=30)
        res = lab.bulk_create(specs)
        self.assertEqual(sum(r["estado"] == "OK" for r in res), 15)
        lu = lab.lab_users()
        self.assertEqual(len(lu), 15)
        self.assertTrue(all(users.is_admin(u.name) for u in lu))
        self.assertTrue(all(u.expire_date != "nunca" for u in lu))
        out = lab.clean_lab()
        self.assertEqual(sum(r["estado"] == "OK" for r in out), 15)
        self.assertEqual(lab.lab_users(), [])

    def test_clean_lab_does_not_touch_real_users(self):
        self.mkuser("lat_real", full_name="Persona Real")
        lab.clean_lab()
        self.assertTrue(users.user_exists("lat_real"))

    def test_scenarios(self):
        for key, expected in (("aula", 32), ("web", 7), ("empresa", 28)):
            r = lab.build_scenario(key, prefix="lab_", seed=3)
            self.assertEqual(sum(x["estado"] == "OK" for x in r["results"]), expected, key)
            for path in r["shared"]:
                st = os.stat(path)
                self.assertTrue(st.st_mode & stat.S_ISGID, path)
            lab.clean_lab()
            msgs = lab.remove_scenario(key)
            for path in r["shared"]:
                self.assertFalse(os.path.exists(path))
            for g in r["groups"]:
                self.assertFalse(users.group_exists(g), g)


@needs_root
class TestPermsReal(Base):
    def setUp(self):
        super().setUp()
        self.d = os.path.join(self.tmp, "p")
        os.makedirs(os.path.join(self.d, "sub"), exist_ok=True)
        for p in ("a.txt", "sub/b.txt"):
            with open(os.path.join(self.d, p), "w") as fh:
                fh.write("x")

    def mode(self, rel=""):
        return stat.S_IMODE(os.stat(os.path.join(self.d, rel)).st_mode)

    def test_chmod_forms(self):
        f = os.path.join(self.d, "a.txt")
        perms.chmod(f, "640")
        self.assertEqual(self.mode("a.txt"), 0o640)
        perms.chmod(f, "rwxr-xr-x")
        self.assertEqual(self.mode("a.txt"), 0o755)
        perms.chmod(f, "u-x,g-x,o-rx")
        self.assertEqual(self.mode("a.txt"), 0o640)
        perms.chmod(f, "a=r")
        self.assertEqual(self.mode("a.txt"), 0o444)

    def test_recursive_dirs_vs_files(self):
        perms.chmod(self.d, "700", recursive=True, dirs_only=True)
        self.assertEqual(self.mode(), 0o700)
        self.assertEqual(self.mode("sub"), 0o700)
        self.assertEqual(self.mode("a.txt"), 0o644)          # los ficheros no se tocan
        perms.chmod(self.d, "600", recursive=True, files_only=True)
        self.assertEqual(self.mode("a.txt"), 0o600)
        self.assertEqual(self.mode("sub/b.txt"), 0o600)
        self.assertEqual(self.mode("sub"), 0o700)

    def test_templates(self):
        perms.apply_template(self.d, "privado", True)
        self.assertEqual((self.mode(), self.mode("sub"), self.mode("a.txt")), (0o700, 0o700, 0o600))
        perms.apply_template(self.d, "privado-grupo", True)
        self.assertEqual(self.mode("sub") & 0o7777, 0o2770)
        self.assertEqual(self.mode("a.txt"), 0o660)
        perms.apply_template(self.d, "publico-lectura", True)
        self.assertEqual((self.mode(), self.mode("a.txt")), (0o755, 0o644))
        with self.assertRaises(AdminError):
            perms.apply_template(self.d, "nope")

    def test_all_templates_valid_octal(self):
        for key, name, fm, dm, expl in perms.TEMPLATES:
            self.assertTrue(int(fm, 8) >= 0 and int(dm, 8) >= 0, key)

    def test_chown(self):
        self.mkuser("lat_own")
        perms.chown(self.d, "lat_own", "lat_own", recursive=True)
        self.assertEqual(pwd.getpwuid(os.stat(os.path.join(self.d, "sub/b.txt")).st_uid).pw_name, "lat_own")
        perms.chown(os.path.join(self.d, "a.txt"), None, "root")
        self.assertEqual(grp.getgrgid(os.stat(os.path.join(self.d, "a.txt")).st_gid).gr_name, "root")
        with self.assertRaises(AdminError):
            perms.chown(self.d, "lat_nobody_user", None)
        with self.assertRaises(AdminError):
            perms.chown(self.d, None, "lat_nogroup")
        with self.assertRaises(AdminError):
            perms.chown(self.d, None, None)

    def test_dangerous_recursion_blocked(self):
        for p in ("/", "/etc", "/usr", "/home", "/boot"):
            with self.assertRaises(AdminError, msg=p):
                perms.chmod(p, "777", recursive=True)
            with self.assertRaises(AdminError, msg=p):
                perms.chown(p, "root", None, recursive=True)
            with self.assertRaises(AdminError, msg=p):
                perms.apply_template(p, "privado", True)
        self.assertEqual(stat.S_IMODE(os.stat("/etc").st_mode), 0o755)

    def test_missing_path(self):
        with self.assertRaises(AdminError):
            perms.chmod("/no/existe/xx", "755")

    def test_special_bits(self):
        perms.chmod(os.path.join(self.d, "sub"), "770")
        perms.set_special(os.path.join(self.d, "sub"), setgid=True, sticky=True)
        self.assertEqual(self.mode("sub"), 0o3770)
        perms.set_special(os.path.join(self.d, "sub"), setgid=False, sticky=False)
        self.assertEqual(self.mode("sub"), 0o770)
        perms.set_special(os.path.join(self.d, "a.txt"), setuid=True)
        self.assertTrue(self.mode("a.txt") & 0o4000)

    def test_acl(self):
        if not perms.acl_available():
            self.skipTest("sin ACL")
        self.mkuser("lat_acl")
        f = os.path.join(self.d, "a.txt")
        perms.chmod(f, "600")
        perms.set_acl(f, "u", "lat_acl", "r--")
        acl = "\n".join(perms.get_acl(f))
        self.assertIn("user:lat_acl:r--", acl)
        # efecto real: lat_acl puede leer
        os.chmod(self.tmp, 0o755)
        r = subprocess.run(["sudo", "-u", "lat_acl", "cat", f], capture_output=True, text=True)
        self.assertEqual(r.stdout, "x", r.stderr)
        perms.set_acl(self.d, "u", "lat_acl", "rwx", recursive=True, default=True)
        new = os.path.join(self.d, "nuevo.txt")
        open(new, "w").close()
        self.assertIn("user:lat_acl:rwx", "\n".join(perms.get_acl(new)).replace("#effective", ""))
        perms.remove_acl(self.d, recursive=True)
        self.assertNotIn("user:lat_acl", "\n".join(perms.get_acl(f)))
        with self.assertRaises(AdminError):
            perms.set_acl(f, "u", "lat_acl", "zzz")
        with self.assertRaises(AdminError):
            perms.set_acl(f, "u", "lat_fantasma", "r--")
        with self.assertRaises(AdminError):
            perms.set_acl(f, "g", "lat_fantasma", "r--")

    def test_immutable(self):
        f = os.path.join(self.d, "a.txt")
        try:
            perms.set_immutable(f, True)
        except AdminError as e:
            self.skipTest(f"FS sin chattr: {e}")
        try:
            self.assertIn("i", perms.get_attrs(f))
            with self.assertRaises(PermissionError):
                os.remove(f)
            with self.assertRaises(PermissionError):
                open(f, "w")
        finally:
            perms.set_immutable(f, False)
        os.remove(f)

    def test_audit_path(self):
        w = os.path.join(self.d, "ww.txt")
        open(w, "w").close()
        os.chmod(w, 0o666)
        s = os.path.join(self.d, "suid")
        open(s, "w").close()
        os.chmod(s, 0o4755)
        dd = os.path.join(self.d, "wd")
        os.mkdir(dd)
        os.chmod(dd, 0o777)
        res = perms.audit_path(self.d)
        self.assertIn(w, res["Escribibles por cualquiera (world-writable)"])
        self.assertIn(s, res["Archivos SETUID"])
        self.assertIn(dd, res["Carpetas escribibles por todos SIN sticky"])
        os.chmod(dd, 0o1777)
        self.assertNotIn(dd, perms.audit_path(self.d)["Carpetas escribibles por todos SIN sticky"])

    def test_orphan_detection(self):
        self.mkuser("lat_orph")
        f = os.path.join(self.d, "huerfano")
        open(f, "w").close()
        perms.chown(f, "lat_orph", None)
        users.delete_user("lat_orph", snapshot=False)
        self.assertIn(f, perms.audit_path(self.d)["Sin propietario válido (huérfanos)"])


@needs_root
class TestSearchReal(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.root = os.path.join(cls.tmp, "tree")
        os.makedirs(os.path.join(cls.root, "a/b"))
        os.makedirs(os.path.join(cls.root, "vacia"))
        now = time.time()
        cls.files = {}
        spec = {"peque.txt": 10, "medio.log": 5000, "grande.iso": 3 * 1024 * 1024, "a/FOTO.JPG": 20000, "a/b/otro.log": 100, "a/b/enorme.bak": 8 * 1024 * 1024,
                "vacio.txt": 0, "a/dup1.bin": 4096, "a/b/dup2.bin": 4096, "dup3.bin": 4096, "casi.bin": 4096}
        ages = {"peque.txt": 0, "medio.log": 10, "grande.iso": 400, "a/FOTO.JPG": 40, "a/b/otro.log": 2, "a/b/enorme.bak": 1000, "vacio.txt": 5}
        for rel, size in spec.items():
            p = os.path.join(cls.root, rel)
            with open(p, "wb") as fh:
                if os.path.basename(rel).startswith("dup"):
                    fh.write(b"D" * size)
                elif rel == "casi.bin":
                    fh.write(b"D" * (size - 1) + b"E")
                else:
                    fh.truncate(size)
            if rel in ages:
                t = now - ages[rel] * 86400
                os.utime(p, (t, t))
            cls.files[rel] = (p, size)
        os.symlink("/no/existe/destino", os.path.join(cls.root, "roto"))
        os.symlink(os.path.join(cls.root, "peque.txt"), os.path.join(cls.root, "bueno"))
        with open(os.path.join(cls.root, "a/b/clave.conf"), "w") as fh:
            fh.write("linea uno\npassword=SECRETO123\nlinea tres\n")

    def q(self, **kw):
        kw.setdefault("paths", [self.root])
        return search.FindQuery(**kw)

    def names(self, hits):
        return sorted(os.path.relpath(h.path, self.root) for h in hits)

    def run_q(self, **kw):
        hits, _ = search.execute(self.q(**kw))
        return hits

    def test_by_size(self):
        self.assertEqual(self.names(self.run_q(ftype="f", min_size=1024 * 1024)), ["a/b/enorme.bak", "grande.iso"])
        small = self.names(self.run_q(ftype="f", max_size=100))
        self.assertIn("a/b/otro.log", small)
        self.assertIn("vacio.txt", small)
        self.assertNotIn("medio.log", small)
        mid = self.names(self.run_q(ftype="f", min_size=5000, max_size=5000))
        self.assertEqual(mid, ["medio.log"])      # límites exactos en bytes

    def test_size_boundaries_exact(self):
        self.assertIn("medio.log", self.names(self.run_q(ftype="f", min_size=5000)))
        self.assertNotIn("medio.log", self.names(self.run_q(ftype="f", min_size=5001)))
        self.assertIn("medio.log", self.names(self.run_q(ftype="f", max_size=5000)))
        self.assertNotIn("medio.log", self.names(self.run_q(ftype="f", max_size=4999)))

    def test_by_name_case_insensitive(self):
        self.assertEqual(self.names(self.run_q(names=["*.jpg"])), ["a/FOTO.JPG"])
        self.assertEqual(self.names(self.run_q(names=["*.log", "*.bak"], ftype="f")), ["a/b/enorme.bak", "a/b/otro.log", "medio.log"])

    def test_by_age(self):
        self.assertEqual(self.names(self.run_q(ftype="f", older_days=300)), ["a/b/enorme.bak", "grande.iso"])
        recent = self.names(self.run_q(ftype="f", newer_days=3, names=["*.log"]))
        self.assertEqual(recent, ["a/b/otro.log"])

    def test_empty_and_type(self):
        e = self.names(self.run_q(empty=True))
        self.assertIn("vacia", e)
        self.assertIn("vacio.txt", e)
        self.assertEqual(self.names(self.run_q(ftype="d")), [".", "a", "a/b", "vacia"])
        self.assertEqual(sorted(h.ftype for h in self.run_q(ftype="l")), ["l", "l"])

    def test_by_user_perm_depth(self):
        self.mkuser("lat_sown")
        p = self.files["peque.txt"][0]
        os.chown(p, pwd.getpwnam("lat_sown").pw_uid, -1)
        self.assertEqual(self.names(self.run_q(user="lat_sown")), ["peque.txt"])
        os.chmod(self.files["medio.log"][0], 0o666)
        self.assertEqual(self.names(self.run_q(perm="-0002", ftype="f")), ["medio.log"])
        self.assertEqual(self.names(self.run_q(perm="666", ftype="f")), ["medio.log"])
        os.chmod(self.files["medio.log"][0], 0o644)
        shallow = self.names(self.run_q(ftype="f", max_depth=1))
        self.assertNotIn("a/b/otro.log", shallow)
        self.assertIn("peque.txt", shallow)

    def test_exclude(self):
        hits = self.run_q(ftype="f", exclude=[os.path.join(self.root, "a")])
        self.assertTrue(all("/a/" not in h.path for h in hits))
        self.assertIn("peque.txt", self.names(hits))

    def test_hit_fields_correct(self):
        h = next(x for x in self.run_q(names=["medio.log"]))
        self.assertEqual(h.size, 5000)
        self.assertEqual(h.ftype, "f")
        self.assertEqual(h.user, "root")
        self.assertLess(abs(h.mtime - (time.time() - 10 * 86400)), 5)

    def test_top_files_sorted(self):
        top = search.top_files(self.root, 3)
        self.assertEqual([os.path.basename(h.path) for h in top], ["enorme.bak", "grande.iso", "FOTO.JPG"])
        self.assertEqual(search.total_size(top), 8 * 1024 * 1024 + 3 * 1024 * 1024 + 20000)

    def test_missing_path(self):
        with self.assertRaises(AdminError):
            search.execute(search.FindQuery(paths=["/no/existe/zzz"]))

    def test_duplicates(self):
        groups = search.find_duplicates([self.root], min_size=1000)
        self.assertEqual(len(groups), 1)
        self.assertEqual(sorted(os.path.basename(h.path) for h in groups[0]), ["dup1.bin", "dup2.bin", "dup3.bin"])
        self.assertNotIn("casi.bin", [os.path.basename(h.path) for h in groups[0]])  # mismo tamaño, distinto contenido

    def test_broken_symlinks(self):
        self.assertEqual([os.path.basename(x) for x in search.broken_symlinks(self.root)], ["roto"])

    def test_grep(self):
        res = search.grep_content(self.root, "secreto123")
        self.assertEqual(len(res), 1)
        self.assertIn("clave.conf:2:", res[0])
        self.assertEqual(search.grep_content(self.root, "secreto123", ignore_case=False), [])
        self.assertEqual(len(search.grep_content(self.root, "secreto", include="*.conf")), 1)
        self.assertEqual(search.grep_content(self.root, "x; rm -rf /"), [])

    def test_export_csv(self):
        import csv as _csv
        p = os.path.join(self.tmp, "o.csv")
        hits = self.run_q(ftype="f", names=["*.log"])
        search.export_csv(hits, p)
        rows = list(_csv.reader(open(p, encoding="utf-8")))
        self.assertEqual(len(rows), len(hits) + 1)
        self.assertEqual(rows[0][0], "ruta")

    def test_trash_and_delete(self):
        a = os.path.join(self.tmp, "t1.txt")
        b = os.path.join(self.tmp, "t2.txt")
        for x in (a, b):
            open(x, "w").write("z")
        dest, n = search.move_to_trash([a, b])
        self.assertEqual(n, 2)
        self.assertFalse(os.path.exists(a))
        self.assertEqual(len(os.listdir(dest)), 2)
        shutil_rm = search.delete_paths([dest])
        self.assertEqual(shutil_rm, 1)
        self.assertEqual(search.delete_paths(["/", "/etc"]), 0)  # nunca borra rutas críticas
        self.assertTrue(os.path.isdir("/etc"))

    def test_compress(self):
        out = os.path.join(self.tmp, "c.tar.gz")
        search.compress_paths([self.files["peque.txt"][0], self.files["medio.log"][0]], out)
        with tarfile.open(out) as t:
            self.assertEqual(len(t.getmembers()), 2)

    def test_filename_with_spaces_and_unicode(self):
        p = os.path.join(self.tmp, "ñandú con espacios & raro.txt")
        open(p, "w").write("1")
        hits, _ = search.execute(search.FindQuery(paths=[self.tmp], names=["*ñandú*"]))
        self.assertEqual([h.path for h in hits], [p])


@needs_root
class TestDiskReal(Base):
    def test_overview_functions(self):
        fs = disk.filesystems()
        self.assertTrue(any(f.mount == "/" for f in fs))
        for f in fs:
            self.assertTrue(0 <= f.pct <= 100)
            self.assertEqual(f.total >= f.used, True)
        self.assertTrue(disk.block_devices())
        self.assertTrue(disk.inode_usage())
        self.assertTrue(disk.io_sample(0.2) is not None)

    def test_dir_usage_matches_du(self):
        d = os.path.join(self.tmp, "u")
        os.makedirs(os.path.join(d, "x"))
        with open(os.path.join(d, "x", "f"), "wb") as fh:
            fh.write(os.urandom(300 * 1024))
        rows = disk.dir_usage(d, 1)
        self.assertEqual(rows[0][1], d)
        self.assertGreaterEqual(rows[0][0], 300 * 1024)
        self.assertEqual(rows[1][1], os.path.join(d, "x"))
        with self.assertRaises(AdminError):
            disk.dir_usage("/no/existe")

    def test_format_protections(self):
        for dev in ("/dev/sda", "/dev/sda1", "/dev/sda2", "/dev/sda3", "/dev/mapper/ubuntu--vg-ubuntu--lv", "/dev/sr0", "/dev/null", "/no/dev"):
            with self.assertRaises(AdminError, msg=dev):
                disk.format_device(dev, "ext4")
        with self.assertRaises(AdminError):
            disk.umount("/")
        with self.assertRaises(AdminError):
            disk.umount("/boot")
        with self.assertRaises(AdminError):
            disk.mount_device("/dev/loop99", "relativo")
        with self.assertRaises(AdminError):
            disk.fill_filesystem("/", 50)     # solo laboratorio bajo /mnt
        with self.assertRaises(AdminError):
            disk.fill_filesystem("/mnt/lab-x", 200)

    def test_loop_lab_full_lifecycle(self):
        lab_ = disk.create_loop_lab(32, "ext4", "LATTEST", name="lat-lab1")
        try:
            self.assertTrue(os.path.exists(lab_.image))
            self.assertTrue(disk.is_mounted(lab_.mountpoint))
            fs = next(f for f in disk.filesystems() if f.mount == lab_.mountpoint)
            self.assertEqual(fs.fstype, "ext4")
            self.assertTrue(24 * 1024 * 1024 < fs.total <= 32 * 1024 * 1024, fs.total)   # ext4 reserva metadatos
            devs = [d for d in disk.block_devices() if d.path == lab_.device]
            self.assertEqual(devs[0].label, "LATTEST")
            self.assertEqual(devs[0].mount, lab_.mountpoint)
            self.assertIn(lab_.device, [l.device for l in disk.list_loop_labs()])
            # rellenar y comprobar porcentaje
            disk.fill_filesystem(lab_.mountpoint, 60)
            fs = next(f for f in disk.filesystems() if f.mount == lab_.mountpoint)
            self.assertGreaterEqual(fs.pct, 55)
            self.assertLessEqual(fs.pct, 70)
            # el buscador ve el fichero de relleno
            top = search.top_files(lab_.mountpoint, 1)
            self.assertTrue(top[0].path.endswith(".bin"))
            # no se puede formatear montado
            with self.assertRaises(AdminError):
                disk.format_device(lab_.device, "ext4")
            # fsck exige desmontar
            with self.assertRaises(AdminError):
                disk.fsck(lab_.device)
            # fstab: entrada válida con UUID en un fichero temporal
            tf = os.path.join(self.tmp, "fstab")
            open(tf, "w").write("# test\nUUID=0000-0000 /boot/efi vfat defaults 0 1\n")
            line = disk.add_fstab_entry(lab_.device, "/mnt/lat-extra", "ext4", "defaults,nofail", fstab=tf)
            self.assertIn("UUID=", line)
            self.assertIn("/mnt/lat-extra", open(tf).read())
            with self.assertRaises(AdminError):
                disk.add_fstab_entry(lab_.device, "/mnt/lat-extra", "ext4", fstab=tf)   # duplicado
            with self.assertRaises(AdminError):
                disk.add_fstab_entry(lab_.device, "relativo", "ext4", fstab=tf)
            # desmontar / fsck / reformatear / remontar
            disk.umount(lab_.mountpoint)
            self.assertFalse(disk.is_mounted(lab_.mountpoint))
            rc, out = disk.fsck(lab_.device)
            self.assertEqual(rc, 0, out)
            disk.format_device(lab_.device, "ext4", "OTRA")
            disk.mount_device(lab_.device, lab_.mountpoint)
            fs = next(f for f in disk.filesystems() if f.mount == lab_.mountpoint)
            self.assertLess(fs.pct, 10)       # reformateado: vacío
            self.assertEqual([d.label for d in disk.block_devices() if d.path == lab_.device], ["OTRA"])
        finally:
            disk.destroy_loop_lab(lab_)
        self.assertFalse(os.path.exists(lab_.image))
        self.assertFalse(os.path.exists(lab_.mountpoint))
        self.assertNotIn(lab_.device, [l.device for l in disk.list_loop_labs()])

    def test_loop_other_filesystems(self):
        for fs in ("ext3", "xfs", "btrfs"):
            if fs not in disk.available_fs():
                continue
            size = 320 if fs in ("xfs", "btrfs") else 32
            l = disk.create_loop_lab(size, fs, "T", name=f"lat-lab-{fs}")
            try:
                self.assertEqual(next(f for f in disk.filesystems() if f.mount == l.mountpoint).fstype, fs)
                with open(os.path.join(l.mountpoint, "x"), "w") as fh:
                    fh.write("ok")
            finally:
                disk.destroy_loop_lab(l)

    def test_loop_lab_invalid_args(self):
        with self.assertRaises(AdminError):
            disk.create_loop_lab(1, "ext4")
        with self.assertRaises(AdminError):
            disk.create_loop_lab(32, "zfs-inventado")

    def test_fstab_read_and_verify(self):
        rows = disk.read_fstab()
        self.assertTrue(rows)
        ok, msg = disk.verify_fstab()
        self.assertIsInstance(ok, bool)

    def test_cleanup_candidates_and_apply_safe(self):
        cands = disk.cleanup_candidates()
        self.assertTrue(all(c.size >= 0 for c in cands))
        with self.assertRaises(AdminError):
            disk.apply_cleanup("inexistente")
        # tmp antiguo: crea fichero viejo y comprueba que se elimina el viejo y no el nuevo
        old = "/tmp/lat_old_file"
        new = "/tmp/lat_new_file"
        for p in (old, new):
            open(p, "w").write("x" * 1000)
        t = time.time() - 30 * 86400
        os.utime(old, (t, t))
        disk.apply_cleanup("tmp")
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(new))
        os.remove(new)

    def test_smart_graceful(self):
        r = disk.smart_health("/dev/sda")
        self.assertIn("available", r)


@needs_root
class TestBackupReal(Base):
    def test_snapshot_list_restore_fake_etc(self):
        etc = os.path.join(self.tmp, "etc")
        os.makedirs(os.path.join(etc, "sudoers.d"))
        for n, c in (("passwd", "root:x:0:0:r:/root:/bin/bash\n"), ("shadow", "root:!:1:0:99999:7:::\n"), ("group", "root:x:0:\n"), ("gshadow", "root:*::\n")):
            open(os.path.join(etc, n), "w").write(c)
        os.chmod(os.path.join(etc, "shadow"), 0o640)
        dest = os.path.join(self.tmp, "snaps")
        p = backup.snapshot("prueba x/y", etc_dir=etc, dest=dest)
        self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(dest).st_mode), 0o700)
        self.assertIn("etc/passwd", backup.snapshot_contents(p))
        self.assertEqual(len(backup.list_snapshots(dest)), 1)
        self.assertIn("prueba_x_y", backup.list_snapshots(dest)[0]["name"])
        open(os.path.join(etc, "passwd"), "w").write("estropeado\n")
        os.chmod(os.path.join(etc, "shadow"), 0o777)
        backup.State.backup_dir = dest
        try:
            done = backup.restore(p, ["passwd", "shadow"], etc_dir=etc)
        finally:
            backup.State.backup_dir = None
        self.assertEqual(sorted(done), ["passwd", "shadow"])
        self.assertEqual(open(os.path.join(etc, "passwd")).read(), "root:x:0:0:r:/root:/bin/bash\n")
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(etc, "shadow")).st_mode), 0o640)

    def test_restore_rejects_corrupt_snapshot(self):
        etc = os.path.join(self.tmp, "etc2")
        os.makedirs(etc)
        open(os.path.join(etc, "passwd"), "w").write("basura sin dos puntos\n")
        dest = os.path.join(self.tmp, "snaps2")
        p = backup.snapshot("corrupto", etc_dir=etc, dest=dest)
        before = "intacto\n"
        open(os.path.join(etc, "passwd"), "w").write(before)
        with self.assertRaises(AdminError):
            backup.restore(p, ["passwd"], etc_dir=etc, safety=False)
        self.assertEqual(open(os.path.join(etc, "passwd")).read(), before)

    def test_rotation(self):
        dest = os.path.join(self.tmp, "rot")
        etc = os.path.join(self.tmp, "etc3")
        os.makedirs(etc)
        open(os.path.join(etc, "passwd"), "w").write("a:x:1:1::/:/bin/sh\n")
        old = backup.KEEP
        backup.KEEP = 5
        try:
            for i in range(9):
                backup.snapshot(f"r{i}", etc_dir=etc, dest=dest)
                time.sleep(0.01)
        finally:
            backup.KEEP = old
        self.assertEqual(len(backup.list_snapshots(dest)), 5)

    def test_real_undo_of_user_creation(self):
        """Caso estrella: crear usuarios, restaurar la copia anterior y verificar que desaparecen."""
        self.mkuser("lat_keep", password="Abc#12345xyz")
        snap = backup.snapshot("antes-del-desastre")
        self.mkuser("lat_oops1", password="Abc#12345xyz")
        self.mkuser("lat_oops2", password="Abc#12345xyz")
        self.assertTrue(users.user_exists("lat_oops1"))
        done = backup.restore(snap, backup.ACCOUNT_FILES[:4])
        self.assertEqual(sorted(done), ["group", "gshadow", "passwd", "shadow"])
        self.assertTrue(users.user_exists("lat_keep"))
        self.assertFalse(users.user_exists("lat_oops1"))
        self.assertFalse(users.user_exists("lat_oops2"))
        self.assertTrue(core.run(["pwck", "-r"], root=True).rc in (0, 2))   # ficheros coherentes
        self.assertEqual(core.run(["grpck", "-r"], root=True).rc, 0)
        for h in ("/home/lat_oops1", "/home/lat_oops2"):
            sh("rm", "-rf", h)


@needs_root
class TestSecurityAudit(Base):
    def titles(self, findings):
        return {f.title: f for f in findings}

    def test_detects_planted_problems_and_fixes(self):
        self.mkuser("lat_sec_nopw")
        sh("passwd", "-d", "lat_sec_nopw")                     # contraseña vacía
        self.addCleanup(lambda: sh("userdel", "-f", "lat_sec_root"))   # se registra ANTES de crearlo
        self.addCleanup(lambda: sh("userdel", "-f", "lat_sec_dupuid2"))
        sh("useradd", "-o", "-u", "0", "-M", "-s", "/bin/bash", "lat_sec_root")   # segundo root
        self.mkuser("lat_sec_home", password="Abc#12345xyz")
        os.chmod(users.get_user("lat_sec_home").home, 0o777)
        self.mkuser("lat_sec_dupuid1", uid=47901)
        sh("useradd", "-o", "-u", "47901", "-M", "lat_sec_dupuid2")
        base = security.audit(quick=True)
        t = self.titles(base)
        self.assertIn("Cuentas SIN contraseña", t)
        self.assertIn("lat_sec_nopw", t["Cuentas SIN contraseña"].items)
        self.assertEqual(t["Cuentas SIN contraseña"].sev, "critico")
        self.assertIn("lat_sec_root", t["Cuentas con privilegios de root (UID 0)"].items)
        self.assertTrue(any("lat_sec_home" in i for i in t["Carpetas personales escribibles por todos"].items))
        self.assertTrue(any("47901" in i for i in t["UID duplicados"].items))
        score_bad, _ = security.score(base)
        # correcciones
        done = security.apply_fix("lock_nopw", base)
        self.assertTrue(any("lat_sec_nopw" in d for d in done))
        self.assertTrue(users.get_user("lat_sec_nopw").locked)
        security.apply_fix("fix_homes", base)
        self.assertFalse(os.stat(users.get_user("lat_sec_home").home).st_mode & 0o002)
        after = security.audit(quick=True)
        self.assertNotIn("lat_sec_nopw", self.titles(after).get("Cuentas SIN contraseña", security.Finding("x", "x", "x")).items)
        self.assertNotIn("Carpetas personales escribibles por todos", self.titles(after))
        self.assertGreater(security.score(after)[0], score_bad)

    def test_critical_perms_detected_and_fixed(self):
        orig = stat.S_IMODE(os.stat("/etc/gshadow").st_mode)
        try:
            os.chmod("/etc/gshadow", 0o666)
            f = security.audit(quick=True)
            t = self.titles(f)
            self.assertIn("Permisos demasiado abiertos en ficheros de cuentas", t)
            security.apply_fix("fix_critical_perms", f)
            self.assertEqual(stat.S_IMODE(os.stat("/etc/gshadow").st_mode), 0o640)
        finally:
            os.chmod("/etc/gshadow", orig)

    def test_score_math(self):
        F = security.Finding
        self.assertEqual(security.score([]), (100, "A"))
        self.assertEqual(security.score([F("critico", "a", "b")])[0], 80)
        self.assertEqual(security.score([F("critico", "a", "b")] * 10), (0, "E"))
        self.assertEqual(security.score([F("info", "a", "b")] * 50)[0], 100)

    def test_nopasswd_sudo_flagged(self):
        self.mkuser("lat_sec_np", password="Abc#12345xyz")
        users.set_sudo_nopasswd("lat_sec_np", True)
        t = self.titles(security.audit(quick=True))
        self.assertTrue(any("lat_sec_np" in i for i in t["Reglas sudo SIN contraseña (NOPASSWD)"].items))

    def test_full_audit_runs(self):
        f = security.audit(quick=False)
        self.assertTrue(all(x.sev in security.SEV_ORDER for x in f))


@needs_root
class TestReportsAndSystem(Base):
    def test_all_report_formats(self):
        self.mkuser("lat_rep", full_name="Informe <b>&</b>", password="Abc#12345xyz")
        out = os.path.join(self.tmp, "rep")
        paths = reports.generate(["html", "md", "json", "txt", "csv"], out, deep=False)
        self.assertEqual(len(paths), 5)
        by_ext = {os.path.splitext(p)[1]: p for p in paths}
        data = json.load(open(by_ext[".json"], encoding="utf-8"))
        self.assertIn("lat_rep", [u["nombre"] for u in data["usuarios"]])
        self.assertEqual(data["sistema"]["distro"], distro.current().pretty)
        self.assertTrue(0 <= data["seguridad"]["puntuacion"] <= 100)
        html = open(by_ext[".html"], encoding="utf-8").read()
        self.assertIn("<!DOCTYPE html>", html)
        self.assertIn("lat_rep", html)
        self.assertNotIn("Informe <b>&</b>", html)           # escapado (sin inyección HTML)
        self.assertIn("Informe &lt;b&gt;&amp;&lt;/b&gt;", html)
        md = open(by_ext[".md"], encoding="utf-8").read()
        self.assertIn("# Informe del sistema", md)
        self.assertIn("lat_rep", md)
        self.assertIn("lat_rep", open(by_ext[".txt"], encoding="utf-8").read())
        import csv as _csv
        rows = list(_csv.DictReader(open([p for p in paths if p.endswith("usuarios.csv")][0], encoding="utf-8")))
        self.assertIn("lat_rep", [r["usuario"] for r in rows])
        with self.assertRaises(AdminError):
            reports.generate(["pdf"], out, deep=False)

    def test_system_info(self):
        i = system.system_info()
        self.assertGreater(i["mem_total"], 0)
        self.assertGreaterEqual(i["cores"], 1)
        self.assertTrue(system.fmt_uptime(i["uptime"]))
        self.assertIn("firewall", system.security_modules())
        self.assertEqual(system.fmt_uptime(90061), "1 d 1 h 1 min")

    def test_processes_and_kill_guards(self):
        ps = system.top_processes(5)
        self.assertTrue(ps and all("pid" in p for p in ps))
        for pid in (0, 1):
            with self.assertRaises(AdminError):
                system.kill_process(pid)
        with self.assertRaises(AdminError):
            system.kill_process(os.getpid())
        with self.assertRaises(AdminError):
            system.kill_process(99999, "BOOM")
        p = subprocess.Popen(["sleep", "100"])
        system.kill_process(p.pid, "TERM")
        self.assertIsNotNone(p.wait(timeout=5))

    def test_services_guards(self):
        for name in ("ssh", "dbus", "systemd-journald"):
            with self.assertRaises(AdminError):
                system.service_action(name, "stop")
            with self.assertRaises(AdminError):
                system.service_action(name, "disable")
        for bad in ("a b", "x;reboot", "$(id)", ""):
            with self.assertRaises(AdminError, msg=bad):
                system.service_action(bad, "restart")
        with self.assertRaises(AdminError):
            system.service_action("cron", "explode")
        self.assertTrue(system.list_services())
        self.assertIsInstance(system.failed_services(), list)

    def test_network_and_logins(self):
        self.assertTrue(system.network_summary()["interfaces"])
        self.assertIsInstance(system.listening_ports(), list)
        self.assertIn("total", system.failed_logins_summary())
        self.assertIsInstance(system.cron_entries(), list)
        self.assertIsInstance(system.recent_log_errors(5), list)

    def test_hostname_validation_only(self):
        for bad in ("bad name", "-start", "a_b", "x" * 70, "", "a;b"):
            with self.assertRaises(AdminError, msg=bad):
                system.set_hostname(bad)

    def test_package_validation(self):
        with self.assertRaises(AdminError):
            system.package_action("install", ["ok; rm -rf /"])
        with self.assertRaises(AdminError):
            system.package_action("explode", ["x"])
        self.assertIsInstance(system.search_package("coreutils"), list)


if __name__ == "__main__":
    unittest.main()
