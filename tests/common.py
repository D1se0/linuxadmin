"""Utilidades de prueba: limpieza de objetos 'lat_' y decoradores."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from linuxadmin import core, users  # noqa: E402

IS_ROOT = os.geteuid() == 0
needs_root = unittest.skipUnless(IS_ROOT, "requiere root (ejecuta con sudo)")
PFX = "lat_"


def sh(*cmd, **kw):
    return subprocess.run(list(map(str, cmd)), capture_output=True, text=True, **kw)


def purge_test_objects():
    """Elimina TODO lo creado por las pruebas (usuarios y grupos con prefijo lat_ / lab_)."""
    if not IS_ROOT:
        return
    for u in users.list_users(include_system=True):
        if u.name.startswith((PFX, "lab_", "tst_")):
            sh("pkill", "-KILL", "-u", u.name)
            sh("userdel", "-r", "-f", u.name)
    for g in users.list_groups():
        if g.name.startswith((PFX, "lab_", "tst_")):
            sh("groupdel", g.name)
    for f in os.listdir("/etc/sudoers.d") if os.path.isdir("/etc/sudoers.d") else []:
        if f.startswith("90-linuxadmin-") and any(f.endswith(x) for x in (PFX,)) or f.startswith("90-linuxadmin-lat_"):
            os.remove(os.path.join("/etc/sudoers.d", f))
    for d in os.listdir("/srv") if os.path.isdir("/srv") else []:
        if d.startswith(("lab_", "lat_")):
            shutil.rmtree(os.path.join("/srv", d), ignore_errors=True)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        core.State.dry_run = False
        core.State.assume_yes = False
        purge_test_objects()          # restos de ejecuciones interrumpidas
        cls.tmp = tempfile.mkdtemp(prefix="lat_tmp_")
        os.chmod(cls.tmp, 0o755)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        purge_test_objects()

    def setUp(self):
        core.State.dry_run = False

    def mkuser(self, name, **kw):
        spec = users.UserSpec(name=name, **kw)
        return users.create_user(spec, snapshot=False)
