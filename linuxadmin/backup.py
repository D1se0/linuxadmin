"""Copias de seguridad (snapshots) de los ficheros de cuentas y configuración crítica."""
from __future__ import annotations

import datetime
import io
import os
import tarfile

from . import core
from .core import AdminError, State

ACCOUNT_FILES = ["passwd", "shadow", "group", "gshadow", "subuid", "subgid"]
CONFIG_FILES = ["sudoers", "login.defs", "fstab", "ssh/sshd_config", "hosts", "shells"]
CONFIG_DIRS = ["sudoers.d"]
KEEP = 60


def backup_dir() -> str:
    if State.backup_dir:
        return State.backup_dir
    if core.is_root():
        return "/var/backups/linuxadmin"
    return os.path.join(os.path.expanduser("~"), ".linuxadmin", "backups")


def snapshot(label: str = "manual", etc_dir: str = "/etc", dest: str | None = None) -> str | None:
    """Crea un tar.gz con los ficheros de cuentas. Devuelve la ruta (o None en modo simulación)."""
    if State.dry_run:
        core.log_action(f"[SIMULADO] snapshot '{label}'")
        return None
    dest = dest or backup_dir()
    os.makedirs(dest, mode=0o700, exist_ok=True)
    try:
        os.chmod(dest, 0o700)
    except OSError:
        pass
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in label)[:40]
    path = os.path.join(dest, f"snap-{stamp}-{safe}.tar.gz")
    count = 0
    with tarfile.open(path, "w:gz") as tar:
        for rel in ACCOUNT_FILES + CONFIG_FILES:
            src = os.path.join(etc_dir, rel)
            try:
                if os.path.isfile(src):
                    tar.add(src, arcname=f"etc/{rel}", recursive=False)
                    count += 1
            except (PermissionError, OSError):
                continue
        for d in CONFIG_DIRS:
            src = os.path.join(etc_dir, d)
            if os.path.isdir(src):
                try:
                    tar.add(src, arcname=f"etc/{d}")
                    count += 1
                except (PermissionError, OSError):
                    continue
    os.chmod(path, 0o600)
    core.log_action(f"snapshot creado: {path} ({count} elementos) motivo={label}")
    _rotate(dest)
    return path


def _rotate(dest: str) -> None:
    snaps = sorted(f for f in os.listdir(dest) if f.startswith("snap-") and f.endswith(".tar.gz"))
    for old in snaps[:-KEEP]:
        try:
            os.remove(os.path.join(dest, old))
        except OSError:
            pass


def list_snapshots(dest: str | None = None) -> list[dict]:
    dest = dest or backup_dir()
    out = []
    if not os.path.isdir(dest):
        return out
    for f in sorted(os.listdir(dest), reverse=True):
        if f.startswith("snap-") and f.endswith(".tar.gz"):
            p = os.path.join(dest, f)
            parts = f[5:-7].split("-", 3)
            try:
                when = datetime.datetime.strptime("-".join(parts[:2]), "%Y%m%d-%H%M%S")
            except ValueError:
                when = datetime.datetime.fromtimestamp(os.path.getmtime(p))
            out.append({"file": p, "name": f, "when": when, "label": parts[3] if len(parts) > 3 else "",
                        "size": os.path.getsize(p)})
    return out


def snapshot_contents(path: str) -> list[str]:
    with tarfile.open(path, "r:gz") as tar:
        return [m.name for m in tar.getmembers() if m.isfile()]


def _valid_passwd_like(data: bytes, fields: int) -> bool:
    for line in data.decode("utf-8", "replace").splitlines():
        if line.strip() and line.count(":") != fields - 1:
            return False
    return True


def restore(path: str, only: list[str] | None = None, etc_dir: str = "/etc", safety: bool = True) -> list[str]:
    """Restaura ficheros del snapshot. only: nombres relativos a etc (p. ej. ['passwd','shadow'])."""
    only = only or ACCOUNT_FILES
    restored = []
    if safety and not State.dry_run:
        snapshot("antes-de-restaurar", etc_dir=etc_dir)
    with tarfile.open(path, "r:gz") as tar:
        for m in tar.getmembers():
            if not m.isfile() or not m.name.startswith("etc/"):
                continue
            rel = m.name[4:]
            if rel not in only:
                continue
            data = tar.extractfile(m).read()  # type: ignore[union-attr]
            if rel in ("passwd", "shadow") and not _valid_passwd_like(data, 7 if rel == "passwd" else 9):
                raise AdminError(f"El fichero {rel} del snapshot está corrupto; no se restaura.")
            if rel in ("group", "gshadow") and not _valid_passwd_like(data, 4):
                raise AdminError(f"El fichero {rel} del snapshot está corrupto; no se restaura.")
            target = os.path.join(etc_dir, rel)
            if State.dry_run:
                core.log_action(f"[SIMULADO] restaurar {target}")
                restored.append(rel)
                continue
            tmp = target + ".linuxadmin.tmp"
            with open(tmp, "wb") as fh:
                fh.write(data)
            os.chmod(tmp, m.mode & 0o7777)
            if core.is_root():
                os.chown(tmp, m.uid, m.gid)
            os.replace(tmp, target)
            restored.append(rel)
    core.log_action(f"restaurado {restored} desde {path}")
    return restored
