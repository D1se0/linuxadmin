"""Pruebas del menú interactivo: se lanza el programa real con entrada simulada (stdin) y se comprueba el efecto."""
import os
import re
import stat
import subprocess
import sys
import unittest

from tests.common import *  # noqa
from linuxadmin import users

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def drive(lines, args=(), timeout=120):
    """Ejecuta el menú con las respuestas dadas. Devuelve (rc, salida sin colores)."""
    cmd = ["sudo", "-n", "env", f"PYTHONPATH={ROOT}", "NO_COLOR=1", sys.executable, "-m", "linuxadmin", "--no-elevate", *args]
    p = subprocess.run(cmd, input="\n".join(lines) + "\n", capture_output=True, text=True, timeout=timeout)
    return p.returncode, ANSI.sub("", p.stdout + p.stderr)


class TestMenuNavigation(unittest.TestCase):
    def test_every_main_submenu_opens_and_returns(self):
        # entra en cada opción del menú principal (1..13), vuelve con 0 y sale con 0
        for n in range(1, 14):
            rc, out = drive(["", str(n), "0", "0"])
            self.assertEqual(rc, 0, f"opción {n}\n{out[-400:]}")
            self.assertNotIn("Traceback", out, f"opción {n}")

    def test_invalid_input_does_not_crash(self):
        rc, out = drive(["", "zzz", "99", "-1", "", "2", "xx", "0", "0"])
        self.assertEqual(rc, 0)
        self.assertIn("Opción no válida", out)
        self.assertNotIn("Traceback", out)

    def test_quit_and_eof(self):
        self.assertEqual(drive(["", "q"])[0], 0)
        rc, out = drive([""])          # EOF a mitad de menú: sale limpio
        self.assertEqual(rc, 0)
        self.assertNotIn("Traceback", out)

    def test_help_and_distros_message(self):
        rc, out = drive(["", "13", "2", "0", "0"])
        self.assertIn("Distribuciones soportadas", out)
        for name in ("Debian", "RHEL", "Arch", "openSUSE", "Alpine", "Gentoo"):
            self.assertIn(name, out)
        self.assertIn("SOPORTADO", drive([""])[1])

    def test_welcome_shows_compat(self):
        self.assertIn("Compatibilidad", drive([""])[1])


@needs_root
class TestMenuActions(Base):
    def test_quick_create_then_lock_unlock_delete_via_menu(self):
        # Usuarios(2) > crear rápido(4)
        rc, out = drive(["", "2", "4", "lat_tui1", "Persona TUI", "", "0", "0"])
        self.assertIn("creado", out, out[-600:])
        self.assertTrue(users.user_exists("lat_tui1"))
        self.assertIn("Contraseña generada", out)
        # bloquear (5): elige 'lat_tui1' filtrando, bloqueo total s, cerrar sesiones n, confirmar s
        rc, out = drive(["", "2", "5", "lat_tui1", "s", "n", "s", "", "0", "0"])
        self.assertTrue(users.get_user("lat_tui1").locked, out[-800:])
        # desbloquear (6)
        rc, out = drive(["", "2", "6", "lat_tui1", "", "0", "0"])
        self.assertFalse(users.get_user("lat_tui1").locked, out[-800:])
        # eliminar (7): sin home, matar procesos s, confirmar crítica
        rc, out = drive(["", "2", "7", "lat_tui1", "n", "s", "ELIMINAR", "", "0", "0"])
        self.assertFalse(users.user_exists("lat_tui1"), out[-800:])
        sh("rm", "-rf", "/home/lat_tui1")

    def test_delete_requires_exact_word(self):
        self.mkuser("lat_tui2")
        rc, out = drive(["", "2", "7", "lat_tui2", "n", "s", "eliminar", "", "0", "0"])
        self.assertTrue(users.user_exists("lat_tui2"))
        self.assertIn("cancelada", out.lower())

    def test_cancel_with_less_than_makes_no_change(self):
        n = len(users.list_users())
        rc, out = drive(["", "2", "3", "lat_tui3", "<", "", "0", "0"])
        self.assertFalse(users.user_exists("lat_tui3"))
        self.assertEqual(len(users.list_users()), n)

    def test_wizard_validates_name_and_creates(self):
        # nombre inválido -> reintenta; luego contraseña propia
        rc, out = drive(["", "2", "3", "Mal Nombre", "lat_tui4", "Nombre Completo", "3", "Zq#7Fw!pL92xK", "Zq#7Fw!pL92xK", "n", "n", "n", "s", "", "0", "0"])
        self.assertIn("Usa solo minúsculas", out)
        u = users.get_user("lat_tui4")
        self.assertIsNotNone(u, out[-900:])
        self.assertEqual(u.comment, "Nombre Completo")

    def test_bulk_import_through_menu(self):
        from linuxadmin import lab
        csvp = os.path.join(self.tmp, "m.csv")
        lab.generate_csv_for_import(csvp, 12, "lat_tm", ["lat_tmg"], seed=2)
        rc, out = drive(["", "4", "2", csvp, "s", "", "0", "0"])
        self.assertIn("12 creados", out, out[-900:])
        self.assertEqual(sum(1 for u in users.list_users(False) if u.name.startswith("lat_tm")), 12)
        self.assertTrue(os.path.exists(os.path.splitext(csvp)[0] + "_resultado.csv"))

    def test_bulk_template_through_menu(self):
        p = os.path.join(self.tmp, "plantilla.csv")
        rc, out = drive(["", "4", "1", p, "1", "", "0", "0"])
        self.assertTrue(os.path.exists(p), out[-500:])
        self.assertIn("OBLIGATORIO", open(p, encoding="utf-8").read())

    def test_dry_run_menu_changes_nothing(self):
        rc, out = drive(["", "2", "4", "lat_tui5", "", "", "0", "0"], args=["--dry-run"])
        self.assertIn("SIMULACI", out)
        self.assertFalse(users.user_exists("lat_tui5"))

    def test_perms_visual_editor(self):
        f = os.path.join(self.tmp, "vis.txt")
        open(f, "w").write("x")
        os.chmod(f, 0o600)
        # Permisos(5) > editor visual(2): ruta, invertir casillas 4 y 7 (grupo lee, otros leen) -> 644, ok, aplicar s
        rc, out = drive(["", "5", "2", f, "4 7", "ok", "s", "", "0", "0"])
        self.assertEqual(stat.S_IMODE(os.stat(f).st_mode), 0o644, out[-900:])

    def test_search_biggest_via_menu(self):
        d = os.path.join(self.tmp, "sb")
        os.makedirs(d)
        for n, sz in (("uno", 10), ("dos", 3000), ("tres", 200)):
            with open(os.path.join(d, n), "wb") as fh:
                fh.truncate(sz)
        # Buscador(7) > grandes(1): carpeta, cuántos, mismo disco, luego 'nada'
        rc, out = drive(["", "7", "1", d, "2", "s", "1", "", "0", "0"])
        self.assertIn("dos", out)
        self.assertNotIn(os.path.join(d, "uno"), out)     # top 2 excluye el menor
        self.assertIn("find ", out)                       # enseña el comando

    def test_audit_menu_runs(self):
        rc, out = drive(["", "8", "n", "n", "", "0"])
        self.assertIn("Puntuación de seguridad", out, out[-600:])

    def test_reports_menu(self):
        o = os.path.join(self.tmp, "repm")
        rc, out = drive(["", "10", "1,3", o, "", "0"])
        self.assertTrue(any(f.endswith(".html") for f in os.listdir(o)), out[-500:])
        self.assertTrue(any(f.endswith(".json") for f in os.listdir(o)))

    def test_backup_menu_and_lab_cleanup(self):
        rc, out = drive(["", "12", "1", "", "0", "0"])
        self.assertIn("Copias", out)
        rc, out = drive(["", "11", "6", "n", "", "0", "0"])      # limpiar laboratorio sin nada
        self.assertNotIn("Traceback", out)

    def test_disk_menus_read_only(self):
        for opt in (1, 2, 5, 6, 12):
            rc, out = drive(["", "6", str(opt), "", "0", "0"])
            self.assertNotIn("Traceback", out, f"disco {opt}")
        self.assertIn("Espacio en disco", drive(["", "6", "1", "", "0", "0"])[1])

    def test_system_menus_read_only(self):
        for opt in (1, 4, 5, 6):
            rc, out = drive(["", "9", str(opt), "", "0", "0"])
            self.assertNotIn("Traceback", out, f"sistema {opt}")

    def test_wizards_cant_login_diagnosis(self):
        self.mkuser("lat_tui6", password="Abc#12345xyz")
        users.lock_user("lat_tui6", snapshot=False)
        rc, out = drive(["", "1", "3", "lat_tui6", "n", "", "0", "0"])
        self.assertIn("Cuenta bloqueada", out, out[-700:])


class TestCliSubcommands(unittest.TestCase):
    def run_cli(self, *a):
        p = subprocess.run(["sudo", "-n", "env", f"PYTHONPATH={ROOT}", "NO_COLOR=1", sys.executable, "-m", "linuxadmin", "--no-elevate", *a],
                           capture_output=True, text=True, timeout=120)
        return p.returncode, ANSI.sub("", p.stdout + p.stderr)

    def test_basic_commands(self):
        for args in (["distros"], ["info"], ["users", "list"], ["users", "list", "--all", "--json"], ["disk", "usage"], ["disk", "devices"],
                     ["perms", "calc", "755"], ["perms", "calc", "rwsr-xr-x"], ["backup", "list"], ["--version"]):
            rc, out = self.run_cli(*args)
            self.assertEqual(rc, 0, f"{args}\n{out[-300:]}")
            self.assertNotIn("Traceback", out)

    def test_json_users_valid(self):
        import json
        rc, out = self.run_cli("users", "list", "--all", "--json")
        data = json.loads(out)
        self.assertTrue(any(u["name"] == "root" for u in data))

    def test_errors_have_nonzero_exit(self):
        self.assertNotEqual(self.run_cli("users", "show", "lat_no_existe")[0], 0)
        self.assertNotEqual(self.run_cli("perms", "calc", "999")[0], 0)
        self.assertNotEqual(self.run_cli("bulk", "validate", "/no/existe.csv")[0], 0)
        self.assertNotEqual(self.run_cli("nocmd")[0], 0)

    def test_global_flags_after_subcommand(self):
        rc, out = self.run_cli("users", "create", "lat_cli0", "--generate", "--dry-run")
        self.assertEqual(rc, 0, out)
        self.assertFalse(users.user_exists("lat_cli0"))

    def test_find_cli(self):
        rc, out = self.run_cli("find", "/etc", "--name", "passwd", "--type", "f", "--show-command", "--top", "3")
        self.assertEqual(rc, 0)
        self.assertIn("find /etc", out)
        self.assertIn("/etc/passwd", out)

    @unittest.skipUnless(IS_ROOT, "root")
    def test_cli_user_lifecycle_and_audit_exit_code(self):
        self.assertEqual(self.run_cli("users", "create", "lat_cli1", "--password", "Abc#12345xyz", "--groups", "lat_cg", "--sudo")[0], 0)
        try:
            self.assertTrue(users.is_admin("lat_cli1"))
            self.assertEqual(self.run_cli("users", "lock", "lat_cli1")[0], 0)
            self.assertTrue(users.get_user("lat_cli1").locked)
            self.assertEqual(self.run_cli("users", "unlock", "lat_cli1")[0], 0)
            self.assertEqual(self.run_cli("users", "passwd", "lat_cli1", "--generate")[0], 0)
        finally:
            self.assertEqual(self.run_cli("users", "delete", "lat_cli1", "--remove-home", "-y")[0], 0)
            sh("groupdel", "lat_cg")
        self.assertFalse(users.user_exists("lat_cli1"))
        rc, out = self.run_cli("audit", "--quick", "--json")
        self.assertIn(rc, (0, 2))


if __name__ == "__main__":
    unittest.main()
