"""Detección de distribución y abstracción de diferencias entre familias de Linux."""
from __future__ import annotations

import os
from dataclasses import dataclass

from .core import have, read_file

# Distribuciones soportadas (mostradas al usuario con --distros o en el menú Ayuda)
SUPPORTED = [
    # (familia, nombre, ids, gestor de paquetes, grupo admin, estado)
    ("debian", "Debian / Ubuntu / Mint / Kali / Pop!_OS / Raspberry Pi OS",
     "debian ubuntu linuxmint kali pop raspbian zorin elementary neon", "apt", "sudo", "Completo · PROBADO a fondo en Ubuntu 24.04"),
    ("rhel", "RHEL / Rocky / AlmaLinux / CentOS / Fedora / Oracle Linux / Amazon Linux",
     "rhel rocky almalinux centos fedora ol amzn", "dnf / yum", "wheel", "Soportado (comandos estándar; sin probar en vivo)"),
    ("arch", "Arch / Manjaro / EndeavourOS / Garuda / Artix",
     "arch manjaro endeavouros garuda artix", "pacman", "wheel", "Soportado (comandos estándar; sin probar en vivo)"),
    ("suse", "openSUSE (Leap/Tumbleweed) / SUSE Linux Enterprise",
     "opensuse-leap opensuse-tumbleweed opensuse sles sled suse", "zypper", "wheel", "Soportado (comandos estándar; sin probar en vivo)"),
    ("alpine", "Alpine Linux (BusyBox)", "alpine", "apk", "wheel", "Básico (usa adduser/addgroup de BusyBox)"),
    ("gentoo", "Gentoo / Funtoo", "gentoo funtoo", "emerge", "wheel", "Soportado (comandos estándar; sin probar en vivo)"),
    ("void", "Void Linux", "void", "xbps", "wheel", "Soportado (comandos estándar; sin probar en vivo)"),
    ("nix", "NixOS", "nixos", "nix", "wheel", "Parcial (los usuarios se declaran en configuration.nix)"),
]

PM = {
    "debian": {"update": ["apt-get", "update"], "list_upgradable": ["apt", "list", "--upgradable"],
               "upgrade": ["apt-get", "-y", "upgrade"], "install": ["apt-get", "-y", "install"],
               "remove": ["apt-get", "-y", "remove"], "search": ["apt-cache", "search"],
               "clean": ["apt-get", "clean"]},
    "rhel": {"update": ["dnf", "check-update"], "list_upgradable": ["dnf", "check-update"],
             "upgrade": ["dnf", "-y", "upgrade"], "install": ["dnf", "-y", "install"],
             "remove": ["dnf", "-y", "remove"], "search": ["dnf", "search"], "clean": ["dnf", "clean", "all"]},
    "arch": {"update": ["pacman", "-Sy"], "list_upgradable": ["pacman", "-Qu"],
             "upgrade": ["pacman", "-Syu", "--noconfirm"], "install": ["pacman", "-S", "--noconfirm"],
             "remove": ["pacman", "-R", "--noconfirm"], "search": ["pacman", "-Ss"],
             "clean": ["pacman", "-Sc", "--noconfirm"]},
    "suse": {"update": ["zypper", "refresh"], "list_upgradable": ["zypper", "list-updates"],
             "upgrade": ["zypper", "-n", "update"], "install": ["zypper", "-n", "install"],
             "remove": ["zypper", "-n", "remove"], "search": ["zypper", "search"], "clean": ["zypper", "clean"]},
    "alpine": {"update": ["apk", "update"], "list_upgradable": ["apk", "version", "-l", "<"],
               "upgrade": ["apk", "upgrade"], "install": ["apk", "add"], "remove": ["apk", "del"],
               "search": ["apk", "search"], "clean": ["apk", "cache", "clean"]},
    "gentoo": {"update": ["emerge", "--sync"], "list_upgradable": ["emerge", "-puDN", "@world"],
               "upgrade": ["emerge", "-uDN", "@world"], "install": ["emerge"], "remove": ["emerge", "-C"],
               "search": ["emerge", "-s"], "clean": ["eclean", "distfiles"]},
    "void": {"update": ["xbps-install", "-S"], "list_upgradable": ["xbps-install", "-un"],
             "upgrade": ["xbps-install", "-Su"], "install": ["xbps-install", "-y"],
             "remove": ["xbps-remove", "-y"], "search": ["xbps-query", "-Rs"], "clean": ["xbps-remove", "-O"]},
}


@dataclass
class Distro:
    id: str = "linux"
    id_like: str = ""
    name: str = "Linux"
    version: str = ""
    pretty: str = "Linux"
    family: str = "other"
    admin_group: str = "sudo"
    nologin: str = "/usr/sbin/nologin"
    has_systemd: bool = False
    has_useradd: bool = True
    pkg_manager: str = ""
    known: bool = False

    def pm_cmd(self, action: str) -> list[str] | None:
        return PM.get(self.family, {}).get(action)


def parse_os_release(text: str) -> dict:
    data = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k] = v.strip().strip('"').strip("'")
    return data


def classify(os_id: str, id_like: str = "") -> str:
    tokens = [os_id.lower()] + id_like.lower().split()
    for tok in tokens:
        for fam, _n, ids, *_ in SUPPORTED:
            if tok in ids.split():
                return fam
    for tok in tokens:  # familias por ID_LIKE genérico
        if tok in ("debian", "ubuntu"):
            return "debian"
        if tok in ("rhel", "fedora", "centos"):
            return "rhel"
        if tok in ("arch",):
            return "arch"
        if tok in ("suse", "opensuse"):
            return "suse"
    return "other"


def group_exists(name: str) -> bool:
    for line in read_file("/etc/group").splitlines():
        if line.split(":", 1)[0] == name:
            return True
    return False


def detect(os_release_text: str | None = None) -> Distro:
    text = os_release_text if os_release_text is not None else (
        read_file("/etc/os-release") or read_file("/usr/lib/os-release"))
    d = parse_os_release(text)
    dist = Distro(id=d.get("ID", "linux"), id_like=d.get("ID_LIKE", ""), name=d.get("NAME", "Linux"),
                  version=d.get("VERSION_ID", ""), pretty=d.get("PRETTY_NAME", d.get("NAME", "Linux")))
    dist.family = classify(dist.id, dist.id_like)
    dist.known = dist.family != "other"
    # grupo de administradores: se comprueba en el sistema real, no solo por la familia
    if group_exists("sudo"):
        dist.admin_group = "sudo"
    elif group_exists("wheel"):
        dist.admin_group = "wheel"
    else:
        dist.admin_group = "sudo" if dist.family == "debian" else "wheel"
    for cand in ("/usr/sbin/nologin", "/sbin/nologin", "/usr/bin/nologin", "/bin/false"):
        if os.path.exists(cand):
            dist.nologin = cand
            break
    dist.has_systemd = os.path.isdir("/run/systemd/system")
    dist.has_useradd = have("useradd")
    for pm in ("apt-get", "dnf", "yum", "pacman", "zypper", "apk", "emerge", "xbps-install", "nix-env"):
        if have(pm):
            dist.pkg_manager = pm
            break
    return dist


_CACHE: Distro | None = None


def current() -> Distro:
    global _CACHE
    if _CACHE is None:
        _CACHE = detect()
    return _CACHE


def default_shell() -> str:
    shells = [l.strip() for l in read_file("/etc/shells").splitlines() if l.startswith("/")]
    for s in ("/bin/bash", "/usr/bin/bash", "/bin/sh"):
        if s in shells or os.path.exists(s):
            return s
    return "/bin/sh"


def valid_shells() -> list[str]:
    shells = [l.strip() for l in read_file("/etc/shells").splitlines() if l.strip().startswith("/")]
    return sorted(set(s for s in shells if os.path.exists(s))) or ["/bin/sh"]
