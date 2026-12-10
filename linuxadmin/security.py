"""Auditoría de seguridad con puntuación, hallazgos explicados y correcciones guiadas."""
from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass, field

from . import core, disk, system, users
from .core import have, read_file, run

SEV_WEIGHT = {"critico": 20, "alto": 10, "medio": 5, "bajo": 2, "info": 0}
SEV_ORDER = ["critico", "alto", "medio", "bajo", "info"]


@dataclass
class Finding:
    sev: str
    title: str
    detail: str
    advice: str = ""
    fix_key: str = ""           # clave de corrección automática (si existe)
    items: list[str] = field(default_factory=list)


def _sshd_config() -> dict[str, str]:
    cfg: dict[str, str] = {}
    texts = [run(["cat", "/etc/ssh/sshd_config"], root=True).out]
    r = run(["sh", "-c", "cat /etc/ssh/sshd_config.d/*.conf 2>/dev/null"], root=True)
    texts.append(r.out)
    for t in texts:
        for line in t.splitlines():
            m = re.match(r"\s*([A-Za-z]+)\s+(.+?)\s*$", line)
            if m and not line.strip().startswith("#"):
                cfg.setdefault(m.group(1).lower(), m.group(2).lower())
    return cfg


def audit(quick: bool = False) -> list[Finding]:
    f: list[Finding] = []
    ulist = users.list_users()
    # 1. UID 0 duplicado
    uid0 = [u.name for u in ulist if u.uid == 0 and u.name != "root"]
    if uid0:
        f.append(Finding("critico", "Cuentas con privilegios de root (UID 0)", "Además de root, estas cuentas tienen control total.",
                         "Elimínalas o cambia su UID salvo que sepas por qué existen.", items=uid0))
    # 2. Sin contraseña
    nopw = [u.name for u in ulist if u.no_password and u.has_login_shell]
    if nopw:
        f.append(Finding("critico", "Cuentas SIN contraseña", "Cualquiera podría entrar con estas cuentas.",
                         "Asígnales contraseña o bloquéalas.", fix_key="lock_nopw", items=nopw))
    if not any(u.shadow_known for u in ulist):
        f.append(Finding("info", "No se pudo leer /etc/shadow", "Ejecuta como root para auditar contraseñas.", ""))
    # 3. Contraseñas que nunca caducan en cuentas humanas con login
    humans = [u for u in ulist if not u.is_system and u.has_login_shell and u.has_password]
    never = [u.name for u in humans if (u.max_days is None or u.max_days >= 99999)]
    if never:
        f.append(Finding("bajo", "Contraseñas que nunca caducan", f"{len(never)} usuarios no tienen caducidad de contraseña.",
                         "Considera 'chage -M 90 usuario' para cuentas sensibles.", items=never))
    # 4. Cuentas con expiración vencida pero no bloqueadas
    expired = [u.name for u in ulist if u.expired and u.has_login_shell]
    if expired:
        f.append(Finding("info", "Cuentas caducadas", "Ya no pueden entrar (expiración vencida).", "Revísalas y elimínalas si no hacen falta.", items=expired))
    # 5. Usuarios humanos con sudo
    admin_group = users.distro.current().admin_group
    admins = [u.name for u in ulist if admin_group in u.groups and u.name != "root"]
    if admins:
        f.append(Finding("info", f"Administradores (grupo {admin_group})", f"{len(admins)} cuentas pueden usar sudo.",
                         "Mantén esta lista lo más corta posible.", items=admins))
    # 6. sudoers NOPASSWD
    rules = users.list_sudo_rules()
    nop = [f"{os.path.basename(p)}: {r}" for p, r in rules if "NOPASSWD" in r]
    if nop:
        f.append(Finding("alto", "Reglas sudo SIN contraseña (NOPASSWD)", "Quien controle estas cuentas obtiene root sin contraseña.",
                         "Elimina NOPASSWD salvo para automatización imprescindible.", items=nop))
    # 7. Permisos de ficheros críticos
    expect = {"/etc/passwd": 0o644, "/etc/group": 0o644, "/etc/shadow": 0o640, "/etc/gshadow": 0o640, "/etc/sudoers": 0o440}
    bad = []
    for p, mx in expect.items():
        if os.path.exists(p):
            m = stat.S_IMODE(os.stat(p).st_mode)
            if m & ~mx & 0o777:
                bad.append(f"{p}: {m:04o} (máximo recomendado {mx:04o})")
    if bad:
        f.append(Finding("critico", "Permisos demasiado abiertos en ficheros de cuentas", "Pueden exponer hashes de contraseñas o permitir modificaciones.",
                         "Aplica chmod con el valor recomendado.", fix_key="fix_critical_perms", items=bad))
    # 8. SSH
    if os.path.exists("/etc/ssh/sshd_config"):
        cfg = _sshd_config()
        if cfg.get("permitrootlogin") in ("yes", None) and cfg.get("permitrootlogin") == "yes":
            f.append(Finding("alto", "SSH permite entrar como root", "PermitRootLogin yes.", "Usa 'prohibit-password' o 'no' en /etc/ssh/sshd_config."))
        if cfg.get("permitemptypasswords") == "yes":
            f.append(Finding("critico", "SSH permite contraseñas vacías", "PermitEmptyPasswords yes.", "Ponlo en 'no'."))
        if cfg.get("passwordauthentication", "yes") == "yes" and system.listening_ports() and any(
                p["port"] == "22" and p["public"] for p in system.listening_ports()):
            f.append(Finding("medio", "SSH accesible con contraseña desde cualquier red", "PasswordAuthentication está activo y el puerto 22 es público.",
                             "Usa claves SSH y desactiva la contraseña, o limita con firewall/fail2ban."))
    # 9. Puertos públicos
    ports = system.listening_ports()
    public = sorted({f"{p['proto']}/{p['port']} {p['proc']}".strip() for p in ports if p["public"]})
    if public:
        f.append(Finding("info" if len(public) < 6 else "medio", "Servicios escuchando en todas las interfaces",
                         f"{len(public)} puertos accesibles desde la red.", "Cierra o restringe los que no uses.", items=public[:25]))
    # 10. Firewall
    fw = system.security_modules()["firewall"]
    if "activo" not in fw and "con reglas" not in fw and not re.search(r"iptables: [1-9]", fw):
        f.append(Finding("medio", "No se detecta un firewall activo", fw, "Activa ufw/firewalld/nftables."))
    # 11. Disco lleno
    for fs in disk.filesystems():
        if fs.pct >= 90:
            f.append(Finding("alto" if fs.pct >= 95 else "medio", f"Disco casi lleno: {fs.mount}", f"{fs.pct:.0f}% usado.",
                             "Libera espacio (menú Discos > Limpieza)."))
        if fs.inode_pct is not None and fs.inode_pct >= 90:
            f.append(Finding("medio", f"Inodos casi agotados en {fs.mount}", f"{fs.inode_pct:.0f}% de inodos usados.", "Hay demasiados ficheros pequeños."))
    # 12. Grupos/UID duplicados
    seen, dup = {}, []
    for u in ulist:
        seen.setdefault(u.uid, []).append(u.name)
    dup = [f"UID {k}: {', '.join(v)}" for k, v in seen.items() if len(v) > 1 and k != 0]
    if dup:
        f.append(Finding("alto", "UID duplicados", "Dos cuentas con el mismo UID comparten permisos.", "Asigna UID únicos.", items=dup))
    # 13. Homes inexistentes / world-writable
    badhome, wwhome = [], []
    for u in ulist:
        if u.is_system or not u.has_login_shell:
            continue
        if not os.path.isdir(u.home):
            badhome.append(f"{u.name} → {u.home}")
        else:
            m = stat.S_IMODE(os.stat(u.home).st_mode)
            if m & 0o002:
                wwhome.append(f"{u.name}: {u.home} ({m:04o})")
    if badhome:
        f.append(Finding("bajo", "Usuarios sin carpeta personal", "El home configurado no existe.", "Créala o corrige la ruta.", items=badhome))
    if wwhome:
        f.append(Finding("alto", "Carpetas personales escribibles por todos", "Otros usuarios pueden alterar sus archivos.", "chmod 750 en esas carpetas.", fix_key="fix_homes", items=wwhome))
    # 14. Cuentas inactivas
    ll = users.last_logins()
    stale = [u.name for u in ulist if not u.is_system and u.has_login_shell and not u.locked and u.name not in ll and u.has_password]
    if stale:
        f.append(Finding("bajo", "Cuentas activas que nunca han iniciado sesión", f"{len(stale)} cuentas con contraseña sin uso registrado.",
                         "Elimina las que no se necesiten.", items=stale[:30]))
    # 15. Intentos fallidos
    if not quick:
        fl = system.failed_logins_summary(5)
        if fl["total"] >= 50:
            f.append(Finding("medio", "Muchos intentos de acceso fallidos (7 días)", f"{fl['total']} intentos.",
                             "Posible ataque de fuerza bruta: usa claves SSH, fail2ban o limita el acceso.",
                             items=[f"{ip}: {n}" for ip, n in fl["ips"]]))
        # 16. SUID inusuales
        known = ("/usr/bin/", "/bin/", "/usr/sbin/", "/sbin/", "/usr/lib/", "/usr/libexec/", "/snap/")
        r = run(["find", "/usr", "/bin", "/sbin", "/opt", "/home", "/tmp", "/var", "-xdev", "-type", "f", "-perm", "-4000"], root=True, timeout=180)
        odd = [l for l in r.lines() if l.startswith(("/home", "/tmp", "/var/tmp", "/opt"))]
        if odd:
            f.append(Finding("critico", "Binarios SETUID en rutas inusuales", "Un SETUID en /home, /tmp u /opt es muy sospechoso.",
                             "Revísalos y quita el bit con chmod u-s.", items=odd[:20]))
        # 17. Archivos escribibles por todos en /etc
        r = run(["find", "/etc", "-xdev", "-type", "f", "-perm", "-0002"], root=True, timeout=60)
        if r.lines():
            f.append(Finding("alto", "Ficheros de /etc escribibles por cualquiera", "Cualquier usuario podría cambiar la configuración.",
                             "chmod o-w sobre ellos.", fix_key="fix_etc_ww", items=r.lines()[:20]))
    f.sort(key=lambda x: SEV_ORDER.index(x.sev))
    return f


def score(findings: list[Finding]) -> tuple[int, str]:
    pts = 100
    for x in findings:
        pts -= SEV_WEIGHT.get(x.sev, 0)
    pts = max(0, pts)
    grade = "A" if pts >= 90 else "B" if pts >= 75 else "C" if pts >= 60 else "D" if pts >= 40 else "E"
    return pts, grade


def apply_fix(key: str, findings: list[Finding]) -> list[str]:
    done = []
    fnd = next((x for x in findings if x.fix_key == key), None)
    if not fnd:
        return done
    if key == "lock_nopw":
        for name in fnd.items:
            if name == "root" or users.get_user(name) and users.get_user(name).uid == os.getuid():
                continue
            done.append(users.lock_user(name, snapshot=False))
    elif key == "fix_critical_perms":
        for item in fnd.items:
            path = item.split(":")[0]
            mode = {"/etc/passwd": "644", "/etc/group": "644", "/etc/shadow": "640", "/etc/gshadow": "640", "/etc/sudoers": "440"}[path]
            run(["chmod", mode, path], mutating=True)
            done.append(f"{path} -> {mode}")
    elif key == "fix_homes":
        for item in fnd.items:
            path = item.split(": ")[1].split(" ")[0]
            run(["chmod", "o-w", path], mutating=True)
            done.append(f"{path} sin escritura para otros")
    elif key == "fix_etc_ww":
        for path in fnd.items:
            run(["chmod", "o-w", path], mutating=True)
            done.append(f"{path} -> o-w")
    return done
