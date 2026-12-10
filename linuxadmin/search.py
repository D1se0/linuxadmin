"""Motor de búsqueda sobre 'find': construye el comando, lo ejecuta y analiza resultados."""
from __future__ import annotations

import csv
import datetime
import hashlib
import io
import os
import re
import shutil
from dataclasses import dataclass, field

from . import core
from .core import AdminError, State, human_size, parse_size, quote, run

PRINTF = "%s\\t%T@\\t%u\\t%g\\t%m\\t%y\\t%p\\0"


@dataclass
class FindQuery:
    paths: list[str] = field(default_factory=lambda: ["."])
    names: list[str] = field(default_factory=list)          # patrones -iname (OR)
    regex: str | None = None
    ftype: str | None = None                               # f, d, l
    min_size: int | None = None                            # bytes
    max_size: int | None = None
    older_days: float | None = None                        # modificados hace MÁS de N días
    newer_days: float | None = None                        # modificados hace MENOS de N días
    accessed_older_days: float | None = None
    user: str | None = None
    group: str | None = None
    perm: str | None = None                                # '777', '-4000', '/022'
    empty: bool = False
    nouser: bool = False
    max_depth: int | None = None
    one_fs: bool = True
    exclude: list[str] = field(default_factory=list)       # rutas a podar
    limit: int = 0

    def build(self, printf: bool = True) -> list[str]:
        cmd = ["find"] + list(self.paths)
        if self.one_fs:
            cmd.append("-xdev")
        if self.max_depth is not None:
            cmd += ["-maxdepth", str(self.max_depth)]
        if self.exclude:
            cmd.append("(")
            for i, ex in enumerate(self.exclude):
                if i:
                    cmd.append("-o")
                cmd += ["-path", ex]
            cmd += [")", "-prune", "-o"]
        if self.ftype:
            cmd += ["-type", self.ftype]
        if self.names:
            if len(self.names) == 1:
                cmd += ["-iname", self.names[0]]
            else:
                cmd.append("(")
                for i, n in enumerate(self.names):
                    if i:
                        cmd.append("-o")
                    cmd += ["-iname", n]
                cmd.append(")")
        if self.regex:
            cmd += ["-regex", self.regex]
        if self.min_size is not None:
            cmd += ["-size", f"+{max(0, self.min_size - 1)}c"] if self.min_size > 0 else []
        if self.max_size is not None:
            cmd += ["-size", f"-{self.max_size + 1}c"]
        if self.older_days is not None:
            cmd += ["-mtime", f"+{int(self.older_days)}"] if self.older_days >= 1 else ["-mmin", f"+{int(self.older_days * 1440)}"]
        if self.newer_days is not None:
            cmd += ["-mtime", f"-{int(self.newer_days)}"] if self.newer_days >= 1 else ["-mmin", f"-{int(self.newer_days * 1440)}"]
        if self.accessed_older_days is not None:
            cmd += ["-atime", f"+{int(self.accessed_older_days)}"]
        if self.user:
            cmd += ["-user", self.user]
        if self.group:
            cmd += ["-group", self.group]
        if self.perm:
            cmd += ["-perm", self.perm]
        if self.empty:
            cmd.append("-empty")
        if self.nouser:
            cmd += ["(", "-nouser", "-o", "-nogroup", ")"]
        cmd += ["-printf", PRINTF] if printf else ["-print"]
        return cmd

    def display(self) -> str:
        shown = self.build(printf=False)
        return quote(shown)


@dataclass
class Hit:
    size: int
    mtime: float
    user: str
    group: str
    mode: str
    ftype: str
    path: str

    @property
    def date(self) -> str:
        return datetime.datetime.fromtimestamp(self.mtime).strftime("%Y-%m-%d %H:%M")


def parse_hits(raw: str) -> list[Hit]:
    hits = []
    for rec in raw.split("\0"):
        if not rec:
            continue
        parts = rec.split("\t", 6)
        if len(parts) != 7:
            continue
        try:
            hits.append(Hit(int(parts[0]), float(parts[1]), parts[2], parts[3], parts[4], parts[5], parts[6]))
        except ValueError:
            continue
    return hits


def execute(q: FindQuery, timeout: float = 300, root: bool = True) -> tuple[list[Hit], str]:
    """Devuelve (hits, errores_de_permiso)."""
    for p in q.paths:
        if not os.path.exists(os.path.expanduser(p)):
            raise AdminError(f"La ruta '{p}' no existe.")
    q.paths = [os.path.expanduser(p) for p in q.paths]
    r = run(q.build(), root=root, timeout=timeout)
    if r.rc == 124:
        raise AdminError("La búsqueda tardó demasiado y se canceló. Prueba con una carpeta más concreta.")
    if r.rc == 127:
        raise AdminError("No se encontró el comando 'find'.")
    hits = parse_hits(r.out)
    if q.limit:
        hits = hits[: q.limit]
    return hits, r.err


def top_files(path: str, n: int = 20, min_size: int = 0, one_fs: bool = True, root: bool = True) -> list[Hit]:
    q = FindQuery(paths=[path], ftype="f", min_size=min_size or None, one_fs=one_fs,
                  exclude=["/proc", "/sys", "/dev", "/run"] if path == "/" else [])
    hits, _ = execute(q, timeout=600, root=root)
    hits.sort(key=lambda h: h.size, reverse=True)
    return hits[:n]


def total_size(hits: list[Hit]) -> int:
    return sum(h.size for h in hits)


def export_csv(hits: list[Hit], path: str) -> str:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["ruta", "tipo", "tamano_bytes", "tamano", "modificado", "usuario", "grupo", "permisos"])
        for h in hits:
            w.writerow([h.path, h.ftype, h.size, human_size(h.size), h.date, h.user, h.group, h.mode])
    return path


def find_duplicates(paths: list[str], min_size: int = 1024, limit_groups: int = 50, root: bool = True) -> list[list[Hit]]:
    """Duplicados: agrupa por tamaño y confirma con SHA-256 (primero 64 KiB como prefiltro)."""
    q = FindQuery(paths=paths, ftype="f", min_size=max(1, min_size))
    hits, _ = execute(q, timeout=900, root=root)
    by_size: dict[int, list[Hit]] = {}
    for h in hits:
        by_size.setdefault(h.size, []).append(h)
    groups = []

    def digest(path: str, limit: int | None = None) -> str | None:
        try:
            m = hashlib.sha256()
            with open(path, "rb") as fh:
                if limit:
                    m.update(fh.read(limit))
                else:
                    for chunk in iter(lambda: fh.read(1 << 20), b""):
                        m.update(chunk)
            return m.hexdigest()
        except OSError:
            return None
    for size, items in by_size.items():
        if len(items) < 2:
            continue
        quick: dict[str, list[Hit]] = {}
        for h in items:
            d = digest(h.path, 65536)
            if d:
                quick.setdefault(d, []).append(h)
        for cand in quick.values():
            if len(cand) < 2:
                continue
            full: dict[str, list[Hit]] = {}
            for h in cand:
                d = digest(h.path)
                if d:
                    full.setdefault(d, []).append(h)
            groups.extend(g for g in full.values() if len(g) > 1)
    groups.sort(key=lambda g: g[0].size * (len(g) - 1), reverse=True)
    return groups[:limit_groups]


def grep_content(path: str, text: str, ignore_case: bool = True, include: str | None = None, max_results: int = 200) -> list[str]:
    path = os.path.expanduser(path)
    if not os.path.exists(path):
        raise AdminError(f"La ruta '{path}' no existe.")
    cmd = ["grep", "-rIn", "--binary-files=without-match", "-F"] + (["-i"] if ignore_case else [])
    if include:
        cmd += ["--include", include]
    cmd += ["--", text, path]
    r = run(cmd, root=True, timeout=300)
    return r.lines()[:max_results]


def broken_symlinks(path: str) -> list[str]:
    r = run(["find", os.path.expanduser(path), "-xdev", "-xtype", "l"], root=True, timeout=300)
    return r.lines()


def trash_dir() -> str:
    base = "/var/lib/linuxadmin/papelera" if core.is_root() else os.path.join(os.path.expanduser("~"), ".linuxadmin", "papelera")
    return base


def move_to_trash(paths: list[str]) -> tuple[str, int]:
    """Mueve a una papelera propia (recuperable) en lugar de borrar definitivamente."""
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    dest = os.path.join(trash_dir(), stamp)
    n = 0
    if State.dry_run:
        return dest, len(paths)
    os.makedirs(dest, mode=0o700, exist_ok=True)
    for p in paths:
        target = os.path.join(dest, p.lstrip("/").replace("/", "__"))
        try:
            shutil.move(p, target)
            n += 1
        except (OSError, shutil.Error):
            r = run(["mv", "--", p, target], mutating=True)
            n += 1 if r.ok else 0
    core.log_action(f"{n} elementos movidos a la papelera {dest}")
    return dest, n


def delete_paths(paths: list[str]) -> int:
    n = 0
    for p in paths:
        if os.path.realpath(p) in ("/", "/etc", "/usr", "/bin", "/home", "/var", "/boot"):
            continue
        r = run(["rm", "-rf", "--", p], mutating=True)
        n += 1 if r.ok else 0
    core.log_action(f"{n} elementos eliminados definitivamente")
    return n


def compress_paths(paths: list[str], dest: str) -> str:
    r = run(["tar", "-czPf", dest, "--"] + paths, mutating=True, timeout=1800)
    if not r.ok and r.rc != 1:
        raise AdminError(f"No se pudo comprimir: {r.text}")
    return dest


# Búsquedas predefinidas para novatos
PRESETS = [
    ("grandes", "Archivos más grandes", "Los archivos que más espacio ocupan en una carpeta"),
    ("gigantes", "Archivos mayores de un tamaño", "Ej.: todo lo que pese más de 500 MB"),
    ("antiguos", "Archivos sin modificar desde hace tiempo", "Candidatos a archivar o borrar"),
    ("recientes", "Modificados recientemente", "¿Qué ha cambiado en las últimas horas/días?"),
    ("vacios", "Archivos y carpetas vacíos", "Basura típica"),
    ("tipo", "Por extensión (.log, .iso, .mp4...)", "Busca por tipo de archivo"),
    ("nombre", "Por nombre", "Con comodín: *factura*.pdf"),
    ("usuario", "De un usuario", "Todo lo que pertenece a una persona"),
    ("permisos", "Con permisos peligrosos", "777, SETUID, escribibles por todos..."),
    ("huerfanos", "Sin propietario (huérfanos)", "Quedan tras borrar usuarios"),
    ("enlaces", "Enlaces simbólicos rotos", "Apuntan a algo que ya no existe"),
    ("duplicados", "Archivos duplicados", "Mismo contenido: libera espacio"),
    ("contenido", "Texto dentro de archivos (grep)", "Busca una palabra dentro de los ficheros"),
    ("avanzada", "Búsqueda avanzada (todos los filtros)", "Combina tamaño + fecha + usuario + permisos..."),
]
EXTENSION_GROUPS = {
    "imagenes": ["*.jpg", "*.jpeg", "*.png", "*.gif", "*.bmp", "*.webp", "*.svg", "*.tiff"],
    "videos": ["*.mp4", "*.mkv", "*.avi", "*.mov", "*.wmv", "*.flv", "*.webm"],
    "audio": ["*.mp3", "*.flac", "*.wav", "*.ogg", "*.m4a", "*.aac"],
    "documentos": ["*.pdf", "*.doc", "*.docx", "*.odt", "*.xls", "*.xlsx", "*.ods", "*.ppt", "*.pptx", "*.txt"],
    "comprimidos": ["*.zip", "*.tar", "*.gz", "*.tgz", "*.bz2", "*.xz", "*.7z", "*.rar", "*.zst"],
    "logs": ["*.log", "*.log.*"],
    "isos": ["*.iso", "*.img", "*.qcow2", "*.vdi", "*.vmdk"],
    "copias": ["*.bak", "*.old", "*~", "*.orig", "*.tmp", "*.swp"],
    "codigo": ["*.py", "*.js", "*.c", "*.h", "*.java", "*.go", "*.rs", "*.sh", "*.php", "*.html", "*.css"],
}
