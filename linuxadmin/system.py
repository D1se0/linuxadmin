"""Información del sistema, procesos, servicios, red, accesos, cron, paquetes y logs."""
from __future__ import annotations

import os
import platform
import re
import time
from collections import Counter

from . import core, distro
from .core import AdminError, have, human_size, read_file, run


def system_info() -> dict:
    d = distro.current()
    mem = {}
    for line in read_file("/proc/meminfo").splitlines():
        k, _, v = line.partition(":")
        try:
            mem[k] = int(v.split()[0]) * 1024
        except (ValueError, IndexError):
            pass
    cpu_model, cores = "", 0
    for line in read_file("/proc/cpuinfo").splitlines():
        if line.startswith("model name") and not cpu_model:
            cpu_model = line.split(":", 1)[1].strip()
        if line.startswith("processor"):
            cores += 1
    up = 0.0
    try:
        up = float(read_file("/proc/uptime").split()[0])
    except (ValueError, IndexError):
        pass
    load = os.getloadavg() if hasattr(os, "getloadavg") else (0, 0, 0)
    virt = ""
    if have("systemd-detect-virt"):
        r = run(["systemd-detect-virt"])
        virt = r.out.strip() if r.out.strip() != "none" else "físico"
    total, avail = mem.get("MemTotal", 0), mem.get("MemAvailable", mem.get("MemFree", 0))
    return {"hostname": platform.node(), "distro": d.pretty, "family": d.family, "kernel": platform.release(),
            "arch": platform.machine(), "cpu": cpu_model or platform.processor(), "cores": cores,
            "mem_total": total, "mem_used": total - avail, "swap_total": mem.get("SwapTotal", 0),
            "swap_used": mem.get("SwapTotal", 0) - mem.get("SwapFree", 0), "uptime": up, "load": load,
            "virt": virt or "desconocido", "init": "systemd" if d.has_systemd else "otro",
            "python": platform.python_version(), "pkg_manager": d.pkg_manager,
            "users_logged": len(run(["who"]).lines())}


def fmt_uptime(sec: float) -> str:
    d, rem = divmod(int(sec), 86400)
    h, rem = divmod(rem, 3600)
    m = rem // 60
    return (f"{d} d " if d else "") + f"{h} h {m} min"


def security_modules() -> dict:
    out = {"selinux": "no instalado", "apparmor": "no instalado", "firewall": "ninguno detectado"}
    if have("getenforce"):
        out["selinux"] = run(["getenforce"]).out.strip().lower() or "desconocido"
    elif os.path.exists("/sys/fs/selinux"):
        out["selinux"] = "presente"
    if os.path.exists("/sys/module/apparmor"):
        enabled = read_file("/sys/module/apparmor/parameters/enabled").strip()
        out["apparmor"] = "activo" if enabled == "Y" else "inactivo"
    fw = []
    if have("ufw"):
        r = run(["ufw", "status"], root=True)
        fw.append("ufw: " + ("activo" if "active" in r.out.lower() and "inactive" not in r.out.lower() else "inactivo"))
    if have("firewall-cmd"):
        r = run(["firewall-cmd", "--state"], root=True)
        fw.append("firewalld: " + ("activo" if r.out.strip() == "running" else "inactivo"))
    if not fw and have("nft"):
        r = run(["nft", "list", "ruleset"], root=True)
        fw.append("nftables: " + ("con reglas" if r.out.strip() else "sin reglas"))
    if not fw and have("iptables"):
        r = run(["iptables", "-S"], root=True)
        n = len([l for l in r.lines() if l.startswith("-A")])
        fw.append(f"iptables: {n} reglas")
    if fw:
        out["firewall"] = ", ".join(fw)
    return out


# ---------------------------------------------------------------- procesos
def top_processes(n: int = 15, sort: str = "cpu") -> list[dict]:
    key = {"cpu": "-%cpu", "mem": "-%mem"}.get(sort, "-%cpu")
    r = run(["ps", "-eo", "pid,user:20,%cpu,%mem,rss,etime,comm", f"--sort={key}"])
    rows = []
    for line in r.lines()[1:n + 1]:
        p = line.split(None, 6)
        if len(p) == 7:
            rows.append({"pid": int(p[0]), "user": p[1], "cpu": float(p[2]), "mem": float(p[3]),
                         "rss": int(p[4]) * 1024, "time": p[5], "cmd": p[6]})
    return rows


def kill_process(pid: int, sig: str = "TERM") -> str:
    if pid <= 1:
        raise AdminError("No se puede terminar el proceso 1 (init).")
    if pid == os.getpid():
        raise AdminError("Ese es el propio proceso de la herramienta.")
    if sig not in ("TERM", "KILL", "HUP", "STOP", "CONT", "INT"):
        raise AdminError("Señal no admitida.")
    r = run(["kill", f"-{sig}", str(pid)], mutating=True)
    if not r.ok:
        raise AdminError(f"No se pudo enviar la señal: {r.text}")
    core.log_action(f"kill -{sig} {pid}")
    return f"Señal {sig} enviada al proceso {pid}"


def process_count_by_user() -> list[tuple[str, int]]:
    r = run(["ps", "-eo", "user:20="])
    return Counter(l.strip() for l in r.lines()).most_common()


# --------------------------------------------------------------- servicios
def list_services(state: str | None = None) -> list[dict]:
    if not distro.current().has_systemd or not have("systemctl"):
        return []
    r = run(["systemctl", "list-units", "--type=service", "--all", "--no-legend", "--plain", "--no-pager"])
    rows = []
    for line in r.lines():
        p = line.split(None, 4)
        if len(p) >= 4 and p[0].endswith(".service"):
            rows.append({"name": p[0][:-8], "load": p[1], "active": p[2], "sub": p[3], "desc": p[4] if len(p) > 4 else ""})
    if state:
        rows = [x for x in rows if x["active"] == state or x["sub"] == state]
    return rows


def enabled_services() -> dict[str, str]:
    r = run(["systemctl", "list-unit-files", "--type=service", "--no-legend", "--no-pager"])
    out = {}
    for line in r.lines():
        p = line.split()
        if len(p) >= 2:
            out[p[0][:-8]] = p[1]
    return out


CRITICAL_SERVICES = {"systemd-journald", "dbus", "systemd-logind", "ssh", "sshd", "networking", "NetworkManager",
                     "systemd-networkd", "systemd-udevd"}


def service_action(name: str, action: str) -> str:
    if action not in ("start", "stop", "restart", "enable", "disable", "reload", "status"):
        raise AdminError("Acción no válida.")
    if not re.fullmatch(r"[A-Za-z0-9@_.:\-]+", name):
        raise AdminError("Nombre de servicio no válido.")
    if action in ("stop", "disable") and name in CRITICAL_SERVICES:
        raise AdminError(f"'{name}' es un servicio crítico (podrías perder el acceso); no se detiene desde aquí.")
    r = run(["systemctl", action, name, "--no-pager"], mutating=action != "status", root=True)
    if not r.ok and action != "status":
        raise AdminError(f"systemctl {action} {name} falló: {r.text}")
    core.log_action(f"systemctl {action} {name}")
    return r.out.strip() if action == "status" else f"Servicio {name}: {action} correcto"


def failed_services() -> list[str]:
    if not have("systemctl"):
        return []
    r = run(["systemctl", "--failed", "--no-legend", "--plain", "--no-pager"])
    return [l.split()[0] for l in r.lines()]


# --------------------------------------------------------------------- red
def listening_ports() -> list[dict]:
    if not have("ss"):
        return []
    r = run(["ss", "-H", "-tulpn"], root=True)
    rows = []
    for line in r.lines():
        p = line.split()
        if len(p) >= 5:
            proc = ""
            m = re.search(r'users:\(\("([^"]+)",pid=(\d+)', line)
            if m:
                proc = f"{m.group(1)} ({m.group(2)})"
            addr = p[4]
            host, _, port = addr.rpartition(":")
            rows.append({"proto": p[0], "addr": host or "*", "port": port, "proc": proc,
                         "public": host in ("0.0.0.0", "*", "[::]", "::")})
    return rows


def interfaces() -> list[str]:
    r = run(["ip", "-br", "addr"]) if have("ip") else run(["ifconfig", "-a"])
    return r.lines()


def network_summary() -> dict:
    out = {"interfaces": interfaces(), "gateway": "", "dns": []}
    if have("ip"):
        r = run(["ip", "route", "show", "default"])
        out["gateway"] = r.out.strip().splitlines()[0] if r.out.strip() else ""
    for line in read_file("/etc/resolv.conf").splitlines():
        if line.startswith("nameserver"):
            out["dns"].append(line.split()[1])
    return out


# ------------------------------------------------------------------ accesos
def current_sessions() -> list[str]:
    return run(["who", "-u"]).lines()


def last_logins_list(n: int = 15) -> list[str]:
    if not have("last"):
        return []
    r = run(["last", "-n", str(n), "-w"], root=True)
    return [l for l in r.lines() if not l.startswith(("wtmp", "btmp"))]


def failed_logins_summary(top: int = 10) -> dict:
    """Intentos fallidos agrupados por IP y por usuario (journal / auth.log / btmp)."""
    text = ""
    if have("journalctl"):
        r = run(["journalctl", "--no-pager", "-q", "--since", "-7 days", "-t", "sshd", "-t", "sudo", "-t", "login"], root=True, timeout=60)
        text = r.out
    for f in ("/var/log/auth.log", "/var/log/secure"):
        if os.path.exists(f) and (not text or len(text) < 10):
            text += run(["cat", f], root=True).out
    ips, usrs, total = Counter(), Counter(), 0
    for line in text.splitlines():
        m = re.search(r"Failed password for (?:invalid user )?(\S+) from (\S+)", line) or \
            re.search(r"Invalid user (\S+) from (\S+)", line)
        if m:
            total += 1
            usrs[m.group(1)] += 1
            ips[m.group(2)] += 1
    return {"total": total, "ips": ips.most_common(top), "users": usrs.most_common(top)}


def recent_log_errors(n: int = 30) -> list[str]:
    if have("journalctl"):
        r = run(["journalctl", "-p", "err", "-n", str(n), "--no-pager", "-q"], root=True, timeout=60)
        return r.lines()
    r = run(["tail", "-n", str(n), "/var/log/messages"], root=True)
    return r.lines()


# --------------------------------------------------------------------- cron
def cron_entries() -> list[tuple[str, str]]:
    rows = []
    r = run(["ls", "/var/spool/cron/crontabs"], root=True)
    users = r.out.split() if r.ok else []
    if not users:
        r = run(["ls", "/var/spool/cron"], root=True)
        users = r.out.split() if r.ok else []
    for u in users:
        t = run(["crontab", "-l", "-u", u], root=True)
        for line in t.lines():
            if not line.startswith("#"):
                rows.append((u, line))
    for f in ["/etc/crontab"]:
        for line in read_file(f).splitlines():
            if line.strip() and not line.startswith("#") and not re.match(r"^[A-Z]+=", line):
                rows.append(("(sistema)", line))
    return rows


def timers() -> list[str]:
    if not have("systemctl"):
        return []
    return run(["systemctl", "list-timers", "--no-pager", "--no-legend"]).lines()[:15]


# ----------------------------------------------------------------- paquetes
def pending_updates() -> list[str]:
    cmd = distro.current().pm_cmd("list_upgradable")
    if not cmd:
        return []
    r = run(cmd, root=True, timeout=180)
    lines = [l for l in r.lines() if not l.startswith(("Listing", "WARNING", "Last metadata", "Obsoleting", "Security:"))]
    return lines


def package_action(action: str, pkgs: list[str]) -> str:
    cmd = distro.current().pm_cmd(action)
    if not cmd:
        raise AdminError("Distribución no reconocida: no sé qué gestor de paquetes usar.")
    for p in pkgs:
        if not re.fullmatch(r"[A-Za-z0-9+._:\-@]+", p):
            raise AdminError(f"Nombre de paquete no válido: {p}")
    r = run(cmd + pkgs, mutating=True, timeout=1800, env={"DEBIAN_FRONTEND": "noninteractive"})
    if not r.ok and action != "search":
        raise AdminError(f"El gestor de paquetes falló: {(r.err or r.out)[-400:]}")
    return r.out if action == "search" else f"Operación '{action}' completada"


def search_package(term: str) -> list[str]:
    cmd = distro.current().pm_cmd("search")
    if not cmd:
        return []
    r = run(cmd + [term], timeout=60)
    return r.lines()[:40]


# -------------------------------------------------------------- hostname/hora
def set_hostname(name: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?", name):
        raise AdminError("Nombre de equipo no válido (letras, números y guiones).")
    cmd = ["hostnamectl", "set-hostname", name] if have("hostnamectl") else ["hostname", name]
    r = run(cmd, mutating=True)
    if not r.ok:
        raise AdminError(r.text)
    core.log_action(f"hostname -> {name}")
    return f"Nombre del equipo: {name}"


def time_info() -> list[str]:
    if have("timedatectl"):
        return run(["timedatectl"]).lines()
    return [time.strftime("%Y-%m-%d %H:%M:%S %Z")]
