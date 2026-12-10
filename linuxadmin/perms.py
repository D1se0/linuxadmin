"""Permisos: conversión octal/simbólica, explicación visual, chmod/chown/ACL/atributos, plantillas y auditoría."""
from __future__ import annotations

import grp
import os
import pwd
import re
import stat

from . import backup, core
from .core import AdminError, State, have, run

TEMPLATES = [
    # clave, nombre, modo ficheros, modo directorios, explicación
    ("privado", "Privado (solo el dueño)", "600", "700", "Solo el propietario puede leer/escribir. Ideal para datos personales y claves."),
    ("privado-grupo", "Compartido con el grupo", "660", "2770", "Dueño y grupo leen/escriben; los archivos nuevos heredan el grupo (setgid)."),
    ("lectura-grupo", "Grupo solo lectura", "640", "750", "El grupo puede leer, los demás nada."),
    ("publico-lectura", "Público de solo lectura", "644", "755", "Todos leen, solo el dueño escribe. Típico de webs y documentos públicos."),
    ("colaborativo", "Carpeta colaborativa con sticky", "664", "1777", "Todos escriben pero solo el dueño de cada archivo puede borrarlo (como /tmp)."),
    ("ejecutable", "Programas / scripts", "755", "755", "Todos pueden ejecutar, solo el dueño modifica."),
    ("ssh", "Carpeta .ssh", "600", "700", "Obligatorio para que SSH acepte las claves."),
]


# --------------------------------------------------------- conversiones
def mode_to_symbolic(mode: int, is_dir: bool = False, is_link: bool = False) -> str:
    t = "d" if is_dir else "l" if is_link else "-"
    s = ""
    for who, (r, w, x) in enumerate(((0o400, 0o200, 0o100), (0o040, 0o020, 0o010), (0o004, 0o002, 0o001))):
        s += "r" if mode & r else "-"
        s += "w" if mode & w else "-"
        xch = "x" if mode & x else "-"
        if who == 0 and mode & 0o4000:
            xch = "s" if mode & x else "S"
        elif who == 1 and mode & 0o2000:
            xch = "s" if mode & x else "S"
        elif who == 2 and mode & 0o1000:
            xch = "t" if mode & x else "T"
        s += xch
    return t + s


def symbolic_to_mode(sym: str) -> int:
    """'rwxr-xr-x' o '-rwxr-xr-x' o 'drwxrwsr-t' -> int."""
    s = sym.strip()
    if len(s) == 10:
        s = s[1:]
    if not re.fullmatch(r"[r-][w-][xsS-][r-][w-][xsS-][r-][w-][xtT-]", s):
        raise AdminError(f"Permisos simbólicos no válidos: '{sym}' (ejemplo: rwxr-xr-x)")
    mode = 0
    bits = [0o400, 0o200, 0o100, 0o040, 0o020, 0o010, 0o004, 0o002, 0o001]
    for ch, b in zip(s, bits):
        if ch in "rwxsStT":
            if ch in "rwx":
                mode |= b
            elif ch in "st":
                mode |= b
            # S/T: especial sin x
    if s[2] in "sS":
        mode |= 0o4000
    if s[5] in "sS":
        mode |= 0o2000
    if s[8] in "tT":
        mode |= 0o1000
    return mode


def parse_mode(text: str, current: int = 0o644, is_dir: bool = False) -> int:
    """Acepta octal (755, 0755, 2770), simbólico (rwxr-xr-x) o estilo chmod (u+x,g-w,o=r,a+X)."""
    t = text.strip()
    if re.fullmatch(r"[0-7]{3,4}", t):
        return int(t, 8)
    if re.fullmatch(r"-?[dl-]?[r-][w-][xsS-][r-][w-][xsS-][r-][w-][xtT-]", t) and len(t.lstrip("-")) >= 9:
        return symbolic_to_mode(t)
    mode = current & 0o7777
    for clause in t.split(","):
        m = re.fullmatch(r"([ugoa]*)([+\-=])([rwxXst]*)", clause.strip())
        if not m:
            raise AdminError(f"Modo no válido: '{text}'. Ejemplos: 755 · rwxr-xr-x · u+x,g-w · a=r")
        who, op, perms = m.groups()
        explicit_who = bool(who)
        who = who or "a"
        if "a" in who:
            who = "ugo"
        mask = 0
        affected = 0
        for w in who:
            sh = {"u": 6, "g": 3, "o": 0}[w]
            affected |= 0o7 << sh
            affected |= {"u": 0o4000, "g": 0o2000, "o": 0o1000}[w]   # como coreutils: u incluye setuid, g setgid, o sticky
            for p in perms:
                if p == "r":
                    mask |= 4 << sh
                elif p == "w":
                    mask |= 2 << sh
                elif p == "x":
                    mask |= 1 << sh
                elif p == "X" and (is_dir or current & 0o111):
                    mask |= 1 << sh
                elif p == "s":
                    mask |= 0o4000 if w == "u" else 0o2000 if w == "g" else 0
                elif p == "t":
                    mask |= 0o1000
        if not explicit_who and "t" in perms:
            mask |= 0o1000
        if op == "+":
            mode |= mask
        elif op == "-":
            mode &= ~mask
        else:
            keep = 0
            if is_dir and "s" not in perms:   # en carpetas '=' conserva setuid/setgid salvo que se pida explícitamente
                keep = affected & 0o6000 & mode
            mode = (mode & ~affected) | mask | keep
    return mode & 0o7777


def explain_mode(mode: int, is_dir: bool = False) -> list[str]:
    """Descripción en español, línea por línea."""
    out = []
    names = (("el PROPIETARIO", 6), ("el GRUPO", 3), ("TODOS LOS DEMÁS", 0))
    noun = "la carpeta" if is_dir else "el archivo"
    for who, sh in names:
        bits = (mode >> sh) & 7
        acts = []
        if bits & 4:
            acts.append("listar contenido" if is_dir else "leer")
        if bits & 2:
            acts.append("crear/borrar dentro" if is_dir else "modificar")
        if bits & 1:
            acts.append("entrar en ella" if is_dir else "ejecutar")
        out.append(f"{who}: " + (", ".join(acts) if acts else "NO tiene ningún acceso") + f" ({noun})")
    if mode & 0o4000:
        out.append("SETUID: el programa se ejecuta con los privilegios de su propietario (¡cuidado!)." if not is_dir else "SETUID en carpeta (sin efecto en Linux).")
    if mode & 0o2000:
        out.append("SETGID: " + ("los archivos nuevos heredan el grupo de la carpeta." if is_dir else "se ejecuta con el grupo del archivo."))
    if mode & 0o1000:
        out.append("STICKY: " + ("solo el dueño del archivo (o root) puede borrarlo dentro de la carpeta." if is_dir else "bit sticky (sin efecto relevante en ficheros)."))
    return out


def risk_notes(mode: int, is_dir: bool = False) -> list[str]:
    notes = []
    if mode & 0o002 and not (is_dir and mode & 0o1000):
        notes.append("Cualquier usuario puede modificarlo (world-writable).")
    if mode & 0o4000:
        notes.append("Tiene bit SETUID.")
    if mode & 0o2000 and not is_dir:
        notes.append("Tiene bit SETGID.")
    if mode & 0o007 == 0o007 and not (is_dir and mode & 0o1000):
        notes.append("Acceso total para 'otros' (777-like).")
    return notes


def umask_effect(umask: int) -> tuple[str, str]:
    return f"{0o666 & ~umask:03o}", f"{0o777 & ~umask:03o}"


# ------------------------------------------------------------- consulta
def stat_info(path: str) -> dict:
    st = os.lstat(path)
    try:
        owner = pwd.getpwuid(st.st_uid).pw_name
    except KeyError:
        owner = str(st.st_uid)
    try:
        group = grp.getgrgid(st.st_gid).gr_name
    except KeyError:
        group = str(st.st_gid)
    mode = stat.S_IMODE(st.st_mode)
    return {"path": path, "mode": mode, "octal": f"{mode:04o}", "symbolic": mode_to_symbolic(mode, stat.S_ISDIR(st.st_mode), stat.S_ISLNK(st.st_mode)),
            "owner": owner, "group": group, "uid": st.st_uid, "gid": st.st_gid, "size": st.st_size,
            "is_dir": stat.S_ISDIR(st.st_mode), "is_link": stat.S_ISLNK(st.st_mode), "mtime": st.st_mtime}


def check_path(path: str) -> str:
    path = os.path.expanduser(path)
    if not os.path.lexists(path):
        raise AdminError(f"La ruta '{path}' no existe.")
    return os.path.abspath(path)


CRITICAL_PATHS = {"/", "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot", "/var", "/dev", "/proc", "/sys", "/root", "/home"}


def guard_recursive(path: str) -> None:
    if os.path.realpath(path) in CRITICAL_PATHS:
        raise AdminError(f"Por seguridad no se permiten cambios RECURSIVOS sobre '{path}'.")


# -------------------------------------------------------------- cambios
def chmod(path: str, mode_text: str, recursive: bool = False, dirs_only: bool = False, files_only: bool = False) -> str:
    path = check_path(path)
    if recursive:
        guard_recursive(path)
    cur = os.lstat(path).st_mode
    mode = parse_mode(mode_text, stat.S_IMODE(cur), stat.S_ISDIR(cur))
    octal = f"{mode:05o}"   # 5 dígitos: también limpia setuid/setgid de carpetas (GNU chmod los conserva con 3-4)
    if recursive and (dirs_only or files_only):
        kind = "d" if dirs_only else "f"
        r = run(["find", path, "-type", kind, "-exec", "chmod", octal, "{}", "+"], mutating=True, timeout=1800)
    else:
        cmd = ["chmod"] + (["-R"] if recursive else []) + [octal, path]
        r = run(cmd, mutating=True, timeout=1800)
    if not r.ok:
        raise AdminError(f"chmod falló: {r.text}")
    core.log_action(f"chmod {octal} {path} recursivo={recursive}")
    return f"Permisos de {path} cambiados a {mode:04o} ({mode_to_symbolic(mode)})"


def chown(path: str, owner: str | None, group: str | None, recursive: bool = False) -> str:
    path = check_path(path)
    if recursive:
        guard_recursive(path)
    if not owner and not group:
        raise AdminError("Indica propietario y/o grupo.")
    if owner:
        try:
            pwd.getpwnam(owner)
        except KeyError:
            raise AdminError(f"El usuario '{owner}' no existe.")
    if group:
        try:
            grp.getgrnam(group)
        except KeyError:
            raise AdminError(f"El grupo '{group}' no existe.")
    spec = f"{owner or ''}:{group}" if group else owner
    cmd = ["chown"] + (["-R"] if recursive else []) + [spec, path]
    r = run(cmd, mutating=True, timeout=1800)
    if not r.ok:
        raise AdminError(f"chown falló: {r.text}")
    core.log_action(f"chown {spec} {path} recursivo={recursive}")
    return f"Propietario de {path}: {spec}"


def apply_template(path: str, key: str, recursive: bool = True) -> str:
    path = check_path(path)
    t = next((x for x in TEMPLATES if x[0] == key), None)
    if not t:
        raise AdminError("Plantilla desconocida.")
    if recursive:
        guard_recursive(path)
    _, name, fmode, dmode, _ = t
    fmode, dmode = f"{int(fmode, 8):05o}", f"{int(dmode, 8):05o}"   # 5 dígitos: chmod también limpia setgid/sticky previos
    if os.path.isdir(path) and recursive:
        r1 = run(["find", path, "-type", "d", "-exec", "chmod", dmode, "{}", "+"], mutating=True, timeout=1800)
        r2 = run(["find", path, "-type", "f", "-exec", "chmod", fmode, "{}", "+"], mutating=True, timeout=1800)
        if not (r1.ok and r2.ok):
            raise AdminError(f"No se pudo aplicar la plantilla: {r1.text or r2.text}")
    else:
        m = dmode if os.path.isdir(path) else fmode
        r = run(["chmod", m, path], mutating=True)
        if not r.ok:
            raise AdminError(r.text)
    core.log_action(f"plantilla {key} aplicada a {path}")
    return f"Plantilla '{name}' aplicada a {path} (ficheros {fmode}, carpetas {dmode})"


def set_special(path: str, setuid: bool | None = None, setgid: bool | None = None, sticky: bool | None = None) -> str:
    path = check_path(path)
    ops = []
    if setuid is not None:
        ops.append(("u+s" if setuid else "u-s"))
    if setgid is not None:
        ops.append(("g+s" if setgid else "g-s"))
    if sticky is not None:
        ops.append(("+t" if sticky else "-t"))
    if not ops:
        raise AdminError("Sin cambios.")
    r = run(["chmod", ",".join(ops), path], mutating=True)
    if not r.ok:
        raise AdminError(f"chmod falló: {r.text}")
    core.log_action(f"chmod especial {ops} {path}")
    return f"Bits especiales actualizados ({', '.join(ops)})"


# -------------------------------------------------------------- ACL
def acl_available() -> bool:
    return have("getfacl") and have("setfacl")


def get_acl(path: str) -> list[str]:
    if not have("getfacl"):
        raise AdminError("Este sistema no tiene ACL (instala el paquete 'acl').")
    r = run(["getfacl", "-p", "--omit-header", check_path(path)])
    if not r.ok:
        raise AdminError(r.text)
    return [l for l in r.out.splitlines() if l.strip()]


def set_acl(path: str, kind: str, name: str, perms: str, recursive: bool = False, default: bool = False) -> str:
    """kind: 'u' o 'g'. perms: rwx, r-x ..."""
    if not acl_available():
        raise AdminError("Este sistema no tiene ACL (instala el paquete 'acl').")
    path = check_path(path)
    if not re.fullmatch(r"[r-][w-][x-]", perms):
        raise AdminError("Permisos ACL no válidos (ejemplo: rwx, r-x, r--).")
    if kind == "u":
        pwd.getpwnam(name) if _exists_user(name) else _raise(f"El usuario '{name}' no existe.")
    else:
        _exists_group(name) or _raise(f"El grupo '{name}' no existe.")
    entry = f"{'d:' if default else ''}{kind}:{name}:{perms}"
    r = run(["setfacl"] + (["-R"] if recursive else []) + ["-m", entry, path], mutating=True, timeout=1800)
    if not r.ok:
        raise AdminError(f"setfacl falló: {r.text}")
    core.log_action(f"setfacl {entry} {path}")
    return f"ACL aplicada: {entry} en {path}"


def remove_acl(path: str, recursive: bool = False) -> str:
    r = run(["setfacl"] + (["-R"] if recursive else []) + ["-b", check_path(path)], mutating=True)
    if not r.ok:
        raise AdminError(r.text)
    return "ACL eliminadas"


def _raise(msg: str):
    raise AdminError(msg)


def _exists_user(n: str) -> bool:
    try:
        pwd.getpwnam(n)
        return True
    except KeyError:
        return False


def _exists_group(n: str) -> bool:
    try:
        grp.getgrnam(n)
        return True
    except KeyError:
        return False


# ---------------------------------------------- atributos (chattr/lsattr)
def get_attrs(path: str) -> str:
    if not have("lsattr"):
        return ""
    r = run(["lsattr", "-d", check_path(path)])
    return r.out.split()[0] if r.ok and r.out.split() else ""


def set_immutable(path: str, on: bool) -> str:
    if not have("chattr"):
        raise AdminError("chattr no disponible.")
    r = run(["chattr", "+i" if on else "-i", check_path(path)], mutating=True)
    if not r.ok:
        raise AdminError(f"chattr falló (¿el sistema de ficheros lo soporta?): {r.text}")
    core.log_action(f"chattr {'+i' if on else '-i'} {path}")
    return f"{path} {'protegido contra cambios y borrado (inmutable)' if on else 'ya no es inmutable'}"


def set_append_only(path: str, on: bool) -> str:
    r = run(["chattr", "+a" if on else "-a", check_path(path)], mutating=True)
    if not r.ok:
        raise AdminError(f"chattr falló: {r.text}")
    return f"{path} {'solo admite añadir datos (append-only)' if on else 'vuelve a ser normal'}"


# --------------------------------------------------------------- auditoría
def fix_ssh_dir(user_home: str, uid: int, gid: int) -> list[str]:
    changes = []
    ssh = os.path.join(user_home, ".ssh")
    if not os.path.isdir(ssh):
        raise AdminError(f"{ssh} no existe.")
    run(["chmod", "700", ssh], mutating=True)
    run(["chown", f"{uid}:{gid}", ssh], mutating=True)
    changes.append(f"{ssh} -> 700")
    for f in os.listdir(ssh) if os.access(ssh, os.R_OK) else []:
        p = os.path.join(ssh, f)
        if os.path.isfile(p):
            m = "644" if f.endswith(".pub") else "600"
            run(["chmod", m, p], mutating=True)
            run(["chown", f"{uid}:{gid}", p], mutating=True)
            changes.append(f"{p} -> {m}")
    return changes


def audit_path(path: str, max_items: int = 200, timeout: float = 180) -> dict[str, list[str]]:
    """Busca permisos peligrosos bajo una ruta: world-writable, setuid/setgid, sin dueño."""
    path = check_path(path)
    res: dict[str, list[str]] = {}
    checks = {
        "Escribibles por cualquiera (world-writable)": ["-xdev", "-type", "f", "-perm", "-0002"],
        "Carpetas escribibles por todos SIN sticky": ["-xdev", "-type", "d", "-perm", "-0002", "!", "-perm", "-1000"],
        "Archivos SETUID": ["-xdev", "-type", "f", "-perm", "-4000"],
        "Archivos SETGID": ["-xdev", "-type", "f", "-perm", "-2000"],
        "Sin propietario válido (huérfanos)": ["-xdev", "(", "-nouser", "-o", "-nogroup", ")"],
    }
    for title, args in checks.items():
        r = run(["find", path] + args + ["-print"], root=True, timeout=timeout)
        res[title] = r.lines()[:max_items]
    return res
