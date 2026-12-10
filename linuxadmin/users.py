"""Gestión completa de usuarios, grupos, contraseñas, sudo y claves SSH."""
from __future__ import annotations

import datetime
import grp
import os
import pwd
import re
import secrets
import string
import tempfile
from dataclasses import dataclass, field

from . import backup, core, distro
from .core import AdminError, State, have, read_file, run

USERNAME_RE = re.compile(r"^[a-z_][a-z0-9_-]{0,31}\$?$")
GROUPNAME_RE = USERNAME_RE
PROTECTED_USERS = {"root"}
LOCK_EXPIRE_DAY = 1  # 'usermod -e 1' = cuenta expirada el 2-ene-1970 (bloquea también SSH por clave)


# ------------------------------------------------------------------ modelo
@dataclass
class UserInfo:
    name: str
    uid: int
    gid: int
    comment: str
    home: str
    shell: str
    pw_field: str = ""          # campo de contraseña de /etc/shadow ('' si no legible)
    shadow_known: bool = False
    last_change: int | None = None   # días desde 1970
    min_days: int | None = None
    max_days: int | None = None
    warn_days: int | None = None
    inactive_days: int | None = None
    expire_day: int | None = None
    groups: list[str] = field(default_factory=list)
    primary_group: str = ""

    @property
    def is_system(self) -> bool:
        return self.uid < _uid_min() or self.uid == 65534

    @property
    def has_login_shell(self) -> bool:
        return self.shell not in ("", "/usr/sbin/nologin", "/sbin/nologin", "/bin/false", "/usr/bin/false",
                                  "/usr/bin/nologin", "/bin/sync", "/sbin/shutdown", "/sbin/halt")

    @property
    def locked(self) -> bool:
        return (self.pw_field.startswith("!") and len(self.pw_field) > 1 and self.pw_field not in ("!!", "!*")) \
            or self.expire_day == LOCK_EXPIRE_DAY

    @property
    def password_locked(self) -> bool:
        return self.pw_field.startswith("!")

    @property
    def no_password(self) -> bool:
        return self.shadow_known and self.pw_field == ""

    @property
    def has_password(self) -> bool:
        return bool(self.pw_field) and self.pw_field[0] not in "!*"

    @property
    def expired(self) -> bool:
        if self.expire_day is None or self.expire_day < 0 or self.expire_day == LOCK_EXPIRE_DAY:
            return False
        return self.expire_day < _today_days()

    @property
    def expire_date(self) -> str:
        return days_to_date(self.expire_day)

    @property
    def last_change_date(self) -> str:
        return days_to_date(self.last_change)

    @property
    def status(self) -> str:
        if self.expire_day == LOCK_EXPIRE_DAY:
            return "bloqueada"
        if self.expired:
            return "expirada"
        if self.no_password and self.has_login_shell:
            return "SIN CLAVE"
        if self.pw_field.startswith("!") and len(self.pw_field) > 1 and self.pw_field not in ("!!", "!*"):
            return "bloqueada"
        if not self.has_login_shell:
            return "sin login"
        if self.shadow_known and not self.has_password:
            return "sin clave"
        return "activa"


def _today_days() -> int:
    return (datetime.date.today() - datetime.date(1970, 1, 1)).days


def days_to_date(d: int | None) -> str:
    if d is None or d < 0 or d >= 99999:
        return "nunca"
    if d == 0:
        return "cambio forzado"
    try:
        return (datetime.date(1970, 1, 1) + datetime.timedelta(days=d)).isoformat()
    except OverflowError:
        return "nunca"


def date_to_days(text: str) -> int:
    try:
        d = datetime.date.fromisoformat(text.strip())
    except ValueError:
        raise AdminError(f"Fecha no válida '{text}'. Usa el formato AAAA-MM-DD (ej. 2027-12-31).")
    return (d - datetime.date(1970, 1, 1)).days


def _uid_min() -> int:
    m = re.search(r"^\s*UID_MIN\s+(\d+)", read_file("/etc/login.defs"), re.M)
    return int(m.group(1)) if m else 1000


def _uid_max() -> int:
    m = re.search(r"^\s*UID_MAX\s+(\d+)", read_file("/etc/login.defs"), re.M)
    return int(m.group(1)) if m else 60000


def read_shadow(path: str = "/etc/shadow") -> dict[str, list[str]]:
    text = ""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except PermissionError:
        r = run(["cat", path], root=True)
        text = r.out if r.ok else ""
    except OSError:
        text = ""
    data = {}
    for line in text.splitlines():
        parts = line.split(":")
        if len(parts) >= 9:
            data[parts[0]] = parts
    return data


def _int_or_none(s: str) -> int | None:
    try:
        return int(s)
    except (ValueError, TypeError):
        return None


def list_users(include_system: bool = True, passwd_path: str | None = None) -> list[UserInfo]:
    shadow = read_shadow()
    groups_by_user: dict[str, list[str]] = {}
    gid_name = {}
    for g in grp.getgrall():
        gid_name[g.gr_gid] = g.gr_name
        for m in g.gr_mem:
            groups_by_user.setdefault(m, []).append(g.gr_name)
    users = []
    for p in pwd.getpwall():
        u = UserInfo(p.pw_name, p.pw_uid, p.pw_gid, p.pw_gecos, p.pw_dir, p.pw_shell)
        u.primary_group = gid_name.get(p.pw_gid, str(p.pw_gid))
        u.groups = sorted(set(groups_by_user.get(p.pw_name, [])) | {u.primary_group})
        s = shadow.get(p.pw_name)
        if s:
            u.shadow_known = True
            u.pw_field = s[1]
            u.last_change, u.min_days, u.max_days = _int_or_none(s[2]), _int_or_none(s[3]), _int_or_none(s[4])
            u.warn_days, u.inactive_days, u.expire_day = _int_or_none(s[5]), _int_or_none(s[6]), _int_or_none(s[7])
        users.append(u)
    users.sort(key=lambda x: x.uid)
    return [u for u in users if include_system or not u.is_system]


def get_user(name: str) -> UserInfo | None:
    for u in list_users():
        if u.name == name:
            return u
    return None


def require_user(name: str) -> UserInfo:
    u = get_user(name)
    if not u:
        raise AdminError(f"El usuario '{name}' no existe.")
    return u


def user_exists(name: str) -> bool:
    try:
        pwd.getpwnam(name)
        return True
    except KeyError:
        return False


def group_exists(name: str) -> bool:
    try:
        grp.getgrnam(name)
        return True
    except KeyError:
        return False


def logged_in_users() -> dict[str, int]:
    """Usuarios con sesiones abiertas -> número de sesiones."""
    out: dict[str, int] = {}
    for line in run(["who"]).lines():
        out[line.split()[0]] = out.get(line.split()[0], 0) + 1
    return out


def user_processes(name: str) -> list[str]:
    return run(["ps", "-u", name, "-o", "pid=,comm="]).lines()


def last_logins() -> dict[str, str]:
    """Último acceso por usuario (según lastlog). Ausente = nunca."""
    out: dict[str, str] = {}
    if not have("lastlog"):
        return out
    r = run(["lastlog"])
    for line in r.lines()[1:]:
        if "**Never logged in**" in line:
            continue
        m = re.match(r"^(\S+)\s+\S+\s+\S*\s*(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip()
    return out


def dir_size(path: str, timeout: float = 30) -> int | None:
    if not os.path.isdir(path):
        return None
    r = run(["du", "-sb", path], timeout=timeout, root=True)
    try:
        return int(r.out.split()[0])
    except (IndexError, ValueError):
        return None


# ------------------------------------------------------------ validaciones
def validate_username(name: str) -> str | None:
    if not name:
        return "El nombre no puede estar vacío."
    if len(name) > 32:
        return "Máximo 32 caracteres."
    if not USERNAME_RE.match(name):
        return "Usa solo minúsculas, números, '_' y '-', empezando por letra o '_' (ej: maria_lopez)."
    return None


def validate_groupname(name: str) -> str | None:
    return validate_username(name).replace("nombre", "nombre de grupo") if validate_username(name) else None


def normalize_username(text: str) -> str:
    """'María López' -> 'maria.lopez' simplificado a 'marialopez' válido."""
    import unicodedata
    t = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9_-]+", "", t.replace(" ", "_").replace(".", "_"))
    if not t or not re.match(r"[a-z_]", t[0]):
        t = "u" + t
    return t[:32]


# ---------------------------------------------------------- contraseñas
AMBIGUOUS = set("Il1O0o|`'\"")
SYMBOLS = "!@#$%^&*()-_=+[]{};:,.?"
WORDS = ("sol luna mar rio monte nube trigo cielo fuego roble lince zorro halcon puente faro piedra bosque "
         "arena viento tigre cobre plata nieve trueno jardin ancla brujula cometa delta eco fuente glaciar "
         "isla jade koala lago mirlo nogal olivo pino quetzal roca selva tundra valle yedra zafiro").split()


def generate_password(length: int = 16, symbols: bool = True, avoid_ambiguous: bool = True) -> str:
    length = max(8, min(length, 128))
    pools = [string.ascii_lowercase, string.ascii_uppercase, string.digits] + ([SYMBOLS] if symbols else [])
    if avoid_ambiguous:
        pools = ["".join(ch for ch in p if ch not in AMBIGUOUS) for p in pools]
    pw = [secrets.choice(p) for p in pools]
    allchars = "".join(pools)
    pw += [secrets.choice(allchars) for _ in range(length - len(pw))]
    secrets.SystemRandom().shuffle(pw)
    return "".join(pw)


def generate_passphrase(words: int = 4, sep: str = "-") -> str:
    ws = [secrets.choice(WORDS) for _ in range(words)]
    return sep.join(ws) + sep + str(secrets.randbelow(900) + 100)


def password_strength(pw: str) -> tuple[int, str, list[str]]:
    """Puntuación 0-100, etiqueta y consejos."""
    tips = []
    score = min(len(pw), 20) * 3
    classes = sum(bool(re.search(p, pw)) for p in (r"[a-z]", r"[A-Z]", r"\d", r"[^A-Za-z0-9]"))
    score += classes * 10
    if len(pw) < 10:
        tips.append("Usa al menos 12 caracteres.")
    if classes < 3:
        tips.append("Mezcla mayúsculas, minúsculas, números y símbolos.")
    if re.search(r"(.)\1{2,}", pw):
        score -= 10
        tips.append("Evita repetir el mismo carácter varias veces.")
    if re.search(r"(?i)(1234|abcd|qwert|password|contrase|admin|letmein|welcome)", pw):
        score -= 30
        tips.append("Contiene un patrón muy común; es fácil de adivinar.")
    score = max(0, min(100, score))
    label = "muy débil" if score < 35 else "débil" if score < 55 else "aceptable" if score < 75 else "fuerte" if score < 90 else "excelente"
    return score, label, tips


# ------------------------------------------------------------ creación
@dataclass
class UserSpec:
    name: str
    password: str | None = None
    generate_password: bool = False
    full_name: str = ""
    shell: str | None = None
    home: str | None = None
    uid: int | None = None
    primary_group: str | None = None      # nombre de grupo; si no existe se crea cuando create_groups
    groups: list[str] = field(default_factory=list)
    expire_date: str | None = None        # AAAA-MM-DD
    sudo: bool = False
    force_change: bool = False
    create_home: bool = True
    system: bool = False
    ssh_key: str | None = None
    min_days: int | None = None
    max_days: int | None = None
    warn_days: int | None = None
    inactive_days: int | None = None
    home_mode: str | None = None          # p. ej. '750'
    create_groups: bool = True
    locked: bool = False


@dataclass
class CreateResult:
    name: str
    uid: int | None = None
    password: str | None = None
    home: str = ""
    warnings: list[str] = field(default_factory=list)
    simulated: bool = False


def _fail(r: core.Result, what: str) -> None:
    if not r.ok:
        raise AdminError(f"{what}: {r.text or 'error desconocido'} (código {r.rc})")


def validate_spec(spec: UserSpec) -> list[str]:
    errs = []
    e = validate_username(spec.name)
    if e:
        errs.append(e)
    elif user_exists(spec.name):
        errs.append(f"El usuario '{spec.name}' ya existe.")
    if spec.uid is not None:
        if spec.uid < 0 or spec.uid > 4294967294:
            errs.append("UID fuera de rango.")
        else:
            try:
                other = pwd.getpwuid(spec.uid).pw_name
                errs.append(f"El UID {spec.uid} ya lo usa '{other}'.")
            except KeyError:
                pass
    if spec.shell and spec.shell not in distro.valid_shells() and not os.path.exists(spec.shell):
        errs.append(f"La shell '{spec.shell}' no existe en este sistema.")
    if spec.home and not spec.home.startswith("/"):
        errs.append("El directorio personal debe ser una ruta absoluta (empieza por /).")
    if spec.expire_date:
        try:
            datetime.date.fromisoformat(spec.expire_date)
        except ValueError:
            errs.append(f"Fecha de expiración no válida '{spec.expire_date}' (usa AAAA-MM-DD).")
    if spec.password is not None and ("\n" in spec.password or "\r" in spec.password):
        errs.append("La contraseña no puede contener saltos de línea.")
    if spec.primary_group and not group_exists(spec.primary_group) and not spec.create_groups:
        errs.append(f"El grupo principal '{spec.primary_group}' no existe.")
    if spec.primary_group and validate_username(spec.primary_group) and not group_exists(spec.primary_group):
        errs.append(f"Nombre de grupo no válido '{spec.primary_group}'.")
    for g in spec.groups:
        if not group_exists(g) and not spec.create_groups:
            errs.append(f"El grupo '{g}' no existe.")
        if not group_exists(g) and validate_username(g):
            errs.append(f"Nombre de grupo no válido '{g}'.")
    if spec.ssh_key and not valid_ssh_key(spec.ssh_key):
        errs.append("La clave SSH pública no tiene un formato válido.")
    if spec.home_mode and not re.fullmatch(r"[0-7]{3,4}", spec.home_mode):
        errs.append("El modo del home debe ser octal, p. ej. 750.")
    for label, v in (("min_days", spec.min_days), ("max_days", spec.max_days), ("warn_days", spec.warn_days),
                     ("inactive_days", spec.inactive_days)):
        if v is not None and v < -1:
            errs.append(f"{label} no válido.")
    return errs


def ensure_group(name: str) -> bool:
    """Crea el grupo si no existe. Devuelve True si lo creó."""
    if group_exists(name):
        return False
    create_group(name, snapshot=False)
    return True


def create_user(spec: UserSpec, snapshot: bool = True) -> CreateResult:
    errs = validate_spec(spec)
    if errs:
        raise AdminError("; ".join(errs))
    if snapshot:
        backup.snapshot(f"crear-{spec.name}")
    res = CreateResult(spec.name)
    for g in ([spec.primary_group] if spec.primary_group else []) + list(spec.groups):
        if g and not group_exists(g):
            if State.dry_run:
                res.warnings.append(f"(simulado) se crearía el grupo '{g}'")
            else:
                ensure_group(g)
                res.warnings.append(f"Grupo '{g}' creado automáticamente")
    dist = distro.current()
    if dist.has_useradd:
        cmd = ["useradd"]
        cmd += ["-m"] if spec.create_home and not spec.system else ["-M"]
        if spec.system:
            cmd.append("-r")
        if spec.shell:
            cmd += ["-s", spec.shell]
        elif spec.system:
            cmd += ["-s", dist.nologin]
        else:
            cmd += ["-s", distro.default_shell()]
        if spec.full_name:
            cmd += ["-c", spec.full_name.replace(":", " ").replace("\n", " ")]
        if spec.home:
            cmd += ["-d", spec.home]
        if spec.uid is not None:
            cmd += ["-u", str(spec.uid)]
        if spec.primary_group:
            cmd += ["-g", spec.primary_group]
        if spec.groups:
            cmd += ["-G", ",".join(spec.groups)]
        if spec.expire_date:
            cmd += ["-e", spec.expire_date]
        cmd.append(spec.name)
        _fail(run(cmd, mutating=True), f"No se pudo crear '{spec.name}'")
    else:  # BusyBox / Alpine
        cmd = ["adduser", "-D"]
        if spec.shell:
            cmd += ["-s", spec.shell]
        if spec.home:
            cmd += ["-h", spec.home]
        if spec.full_name:
            cmd += ["-g", spec.full_name]
        if spec.uid is not None:
            cmd += ["-u", str(spec.uid)]
        if spec.system:
            cmd.append("-S")
        cmd.append(spec.name)
        _fail(run(cmd, mutating=True), f"No se pudo crear '{spec.name}'")
        for g in spec.groups:
            run(["addgroup", spec.name, g], mutating=True)
    res.simulated = State.dry_run
    # contraseña
    pw = spec.password
    if pw is None and spec.generate_password:
        pw = generate_password()
    if pw is not None:
        set_password(spec.name, pw, snapshot=False)
        res.password = pw
    if spec.locked:
        lock_user(spec.name, snapshot=False)
    for flag, val in (("-m", spec.min_days), ("-M", spec.max_days), ("-W", spec.warn_days), ("-I", spec.inactive_days)):
        if val is not None and have("chage"):
            _fail(run(["chage", flag, str(val), spec.name], mutating=True), "chage")
    if spec.force_change and have("chage"):
        _fail(run(["chage", "-d", "0", spec.name], mutating=True), "No se pudo forzar el cambio de clave")
    if spec.sudo:
        grant_sudo(spec.name, snapshot=False)
    if spec.home_mode:
        h = spec.home or f"/home/{spec.name}"
        run(["chmod", spec.home_mode, h], mutating=True)
    if spec.ssh_key:
        add_ssh_key(spec.name, spec.ssh_key)
    if not State.dry_run:
        u = get_user(spec.name)
        if u:
            res.uid, res.home = u.uid, u.home
    core.log_action(f"usuario creado: {spec.name}")
    return res


def set_password(name: str, password: str, snapshot: bool = True) -> None:
    if "\n" in password or "\r" in password:
        raise AdminError("La contraseña no puede contener saltos de línea.")
    require_user_unless_dry(name)
    if snapshot:
        backup.snapshot(f"clave-{name}")
    if have("chpasswd"):
        _fail(run(["chpasswd"], input=f"{name}:{password}\n", mutating=True), "No se pudo cambiar la contraseña")
    else:
        _fail(run(["passwd", name], input=f"{password}\n{password}\n", mutating=True), "No se pudo cambiar la contraseña")


def require_user_unless_dry(name: str) -> None:
    if not user_exists(name) and not State.dry_run:
        raise AdminError(f"El usuario '{name}' no existe.")


# --------------------------------------------------- bloqueo / desbloqueo
def lock_user(name: str, full: bool = True, kill_sessions: bool = False, snapshot: bool = True) -> str:
    """Bloquea la cuenta. full=True: bloquea contraseña Y expira la cuenta (también corta SSH por clave)."""
    u = require_user_unless_dry_get(name)
    if name in PROTECTED_USERS:
        raise AdminError("No se permite bloquear a root desde esta herramienta.")
    if u and u.uid == os.getuid() and not State.dry_run:
        raise AdminError("No puedes bloquear tu propia cuenta mientras la usas.")
    if snapshot:
        backup.snapshot(f"bloquear-{name}")
    cmd = ["usermod", "-L"] + (["-e", str(LOCK_EXPIRE_DAY)] if full else []) + [name]
    if not have("usermod"):
        cmd = ["passwd", "-l", name]
    _fail(run(cmd, mutating=True), f"No se pudo bloquear '{name}'")
    if kill_sessions:
        kill_user_processes(name)
    core.log_action(f"usuario bloqueado: {name} (completo={full})")
    return f"Usuario '{name}' bloqueado" + (" (contraseña y cuenta)" if full else " (solo contraseña)")


def require_user_unless_dry_get(name: str) -> UserInfo | None:
    u = get_user(name)
    if not u and not State.dry_run:
        raise AdminError(f"El usuario '{name}' no existe.")
    return u


def unlock_user(name: str, snapshot: bool = True) -> str:
    u = require_user_unless_dry_get(name)
    if snapshot:
        backup.snapshot(f"desbloquear-{name}")
    cmd = ["usermod", "-U"]
    if u and u.expire_day == LOCK_EXPIRE_DAY:
        cmd += ["-e", ""]
    cmd.append(name)
    r = run(cmd, mutating=True)
    if not r.ok and "unlocking the user's password would result in a passwordless account" in r.err:
        raise AdminError("Esta cuenta no tiene contraseña: desbloquearla la dejaría SIN clave. Asigna una contraseña primero.")
    _fail(r, f"No se pudo desbloquear '{name}'")
    core.log_action(f"usuario desbloqueado: {name}")
    return f"Usuario '{name}' desbloqueado"


def kill_user_processes(name: str) -> int:
    procs = user_processes(name)
    if procs:
        run(["pkill", "-KILL", "-u", name], mutating=True)
    return len(procs)


# ---------------------------------------------------------- eliminación
def delete_user(name: str, remove_home: bool = True, backup_home: str | None = None, kill: bool = True,
                force: bool = False, snapshot: bool = True) -> str:
    u = require_user_unless_dry_get(name)
    if name in PROTECTED_USERS or (u and u.uid == 0):
        raise AdminError("No se permite eliminar al superusuario.")
    if u and u.uid == os.getuid() and not State.dry_run:
        raise AdminError("No puedes eliminar la cuenta con la que estás trabajando.")
    if u and u.is_system and not force:
        raise AdminError(f"'{name}' es una cuenta del sistema (UID {u.uid}). Eliminarla puede romper servicios. Usa force.")
    if snapshot:
        backup.snapshot(f"eliminar-{name}")
    msg = []
    if backup_home and u and os.path.isdir(u.home):
        os.makedirs(backup_home, exist_ok=True)
        stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        tarpath = os.path.join(backup_home, f"home-{name}-{stamp}.tar.gz")
        r = run(["tar", "-czf", tarpath, "-C", os.path.dirname(u.home.rstrip("/")) or "/", os.path.basename(u.home.rstrip("/"))],
                mutating=True, root=True, timeout=1800)
        if not r.ok and r.rc != 1:  # rc 1 = ficheros cambiados durante la lectura (no es crítico)
            raise AdminError(f"No se pudo guardar la copia del home, se cancela el borrado: {r.text}")
        run(["chmod", "600", tarpath], mutating=True)
        msg.append(f"copia del home en {tarpath}")
    if kill:
        n = kill_user_processes(name)
        if n:
            msg.append(f"{n} procesos terminados")
    if have("crontab"):
        run(["crontab", "-r", "-u", name], mutating=True)
    cmd = ["userdel"] + (["-r"] if remove_home else []) + (["-f"] if force else []) + [name]
    if not have("userdel"):
        cmd = ["deluser"] + (["--remove-home"] if remove_home else []) + [name]
    r = run(cmd, mutating=True)
    if not r.ok and (user_exists(name) and not State.dry_run):
        raise AdminError(f"No se pudo eliminar '{name}': {r.text}")
    if sudoers_file(name) and os.path.exists(sudoers_file(name)):
        run(["rm", "-f", sudoers_file(name)], mutating=True)
    core.log_action(f"usuario eliminado: {name} (home={'sí' if remove_home else 'no'})")
    return f"Usuario '{name}' eliminado" + (" · " + " · ".join(msg) if msg else "")


# --------------------------------------------------------- modificación
def modify(name: str, *, shell: str | None = None, comment: str | None = None, home: str | None = None,
           move_home: bool = False, uid: int | None = None, primary_group: str | None = None,
           expire: str | None = None, snapshot: bool = True) -> str:
    """Modifica atributos con usermod. expire: 'AAAA-MM-DD', '' (nunca)."""
    require_user_unless_dry(name)
    cmd = ["usermod"]
    if shell:
        if not os.path.exists(shell):
            raise AdminError(f"La shell '{shell}' no existe.")
        cmd += ["-s", shell]
    if comment is not None:
        cmd += ["-c", comment.replace(":", " ")]
    if home:
        cmd += ["-d", home] + (["-m"] if move_home else [])
    if uid is not None:
        try:
            other = pwd.getpwuid(uid).pw_name
            if other != name:
                raise AdminError(f"El UID {uid} ya está usado por '{other}'.")
        except KeyError:
            pass
        cmd += ["-u", str(uid)]
    if primary_group:
        ensure_group(primary_group) if not State.dry_run else None
        cmd += ["-g", primary_group]
    if expire is not None:
        if expire:
            date_to_days(expire)
        cmd += ["-e", expire]
    if len(cmd) == 1:
        raise AdminError("No se indicó ningún cambio.")
    if snapshot:
        backup.snapshot(f"modificar-{name}")
    _fail(run(cmd + [name], mutating=True), f"No se pudo modificar '{name}'")
    core.log_action(f"usuario modificado: {name} {cmd[1:]}")
    return f"Usuario '{name}' modificado"


def rename_user(old: str, new: str, rename_home: bool = True, rename_group: bool = True) -> str:
    e = validate_username(new)
    if e:
        raise AdminError(e)
    u = require_user_unless_dry_get(old)
    if user_exists(new):
        raise AdminError(f"Ya existe un usuario llamado '{new}'.")
    if old in PROTECTED_USERS:
        raise AdminError("No se puede renombrar a root.")
    if user_processes(old) and not State.dry_run:
        raise AdminError(f"'{old}' tiene procesos en ejecución. Ciérralos o bloquea la cuenta primero.")
    backup.snapshot(f"renombrar-{old}")
    cmd = ["usermod", "-l", new]
    if rename_home and u and u.home == f"/home/{old}":
        cmd += ["-d", f"/home/{new}", "-m"]
    _fail(run(cmd + [old], mutating=True), f"No se pudo renombrar '{old}'")
    if rename_group and group_exists(old) and not group_exists(new):
        run(["groupmod", "-n", new, old], mutating=True)
    core.log_action(f"usuario renombrado {old} -> {new}")
    return f"'{old}' ahora se llama '{new}'"


def add_to_groups(name: str, groups: list[str], create_missing: bool = False) -> str:
    require_user_unless_dry(name)
    for g in groups:
        if not group_exists(g):
            if create_missing and not State.dry_run:
                create_group(g, snapshot=False)
            elif not State.dry_run:
                raise AdminError(f"El grupo '{g}' no existe.")
    backup.snapshot(f"grupos-{name}")
    _fail(run(["usermod", "-aG", ",".join(groups), name], mutating=True), "No se pudo añadir a los grupos")
    core.log_action(f"{name} añadido a grupos {groups}")
    return f"'{name}' añadido a: {', '.join(groups)}"


def remove_from_group(name: str, group: str) -> str:
    require_user_unless_dry(name)
    if group_exists(group) is False and not State.dry_run:
        raise AdminError(f"El grupo '{group}' no existe.")
    u = get_user(name)
    if u and u.primary_group == group:
        raise AdminError(f"'{group}' es el grupo principal de '{name}'; cámbialo antes.")
    backup.snapshot(f"quitar-grupo-{name}")
    cmd = ["gpasswd", "-d", name, group] if have("gpasswd") else ["deluser", name, group]
    _fail(run(cmd, mutating=True), "No se pudo quitar del grupo")
    core.log_action(f"{name} quitado del grupo {group}")
    return f"'{name}' ya no pertenece a '{group}'"


def set_aging(name: str, *, min_days: int | None = None, max_days: int | None = None, warn_days: int | None = None,
              inactive_days: int | None = None, expire: str | None = None) -> str:
    require_user_unless_dry(name)
    if not have("chage"):
        raise AdminError("Este sistema no tiene 'chage'.")
    cmd = ["chage"]
    for flag, v in (("-m", min_days), ("-M", max_days), ("-W", warn_days), ("-I", inactive_days)):
        if v is not None:
            cmd += [flag, str(v)]
    if expire is not None:
        cmd += ["-E", expire if expire else "-1"]
    if len(cmd) == 1:
        raise AdminError("No se indicó ningún cambio.")
    backup.snapshot(f"caducidad-{name}")
    _fail(run(cmd + [name], mutating=True), "chage falló")
    core.log_action(f"caducidad modificada para {name}: {cmd[1:]}")
    return "Política de caducidad actualizada"


def force_password_change(name: str) -> str:
    require_user_unless_dry(name)
    _fail(run(["chage", "-d", "0", name], mutating=True), "No se pudo forzar el cambio")
    core.log_action(f"cambio de clave forzado: {name}")
    return f"'{name}' deberá cambiar su contraseña en el próximo acceso"


def aging_report(name: str) -> str:
    return run(["chage", "-l", name], root=True).out


# ------------------------------------------------------------------ sudo
def sudoers_file(name: str) -> str:
    return f"/etc/sudoers.d/90-linuxadmin-{name}"


def is_admin(name: str) -> bool:
    ag = distro.current().admin_group
    u = get_user(name)
    return bool(u and ag in u.groups)


def grant_sudo(name: str, snapshot: bool = True) -> str:
    require_user_unless_dry(name)
    ag = distro.current().admin_group
    if not group_exists(ag) and not State.dry_run:
        ensure_group(ag)
    if snapshot:
        backup.snapshot(f"sudo-{name}")
    _fail(run(["usermod", "-aG", ag, name], mutating=True), "No se pudo conceder sudo")
    core.log_action(f"sudo concedido a {name}")
    return f"'{name}' ahora es administrador (grupo {ag})"


def revoke_sudo(name: str) -> str:
    require_user_unless_dry(name)
    ag = distro.current().admin_group
    backup.snapshot(f"quitar-sudo-{name}")
    if is_admin(name):
        _fail(run(["gpasswd", "-d", name, ag], mutating=True), "No se pudo retirar sudo")
    f = sudoers_file(name)
    if os.path.exists(f):
        run(["rm", "-f", f], mutating=True)
    core.log_action(f"sudo retirado a {name}")
    return f"'{name}' ya no es administrador"


def set_sudo_nopasswd(name: str, enable: bool) -> str:
    """Crea/elimina un fichero en /etc/sudoers.d validado con visudo."""
    require_user_unless_dry(name)
    path = sudoers_file(name)
    if not enable:
        run(["rm", "-f", path], mutating=True)
        return f"'{name}' deberá usar contraseña al hacer sudo"
    content = f"# Generado por LinuxAdmin\n{name} ALL=(ALL:ALL) NOPASSWD: ALL\n"
    if State.dry_run:
        core.log_action(f"[SIMULADO] escribir {path}")
        return "Simulado"
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".sudoers") as tf:
        tf.write(content)
        tmp = tf.name
    try:
        if have("visudo"):
            r = run(["visudo", "-cf", tmp], root=True)
            if not r.ok:
                raise AdminError(f"visudo rechazó la regla: {r.text}")
        _fail(run(["install", "-m", "0440", "-o", "root", "-g", "root", tmp, path], mutating=True), "No se pudo instalar la regla")
    finally:
        os.unlink(tmp)
    core.log_action(f"sudo sin contraseña para {name}")
    return f"'{name}' puede usar sudo sin contraseña (fichero {path})"


def list_sudo_rules() -> list[tuple[str, str]]:
    """Reglas efectivas leídas de /etc/sudoers y /etc/sudoers.d (requiere root)."""
    rules = []
    files = ["/etc/sudoers"]
    r = run(["ls", "/etc/sudoers.d"], root=True)
    files += [f"/etc/sudoers.d/{f}" for f in r.out.split() if not f.startswith("README")]
    for f in files:
        txt = run(["cat", f], root=True).out
        for line in txt.splitlines():
            s = line.strip()
            if s and not s.startswith("#") and not s.startswith("Defaults") and not s.startswith("@") \
                    and not s.startswith("Cmnd_Alias") and not s.startswith("User_Alias"):
                rules.append((f, s))
    return rules


# ------------------------------------------------------------------- SSH
SSH_KEY_RE = re.compile(r"^(ssh-(rsa|ed25519|dss)|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|"
                        r"sk-ecdsa-sha2-nistp256@openssh\.com)\s+[A-Za-z0-9+/=]{20,}(\s+.*)?$")


def valid_ssh_key(key: str) -> bool:
    return bool(SSH_KEY_RE.match(key.strip()))


def add_ssh_key(name: str, key: str) -> str:
    key = key.strip()
    if not valid_ssh_key(key):
        raise AdminError("Clave pública SSH no válida (debe empezar por ssh-ed25519, ssh-rsa, ecdsa-...).")
    u = get_user(name)
    if not u and not State.dry_run:
        raise AdminError(f"El usuario '{name}' no existe.")
    if State.dry_run:
        core.log_action(f"[SIMULADO] añadir clave SSH a {name}")
        return "Simulado"
    sshdir = os.path.join(u.home, ".ssh")
    ak = os.path.join(sshdir, "authorized_keys")
    script = (f"set -e; install -d -m 700 -o {u.uid} -g {u.gid} {sshdir!r}; touch {ak!r}; "
              f"grep -qxF -- \"$KEY\" {ak!r} || printf '%s\\n' \"$KEY\" >> {ak!r}; "
              f"chmod 600 {ak!r}; chown {u.uid}:{u.gid} {ak!r}")
    _fail(run(["sh", "-c", script], mutating=True, env={"KEY": key}), "No se pudo instalar la clave SSH")
    core.log_action(f"clave SSH añadida a {name}")
    return f"Clave SSH instalada en {ak}"


def list_ssh_keys(name: str) -> list[str]:
    u = get_user(name)
    if not u:
        return []
    r = run(["cat", os.path.join(u.home, ".ssh", "authorized_keys")], root=True)
    return [l for l in r.out.splitlines() if l.strip() and not l.startswith("#")]


def generate_ssh_key(name: str, comment: str = "") -> tuple[str, str]:
    """Genera un par ed25519 sin passphrase para el usuario; instala la pública. Devuelve (privada, pública)."""
    u = require_user(name)
    if not have("ssh-keygen"):
        raise AdminError("ssh-keygen no está instalado.")
    sshdir = os.path.join(u.home, ".ssh")
    priv = os.path.join(sshdir, "id_ed25519")
    if os.path.exists(priv):
        raise AdminError(f"Ya existe {priv}; no se sobrescribe.")
    run(["install", "-d", "-m", "700", "-o", str(u.uid), "-g", str(u.gid), sshdir], mutating=True)
    _fail(run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", comment or f"{name}@{os.uname().nodename}", "-f", priv],
              mutating=True), "ssh-keygen falló")
    run(["chown", f"{u.uid}:{u.gid}", priv, priv + ".pub"], mutating=True)
    pub = run(["cat", priv + ".pub"], root=True).out.strip()
    if pub:
        add_ssh_key(name, pub)
    return priv, pub


# ---------------------------------------------------------------- grupos
@dataclass
class GroupInfo:
    name: str
    gid: int
    members: list[str]
    primary_of: list[str]

    @property
    def is_system(self) -> bool:
        return self.gid < _uid_min() or self.gid == 65534


def list_groups(include_system: bool = True) -> list[GroupInfo]:
    primary: dict[int, list[str]] = {}
    for p in pwd.getpwall():
        primary.setdefault(p.pw_gid, []).append(p.pw_name)
    out = [GroupInfo(g.gr_name, g.gr_gid, list(g.gr_mem), primary.get(g.gr_gid, [])) for g in grp.getgrall()]
    out.sort(key=lambda g: g.gid)
    return [g for g in out if include_system or not g.is_system]


def create_group(name: str, gid: int | None = None, system: bool = False, snapshot: bool = True) -> str:
    e = validate_username(name)
    if e:
        raise AdminError(e.replace("nombre", "nombre de grupo"))
    if group_exists(name):
        raise AdminError(f"El grupo '{name}' ya existe.")
    if snapshot:
        backup.snapshot(f"crear-grupo-{name}")
    cmd = ["groupadd"] + (["-r"] if system else []) + (["-g", str(gid)] if gid is not None else []) + [name]
    if not have("groupadd"):
        cmd = ["addgroup"] + (["-g", str(gid)] if gid is not None else []) + [name]
    _fail(run(cmd, mutating=True), f"No se pudo crear el grupo '{name}'")
    core.log_action(f"grupo creado: {name}")
    return f"Grupo '{name}' creado"


def delete_group(name: str) -> str:
    if not group_exists(name) and not State.dry_run:
        raise AdminError(f"El grupo '{name}' no existe.")
    for g in list_groups():
        if g.name == name and g.primary_of:
            raise AdminError(f"'{name}' es el grupo principal de: {', '.join(g.primary_of)}. Cambia eso primero.")
    if name in ("root", distro.current().admin_group):
        raise AdminError(f"El grupo '{name}' es crítico y no se elimina desde aquí.")
    backup.snapshot(f"eliminar-grupo-{name}")
    _fail(run(["groupdel", name], mutating=True), f"No se pudo eliminar '{name}'")
    core.log_action(f"grupo eliminado: {name}")
    return f"Grupo '{name}' eliminado"


def rename_group(old: str, new: str) -> str:
    e = validate_username(new)
    if e:
        raise AdminError(e)
    if group_exists(new):
        raise AdminError(f"Ya existe el grupo '{new}'.")
    backup.snapshot(f"renombrar-grupo-{old}")
    _fail(run(["groupmod", "-n", new, old], mutating=True), "No se pudo renombrar el grupo")
    return f"Grupo '{old}' renombrado a '{new}'"


def set_group_gid(name: str, gid: int) -> str:
    backup.snapshot(f"gid-grupo-{name}")
    _fail(run(["groupmod", "-g", str(gid), name], mutating=True), "No se pudo cambiar el GID")
    return f"GID de '{name}' ahora es {gid}"


# ------------------------------------------------------------ consultas
def user_summary_lines(u: UserInfo) -> list[str]:
    return [f"UID/GID: {u.uid}/{u.gid} ({u.primary_group})", f"Nombre: {u.comment or '-'}",
            f"Home: {u.home}", f"Shell: {u.shell}", f"Estado: {u.status}",
            f"Grupos: {', '.join(u.groups)}"]


def search_users(text: str, include_system: bool = True) -> list[UserInfo]:
    t = text.lower()
    return [u for u in list_users(include_system)
            if t in u.name.lower() or t in u.comment.lower() or t in u.home.lower() or t in u.shell.lower()]
