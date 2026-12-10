"""Pruebas unitarias puras (no tocan el sistema)."""
import csv
import os
import stat
import subprocess
import tempfile
import unittest

from tests.common import *  # noqa
from linuxadmin import core, distro, lab, perms, search, ui, users


class TestCore(unittest.TestCase):
    def test_parse_size(self):
        cases = {"1": 1, "1k": 1024, "1K": 1024, "10M": 10 * 1024 ** 2, "1.5G": int(1.5 * 1024 ** 3), "2 GiB": 2 * 1024 ** 3,
                 "500kb": 500 * 1024, "0": 0, "1,5M": int(1.5 * 1024 ** 2), "3t": 3 * 1024 ** 4}
        for t, v in cases.items():
            self.assertEqual(core.parse_size(t), v, t)
        for bad in ("", "abc", "10X", "M", "--5"):
            with self.assertRaises(ValueError, msg=bad):
                core.parse_size(bad)

    def test_human_size(self):
        self.assertEqual(core.human_size(0), "0 B")
        self.assertEqual(core.human_size(1023), "1023 B")
        self.assertEqual(core.human_size(1024), "1.0 KiB")
        self.assertEqual(core.human_size(1536 ** 2), "2.2 MiB")
        self.assertIn("TiB", core.human_size(5 * 1024 ** 4))

    def test_run_no_shell_injection(self):
        r = core.run(["echo", "a; touch /tmp/lat_pwned && echo b"])
        self.assertEqual(r.out.strip(), "a; touch /tmp/lat_pwned && echo b")
        self.assertFalse(os.path.exists("/tmp/lat_pwned"))

    def test_run_missing_and_timeout(self):
        self.assertEqual(core.run(["no_such_cmd_xyz"]).rc, 127)
        self.assertEqual(core.run(["sleep", "5"], timeout=0.3).rc, 124)

    def test_dry_run_not_executed(self):
        core.State.dry_run = True
        try:
            r = core.run(["touch", "/tmp/lat_dry_marker"], mutating=True)
            self.assertTrue(r.simulated)
            self.assertFalse(os.path.exists("/tmp/lat_dry_marker"))
        finally:
            core.State.dry_run = False


class TestDistro(unittest.TestCase):
    SAMPLES = {
        "ubuntu": ('ID=ubuntu\nID_LIKE=debian\nNAME="Ubuntu"\nVERSION_ID="24.04"\nPRETTY_NAME="Ubuntu 24.04 LTS"', "debian"),
        "debian": ('ID=debian\nNAME="Debian GNU/Linux"\nVERSION_ID="12"', "debian"),
        "mint": ('ID=linuxmint\nID_LIKE="ubuntu debian"\nNAME="Linux Mint"', "debian"),
        "kali": ('ID=kali\nID_LIKE=debian\nNAME="Kali GNU/Linux"', "debian"),
        "rocky": ('ID="rocky"\nID_LIKE="rhel centos fedora"\nNAME="Rocky Linux"', "rhel"),
        "fedora": ('ID=fedora\nNAME="Fedora Linux"', "rhel"),
        "centos": ('ID="centos"\nID_LIKE="rhel fedora"', "rhel"),
        "alma": ('ID="almalinux"\nID_LIKE="rhel centos fedora"', "rhel"),
        "amazon": ('ID="amzn"\nID_LIKE="centos rhel fedora"', "rhel"),
        "arch": ('ID=arch\nNAME="Arch Linux"', "arch"),
        "manjaro": ('ID=manjaro\nID_LIKE=arch', "arch"),
        "endeavour": ('ID=endeavouros\nID_LIKE=arch', "arch"),
        "opensuse": ('ID="opensuse-leap"\nID_LIKE="suse opensuse"', "suse"),
        "tumbleweed": ('ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"', "suse"),
        "sles": ('ID="sles"\nID_LIKE="suse"', "suse"),
        "alpine": ('ID=alpine\nNAME="Alpine Linux"', "alpine"),
        "gentoo": ('ID=gentoo', "gentoo"),
        "void": ('ID="void"', "void"),
        "nixos": ('ID=nixos', "nix"),
        "weird-debian-derivative": ('ID=mydistro\nID_LIKE="ubuntu"', "debian"),
        "weird-rhel-derivative": ('ID=foo\nID_LIKE="fedora"', "rhel"),
        "unknown": ('ID=templeos', "other"),
        "empty": ('', "other"),
    }

    def test_families(self):
        for name, (text, fam) in self.SAMPLES.items():
            self.assertEqual(distro.detect(text).family, fam, name)

    def test_known_flag_and_pm(self):
        d = distro.detect(self.SAMPLES["fedora"][0])
        self.assertTrue(d.known)
        self.assertEqual(d.pm_cmd("install")[0], "dnf")
        self.assertIn("apt", distro.detect(self.SAMPLES["debian"][0]).pm_cmd("install")[0])
        self.assertIsNone(distro.detect("ID=zzz").pm_cmd("install"))

    def test_every_supported_family_has_pm(self):
        for fam, *_ in distro.SUPPORTED:
            if fam != "nix":
                self.assertIn(fam, distro.PM, fam)
                for action in ("update", "install", "remove", "search", "upgrade", "list_upgradable", "clean"):
                    self.assertIn(action, distro.PM[fam], f"{fam}:{action}")

    def test_current_host(self):
        d = distro.detect()
        self.assertIn(d.admin_group, ("sudo", "wheel"))
        self.assertTrue(os.path.exists(d.nologin))


class TestModes(unittest.TestCase):
    def test_roundtrip_all_modes(self):
        for m in range(0o10000):
            sym = perms.mode_to_symbolic(m)
            self.assertEqual(len(sym), 10)
            self.assertEqual(perms.symbolic_to_mode(sym), m, f"{m:04o} {sym}")

    def test_known_values(self):
        self.assertEqual(perms.mode_to_symbolic(0o755, True), "drwxr-xr-x")
        self.assertEqual(perms.mode_to_symbolic(0o4755), "-rwsr-xr-x")
        self.assertEqual(perms.mode_to_symbolic(0o4644), "-rwSr--r--")
        self.assertEqual(perms.mode_to_symbolic(0o1777, True), "drwxrwxrwt")
        self.assertEqual(perms.mode_to_symbolic(0o1776, True), "drwxrwxrwT")
        self.assertEqual(perms.mode_to_symbolic(0o2770, True), "drwxrws---")

    def test_parse_octal_and_symbolic(self):
        self.assertEqual(perms.parse_mode("755"), 0o755)
        self.assertEqual(perms.parse_mode("0644"), 0o644)
        self.assertEqual(perms.parse_mode("2770"), 0o2770)
        self.assertEqual(perms.parse_mode("rwxr-xr-x"), 0o755)
        self.assertEqual(perms.parse_mode("-rw-r-----"), 0o640)

    def test_parse_matches_real_chmod(self):
        """Compara nuestro parser con el chmod real para muchas expresiones."""
        exprs = ["u+x", "g-w", "o=r", "a+r", "a-x", "u=rwx,g=rx,o=", "go-rwx", "u+s", "g+s", "+t", "a=rw", "u-r,g+w", "o+rw", "ug=r",
                 "a+X", "u+x,g+x,o+x", "a=", "u=r", "u=rwx,g=rx,o=", "ug=rx", "g=s"[:0] or "a-s", "o=rwt"[:0] or "o+t", "g=rws"]
        with tempfile.TemporaryDirectory() as td:
            for start in (0o644, 0o755, 0o600, 0o777, 0o000, 0o4755, 0o2775, 0o1777, 0o6755):
                for e in exprs:
                    for is_dir in (False, True):
                        p = os.path.join(td, "f")
                        os.mkdir(p) if is_dir else open(p, "w").close()
                        os.chmod(p, start)
                        subprocess.run(["chmod", e, p], check=True)
                        real = stat.S_IMODE(os.stat(p).st_mode)
                        os.chmod(p, start)
                        cur = stat.S_IMODE(os.stat(p).st_mode)  # el kernel puede quitar bits al crear
                        self.assertEqual(perms.parse_mode(e, cur, is_dir), real, f"{start:04o} {e} dir={is_dir}")
                        os.rmdir(p) if is_dir else os.remove(p)

    def test_parse_X_on_directory(self):
        with tempfile.TemporaryDirectory() as td:
            d = os.path.join(td, "d")
            os.mkdir(d)
            os.chmod(d, 0o600)
            subprocess.run(["chmod", "a+X", d], check=True)
            self.assertEqual(perms.parse_mode("a+X", 0o600, True), stat.S_IMODE(os.stat(d).st_mode))

    def test_invalid(self):
        for bad in ("999", "rwxrwxrwxx", "u+z", "xyz", "", "8"):
            with self.assertRaises(core.AdminError, msg=bad):
                perms.parse_mode(bad)

    def test_umask(self):
        self.assertEqual(perms.umask_effect(0o022), ("644", "755"))
        self.assertEqual(perms.umask_effect(0o077), ("600", "700"))

    def test_explain_and_risk(self):
        self.assertTrue(any("NO tiene" in l for l in perms.explain_mode(0o700)))
        self.assertTrue(perms.risk_notes(0o777))
        self.assertTrue(perms.risk_notes(0o4755))
        self.assertFalse(perms.risk_notes(0o1777, True))  # sticky: normal en /tmp
        self.assertFalse(perms.risk_notes(0o644))


class TestPasswords(unittest.TestCase):
    def test_generate_properties(self):
        seen = set()
        for _ in range(200):
            p = users.generate_password(16)
            self.assertEqual(len(p), 16)
            self.assertTrue(any(c.islower() for c in p) and any(c.isupper() for c in p) and any(c.isdigit() for c in p))
            self.assertTrue(any(not c.isalnum() for c in p))
            self.assertFalse(set(p) & set("Il1O0o|`'\""))
            seen.add(p)
        self.assertEqual(len(seen), 200)

    def test_no_symbols_and_bounds(self):
        p = users.generate_password(20, symbols=False)
        self.assertTrue(p.isalnum())
        self.assertEqual(len(users.generate_password(1)), 8)
        self.assertEqual(len(users.generate_password(999)), 128)

    def test_passphrase(self):
        self.assertGreaterEqual(len(users.generate_passphrase(5).split("-")), 6)

    def test_strength_ordering(self):
        weak = users.password_strength("1234")[0]
        mid = users.password_strength("Hola1234")[0]
        strong = users.password_strength(users.generate_password(20))[0]
        self.assertLess(weak, mid)
        self.assertLess(mid, strong)
        self.assertEqual(users.password_strength("password123")[1] in ("muy débil", "débil"), True)
        self.assertTrue(users.password_strength("aaaaaaaaaaaa")[2])


class TestNames(unittest.TestCase):
    def test_valid_invalid(self):
        for ok in ("maria", "maria_lopez", "_svc", "a", "user-1", "u" * 32, "host$"):
            self.assertIsNone(users.validate_username(ok), ok)
        for bad in ("", "Maria", "1user", "-x", "a b", "a:b", "a;b", "ñandú", "u" * 33, "root;rm", "$x", "a/b", "../x", "a\nb"):
            self.assertIsNotNone(users.validate_username(bad), repr(bad))

    def test_normalize(self):
        self.assertEqual(users.normalize_username("María López"), "maria_lopez")
        self.assertEqual(users.normalize_username("123abc"), "u123abc")
        self.assertIsNone(users.validate_username(users.normalize_username("Ñu! ¿Qué? 99")))
        self.assertIsNone(users.validate_username(users.normalize_username("   ")))

    def test_ssh_key_validation(self):
        good = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl user@host"
        self.assertTrue(users.valid_ssh_key(good))
        self.assertTrue(users.valid_ssh_key("ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQC7 comentario"))
        for bad in ("", "hola", "ssh-ed25519", "ssh-ed25519 corta", "rm -rf /", "ssh-foo AAAAC3NzaC1lZDI1NTE5AAAAIOMq"):
            self.assertFalse(users.valid_ssh_key(bad), bad)

    def test_dates(self):
        self.assertEqual(users.date_to_days("1970-01-02"), 1)
        self.assertEqual(users.days_to_date(1), "1970-01-02")
        self.assertEqual(users.days_to_date(99999), "nunca")
        self.assertEqual(users.days_to_date(None), "nunca")
        with self.assertRaises(core.AdminError):
            users.date_to_days("31/12/2027")


class TestCsvParser(unittest.TestCase):
    def write(self, text, bom=False):
        f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8-sig" if bom else "utf-8")
        f.write(text)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_template_roundtrip(self):
        p = tempfile.mktemp(suffix=".csv")
        self.addCleanup(lambda: os.path.exists(p) and os.unlink(p))
        lab.write_template(p)
        with open(p, encoding="utf-8") as fh:
            txt = fh.read()
        self.assertIn("OBLIGATORIO", txt)
        self.assertEqual(txt.count("OBLIGATORIO"), 1)
        for col in lab.COL_NAMES:
            self.assertIn(col, txt)
        specs, errs = lab.parse_csv(p)
        names = {s.name for s in specs}
        self.assertEqual(names, {"maria_lopez", "juan_perez", "servicio_backup"})
        juan = next(s for s in specs if s.name == "juan_perez")
        self.assertTrue(juan.sudo)
        self.assertEqual(juan.password, "Cambiame#2025")
        maria = next(s for s in specs if s.name == "maria_lopez")
        self.assertTrue(maria.generate_password)
        self.assertEqual(maria.max_days, 90)
        self.assertEqual(maria.groups, ["lectores"])
        self.assertEqual(maria.expire_date, "2027-12-31")

    def test_semicolon_bom_and_comments(self):
        p = self.write("# comentario\n\nusuario;contrasena;sudo\nana_x;;si\n# otro\nluis_y;Abc#1234;no\n", bom=True)
        specs, errs = lab.parse_csv(p)
        self.assertEqual([s.name for s in specs], ["ana_x", "luis_y"])
        self.assertTrue(specs[0].sudo and not specs[1].sudo)
        self.assertEqual(errs, [])

    def test_tab_delimiter(self):
        specs, errs = lab.parse_csv(self.write("usuario\tsudo\nana_t\tsi\n"))
        self.assertEqual(len(specs), 1)

    def test_errors_reported_per_line(self):
        p = self.write("usuario,sudo,uid,expira,max_dias_clave\nOK_no,no,,,\nbuen_user,quizas,,,\ngood_one,no,abc,,\nthird,no,,2027-13-45,\nx y,no,,,\n"
                       "buen_dup,no,,,\nbuen_dup,no,,,\n,no,,,\nvalido_ok,no,,,x9\n")
        specs, errs = lab.parse_csv(p)
        bad = {e[1] for e in errs}
        self.assertIn("OK_no", bad)          # mayúsculas
        self.assertIn("buen_user", bad)      # bool inválido
        self.assertIn("good_one", bad)       # uid no numérico
        self.assertIn("third", bad)          # fecha inválida
        self.assertIn("x y", bad)
        self.assertIn("buen_dup", bad)       # el repetido
        self.assertIn("valido_ok", bad)      # max_dias no numérico
        self.assertEqual(len([s for s in specs if s.name == "buen_dup"]), 1)
        self.assertTrue(any(e[1] == "" for e in errs))  # fila sin usuario

    def test_missing_header_and_empty(self):
        with self.assertRaises(core.AdminError):
            lab.parse_csv(self.write("nombre,sudo\nana,si\n"))
        with self.assertRaises(core.AdminError):
            lab.parse_csv(self.write("# solo comentarios\n\n"))
        with self.assertRaises(core.AdminError):
            lab.parse_csv("/no/existe.csv")

    def test_unknown_columns_warning(self):
        specs, errs = lab.parse_csv(self.write("usuario,color_favorito\nana_c,rojo\n"))
        self.assertEqual(len(specs), 1)
        self.assertTrue(any(e[1] == "(cabecera)" for e in errs))

    def test_accented_header_and_quotes(self):
        specs, _ = lab.parse_csv(self.write('usuario,nombre_completo,grupos_extra\nana_q,"López, María","a;b"\n'))
        self.assertEqual(specs[0].full_name, "López, María")
        self.assertEqual(specs[0].groups, ["a", "b"])

    def test_random_people_unique_valid_deterministic(self):
        a = lab.random_people(500, "lab_", seed=1)
        b = lab.random_people(500, "lab_", seed=1)
        self.assertEqual(a, b)
        self.assertEqual(len({x[0] for x in a}), 500)
        for login, full in a:
            self.assertIsNone(users.validate_username(login), login)
        n = lab.random_people(120, "u", seed=3, style="numerado")
        self.assertEqual(n[0][0], "u001")

    def test_generate_csv_for_import(self):
        p = tempfile.mktemp(suffix=".csv")
        self.addCleanup(lambda: os.path.exists(p) and os.unlink(p))
        lab.generate_csv_for_import(p, 150, "lab_", ["lab_g1", "lab_g2"], seed=5)
        specs, errs = lab.parse_csv(p)
        self.assertEqual(len(specs), 150)
        self.assertEqual(errs, [])
        self.assertTrue(all(s.full_name.startswith("[LAB]") for s in specs))

    def test_random_files_tree(self):
        with tempfile.TemporaryDirectory() as td:
            r = lab.random_files(os.path.join(td, "t"), 60, max_mb=2, seed=2)
            n = sum(len(f) for _, _, f in os.walk(os.path.join(td, "t")))
            self.assertEqual(n, r["files"])


class TestSearchBuild(unittest.TestCase):
    def test_command_building(self):
        q = search.FindQuery(paths=["/x"], names=["*.log"], ftype="f", min_size=1000, max_size=5000, older_days=30, user="bob", perm="-0002", empty=False)
        c = q.build(printf=False)
        self.assertEqual(c[:2], ["find", "/x"])
        self.assertIn("-xdev", c)
        self.assertIn("+999c", c)
        self.assertIn("-5001c", c)
        self.assertIn("+30", c)
        self.assertEqual(c[c.index("-user") + 1], "bob")
        self.assertIn("-iname", c)

    def test_no_shell_metachar_issue(self):
        q = search.FindQuery(paths=["/tmp"], names=["a b;c$(x)"])
        self.assertIn("a b;c$(x)", q.build())
        self.assertIn("'a b;c$(x)'", q.display())

    def test_multi_names_and_exclude(self):
        c = search.FindQuery(paths=["/"], names=["*.a", "*.b"], exclude=["/proc"]).build(printf=False)
        self.assertEqual(c.count("-iname"), 2)
        self.assertIn("-prune", c)

    def test_parse_hits(self):
        raw = "10\t1700000000.5\troot\troot\t644\tf\t/a b/c\0" + "bad\0" + "5\t1.0\tu\tg\t755\td\t/dir\0"
        h = search.parse_hits(raw)
        self.assertEqual(len(h), 2)
        self.assertEqual(h[0].path, "/a b/c")
        self.assertEqual(h[1].ftype, "d")

    def test_path_with_newline_and_tab(self):
        with tempfile.TemporaryDirectory() as td:
            weird = os.path.join(td, "a\nb\tc.txt")
            with open(weird, "w") as fh:
                fh.write("x")
            hits, _ = search.execute(search.FindQuery(paths=[td], ftype="f"), root=False)
            self.assertEqual([h.path for h in hits], [weird])


class TestUiHelpers(unittest.TestCase):
    def test_vlen_and_pad(self):
        self.assertEqual(ui.vlen("\x1b[31mhola\x1b[0m"), 4)
        self.assertEqual(ui.vlen("日本"), 4)
        self.assertEqual(ui.pad("ab", 5), "ab   ")
        self.assertEqual(ui.pad("ab", 5, ">"), "   ab")
        self.assertEqual(ui.vlen(ui.truncate("x" * 50, 10)), 10)

    def test_ranges(self):
        self.assertEqual(ui._parse_ranges("1-3,5", 10), [1, 2, 3, 5])
        self.assertEqual(ui._parse_ranges("1-3,x", 10), [])
        self.assertEqual(ui._parse_ranges("99", 10), [])

    def test_bar_bounds(self):
        for p in (-5, 0, 50, 100, 500):
            self.assertTrue(ui.bar(p))


if __name__ == "__main__":
    unittest.main()
