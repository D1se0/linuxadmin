"""Núcleo: ejecución de comandos, privilegios, modo simulación, registro de acciones."""
from __future__ import annotations

import datetime
import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass, field

# En algunas distros (Debian, Fedora...) /usr/sbin no está en el PATH de un usuario normal.
for _p in ("/usr/local/sbin", "/usr/sbin", "/sbin", "/usr/local/bin", "/usr/bin", "/bin"):
    if _p not in os.environ.get("PATH", "").split(":"):
        os.environ["PATH"] = os.environ.get("PATH", "") + ":" + _p


class State:
    """Estado global configurable por la CLI."""
    dry_run: bool = False          # Simula: no ejecuta comandos que modifiquen el sistema
    assume_yes: bool = False       # Responde "sí" a las confirmaciones (no a las críticas)
    verbose: bool = False          # Muestra los comandos ejecutados
    log_file: str | None = None
    backup_dir: str | None = None


@dataclass
class Result:
    rc: int
    out: str = ""
    err: str = ""
    cmd: list = field(default_factory=list)
    simulated: bool = False

    @property
    def ok(self) -> bool:
        return self.rc == 0

    @property
    def text(self) -> str:
        return (self.err or self.out).strip()

    def lines(self) -> list[str]:
        return [l for l in self.out.splitlines() if l.strip()]


class AdminError(Exception):
    """Error de administración con mensaje legible para el usuario."""


def is_root() -> bool:
    return os.geteuid() == 0


def have(cmd: str) -> bool:
    return shutil.which(cmd) is not None


def quote(cmd) -> str:
    return " ".join(shlex.quote(str(c)) for c in cmd)


def log_path() -> str:
    if State.log_file:
        return State.log_file
    if is_root():
        return "/var/log/linuxadmin.log"
    return os.path.join(os.path.expanduser("~"), ".linuxadmin", "linuxadmin.log")


def log_action(msg: str) -> None:
    """Registro de auditoría de todo lo que hace la herramienta."""
    path = log_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        who = os.environ.get("SUDO_USER") or os.environ.get("USER") or str(os.getuid())
        stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{stamp} [{who}] {msg}\n")
    except OSError:
        pass


def run(cmd, *, input: str | None = None, mutating: bool = False, root: bool = False,
        timeout: float | None = 120, env: dict | None = None, hide_input: bool = True) -> Result:
    """Ejecuta un comando sin shell (seguro frente a inyección).

    mutating: el comando modifica el sistema (se simula con --dry-run y se registra).
    root:     el comando necesita privilegios; si no somos root se antepone sudo.
    """
    cmd = [str(c) for c in cmd]
    if (root or mutating) and not is_root() and have("sudo"):
        cmd = ["sudo", "-n"] + cmd
    if mutating:
        shown = quote(cmd) + (" <<< (datos ocultos)" if input and hide_input else "")
        if State.dry_run:
            log_action(f"[SIMULADO] {shown}")
            return Result(0, "", "", cmd, simulated=True)
        log_action(shown)
    if State.verbose:
        print(f"  $ {quote(cmd)}", file=sys.stderr)
    full_env = dict(os.environ)
    full_env["LC_ALL"] = "C"          # salida estable y parseable en cualquier idioma
    full_env["LANG"] = "C"
    if env:
        full_env.update(env)
    try:
        p = subprocess.run(cmd, input=input, capture_output=True, text=True,
                           timeout=timeout, env=full_env)
        return Result(p.returncode, p.stdout, p.stderr, cmd)
    except FileNotFoundError:
        return Result(127, "", f"Comando no encontrado: {cmd[0]}", cmd)
    except subprocess.TimeoutExpired:
        return Result(124, "", f"Tiempo agotado ({timeout}s): {quote(cmd)}", cmd)


def read_file(path: str, default: str = "") -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return default


def human_size(n: float, precision: int = 1) -> str:
    n = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB", "PiB"):
        if abs(n) < 1024.0 or unit == "PiB":
            return f"{int(n)} {unit}" if unit == "B" else f"{n:.{precision}f} {unit}"
        n /= 1024.0
    return f"{n:.1f} PiB"


def parse_size(text: str) -> int:
    """'10M', '1.5G', '500k', '2048' -> bytes. Admite KiB/MB/etc. (base 1024)."""
    t = str(text).strip().lower().replace(",", ".").replace(" ", "")
    if not t:
        raise ValueError("tamaño vacío")
    mult = {"": 1, "b": 1, "k": 1024, "kb": 1024, "kib": 1024, "m": 1024 ** 2, "mb": 1024 ** 2,
            "mib": 1024 ** 2, "g": 1024 ** 3, "gb": 1024 ** 3, "gib": 1024 ** 3,
            "t": 1024 ** 4, "tb": 1024 ** 4, "tib": 1024 ** 4}
    i = len(t)
    while i > 0 and not (t[i - 1].isdigit() or t[i - 1] == "."):
        i -= 1
    num, unit = t[:i], t[i:]
    if unit not in mult or not num:
        raise ValueError(f"tamaño no válido: {text!r} (ejemplos: 500K, 10M, 2G)")
    return int(float(num) * mult[unit])


def sudo_reexec(extra_args: list[str] | None = None) -> None:
    """Reinicia la herramienta con sudo (no vuelve si tiene éxito)."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    args = sys.argv[1:] if extra_args is None else extra_args
    os.execvp("sudo", ["sudo", "-E", "env", f"PYTHONPATH={here}", sys.executable, "-m", "linuxadmin"] + args)
