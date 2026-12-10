"""Capa visual: colores, cajas, tablas, barras, menús y preguntas interactivas."""
from __future__ import annotations

import os
import re
import shutil
import sys
import unicodedata
from typing import Callable, Iterable, Sequence

from . import core

_ANSI = re.compile(r"\x1b\[[0-9;]*m")


class Abort(Exception):
    """Entrada terminada (EOF / Ctrl-D)."""


class Cancel(Exception):
    """El usuario canceló la operación actual."""


class Quit(Exception):
    """El usuario quiere salir de la aplicación."""


class Cfg:
    color = sys.stdout.isatty() and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"
    unicode = (sys.stdout.encoding or "").lower().replace("-", "") in ("utf8", "utf8mb4")
    interactive = sys.stdin.isatty()


_STYLES = {"bold": "1", "dim": "2", "italic": "3", "under": "4", "red": "31", "green": "32", "yellow": "33",
           "blue": "34", "magenta": "35", "cyan": "36", "white": "97", "gray": "90",
           "bg_red": "41", "bg_green": "42", "bg_yellow": "43", "bg_blue": "44", "bg_cyan": "46"}


def c(text, *styles: str) -> str:
    if not Cfg.color or not styles:
        return str(text)
    codes = ";".join(_STYLES[s] for s in styles if s in _STYLES)
    return f"\x1b[{codes}m{text}\x1b[0m"


def strip_ansi(s: str) -> str:
    return _ANSI.sub("", s)


def vlen(s: str) -> int:
    """Longitud visible (ignora colores y cuenta caracteres anchos como 2)."""
    n = 0
    for ch in strip_ansi(s):
        if unicodedata.combining(ch) or ch in "‍️":
            continue
        n += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return n


def pad(s: str, width: int, align: str = "<") -> str:
    gap = max(0, width - vlen(s))
    if align == ">":
        return " " * gap + s
    if align == "^":
        return " " * (gap // 2) + s + " " * (gap - gap // 2)
    return s + " " * gap


def truncate(s: str, width: int) -> str:
    if vlen(s) <= width:
        return s
    plain = strip_ansi(s)
    out, n = "", 0
    for ch in plain:
        w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if n + w > width - 1:
            break
        out += ch
        n += w
    return out + "…"


def term_width() -> int:
    return max(60, min(shutil.get_terminal_size((100, 24)).columns, 140))


# ---- símbolos con alternativa ASCII
def sym(name: str) -> str:
    u = {"ok": "✔", "bad": "✘", "warn": "▲", "info": "ℹ", "dot": "●", "arrow": "➜", "bullet": "•",
         "full": "█", "empty": "░", "h": "─", "v": "│", "tl": "╭", "tr": "╮", "bl": "╰", "br": "╯",
         "lock": "🔒", "user": "👤", "group": "👥", "disk": "💽", "search": "🔎", "shield": "🛡 ", "gear": "⚙ ",
         "doc": "📄", "bolt": "⚡", "flask": "🧪", "chart": "📊", "key": "🔑", "folder": "📁", "net": "🌐",
         "trash": "🗑 ", "help": "❓", "star": "★", "box": "📦", "clock": "🕒", "wand": "✨", "undo": "↩"}
    a = {"ok": "OK", "bad": "X", "warn": "!", "info": "i", "dot": "*", "arrow": "->", "bullet": "-",
         "full": "#", "empty": ".", "h": "-", "v": "|", "tl": "+", "tr": "+", "bl": "+", "br": "+"}
    if Cfg.unicode:
        return u.get(name, "")
    return a.get(name, "")


def ok(msg: str) -> None:
    print(f"  {c(sym('ok'), 'green', 'bold')} {msg}")


def bad(msg: str) -> None:
    print(f"  {c(sym('bad'), 'red', 'bold')} {c(msg, 'red')}")


def warn(msg: str) -> None:
    print(f"  {c(sym('warn'), 'yellow', 'bold')} {c(msg, 'yellow')}")


def info(msg: str) -> None:
    print(f"  {c(sym('info'), 'cyan', 'bold')} {msg}")


def hint(msg: str) -> None:
    print(c(f"    {msg}", "gray"))


def clear() -> None:
    if Cfg.color and sys.stdout.isatty():
        print("\x1b[2J\x1b[H", end="")


def banner(title: str, subtitle: str = "") -> None:
    w = term_width()
    line = sym("h") * (w - 2)
    print(c(sym("tl") + line + sym("tr"), "cyan"))
    for text, st in ((title, ("bold", "white")), (subtitle, ("gray",))):
        if text:
            print(c(sym("v"), "cyan") + pad(" " + c(text, *st), w - 2) + c(sym("v"), "cyan"))
    print(c(sym("bl") + line + sym("br"), "cyan"))


def header(title: str) -> None:
    print()
    print(c(f" {sym('arrow')} {title} ", "bold", "bg_blue", "white") if Cfg.color else f"== {title} ==")
    print(c(sym("h") * min(term_width(), 100), "gray"))


def box(title: str, lines: Iterable[str], color: str = "cyan") -> None:
    lines = list(lines)
    inner = max([vlen(l) for l in lines] + [vlen(title) + 2, 30])
    inner = min(inner, term_width() - 4)
    top = sym("tl") + sym("h") + " " + title + " " + sym("h") * max(0, inner - vlen(title) - 2) + sym("h") + sym("tr")
    print(c(top, color))
    for l in lines:
        print(c(sym("v"), color) + " " + pad(truncate(l, inner), inner) + " " + c(sym("v"), color))
    print(c(sym("bl") + sym("h") * (inner + 2) + sym("br"), color))


def bar(pct: float, width: int = 24, warn_at: float = 75, crit_at: float = 90, label: bool = True) -> str:
    pct = max(0.0, min(100.0, float(pct)))
    filled = int(round(width * pct / 100))
    color = "green" if pct < warn_at else ("yellow" if pct < crit_at else "red")
    body = c(sym("full") * filled, color) + c(sym("empty") * (width - filled), "gray")
    return f"{body} {pct:5.1f}%" if label else body


def table(headers: Sequence[str], rows: Sequence[Sequence], aligns: str | None = None,
          max_width: int | None = None, title: str = "") -> None:
    """Dibuja una tabla ajustada al ancho de terminal."""
    rows = [[str(x) for x in r] for r in rows]
    n = len(headers)
    aligns = aligns or "<" * n
    maxw = max_width or term_width()
    widths = [max([vlen(headers[i])] + [vlen(r[i]) for r in rows]) for i in range(n)]
    total = sum(widths) + 3 * (n - 1) + 2
    while total > maxw and max(widths) > 8:
        i = widths.index(max(widths))
        widths[i] -= 1
        total -= 1
    if title:
        print(c(f" {title}", "bold"))
    print(" " + c(" │ ".join(pad(h, widths[i], aligns[i]) for i, h in enumerate(headers)) if Cfg.unicode
                  else " | ".join(pad(h, widths[i], aligns[i]) for i, h in enumerate(headers)), "bold", "cyan"))
    print(" " + c(("─┼─" if Cfg.unicode else "-+-").join(sym("h") * w for w in widths), "gray"))
    sepc = c(" │ " if Cfg.unicode else " | ", "gray")
    for r in rows:
        print(" " + sepc.join(pad(truncate(r[i], widths[i]), widths[i], aligns[i]) for i in range(n)))
    if not rows:
        print(c("  (sin resultados)", "gray"))


def kv(pairs: Sequence[tuple[str, str]], key_width: int = 22) -> None:
    for k, v in pairs:
        print(f"  {c(pad(k, key_width), 'cyan')} {v}")


def pager(lines: Sequence[str], page: int | None = None) -> None:
    """Muestra líneas con pausa cada pantalla (solo en terminal interactiva)."""
    page = page or max(10, shutil.get_terminal_size((100, 24)).lines - 4)
    for i, line in enumerate(lines, 1):
        print(line)
        if Cfg.interactive and i % page == 0 and i < len(lines):
            try:
                ans = input(c(f"  -- {i}/{len(lines)} -- Enter para seguir, q para cortar: ", "gray"))
            except EOFError:
                return
            if ans.strip().lower() == "q":
                return


# ----------------------------------------------------------------- entrada
def _input(prompt: str) -> str:
    try:
        return input(prompt)
    except EOFError:
        raise Abort()
    except KeyboardInterrupt:
        print()
        raise Cancel()


def ask(prompt: str, default: str | None = None, validate: Callable[[str], str | None] | None = None,
        allow_empty: bool = False, help: str = "") -> str:
    """Pregunta de texto. Escribe '<' para cancelar. validate devuelve mensaje de error o None."""
    if help:
        hint(help)
    while True:
        suffix = f" [{c(default, 'green')}]" if default not in (None, "") else ""
        raw = _input(f"  {c('?', 'magenta', 'bold')} {prompt}{suffix}: ").strip()
        if raw == "<":
            raise Cancel()
        if raw == "" and default is not None:
            raw = default
        if raw == "" and not allow_empty:
            bad("Este dato es obligatorio (escribe '<' para cancelar).")
            continue
        if validate and (raw != "" or not allow_empty):
            err = validate(raw)
            if err:
                bad(err)
                continue
        return raw


def ask_int(prompt: str, default: int | None = None, minimum: int | None = None,
            maximum: int | None = None, help: str = "") -> int:
    def v(s: str):
        try:
            n = int(s)
        except ValueError:
            return "Introduce un número entero."
        if minimum is not None and n < minimum:
            return f"Debe ser como mínimo {minimum}."
        if maximum is not None and n > maximum:
            return f"Debe ser como máximo {maximum}."
        return None
    return int(ask(prompt, None if default is None else str(default), v, help=help))


def ask_secret(prompt: str) -> str:
    import getpass
    try:
        if Cfg.interactive:
            return getpass.getpass(f"  {c('?', 'magenta', 'bold')} {prompt}: ")
        return _input(f"  ? {prompt}: ")
    except EOFError:
        raise Abort()
    except KeyboardInterrupt:
        raise Cancel()


def confirm(prompt: str, default: bool = False, critical: bool = False, word: str = "SI") -> bool:
    """Confirmación sí/no. Las críticas exigen escribir una palabra (no las salta --yes)."""
    if critical:
        warn("Acción delicada.")
        ans = _input(f"  {c('?', 'red', 'bold')} {prompt} Escribe {c(word, 'bold', 'red')} para confirmar: ").strip()
        return ans == word
    if core.State.assume_yes:
        return True
    tag = "S/n" if default else "s/N"
    while True:
        ans = _input(f"  {c('?', 'magenta', 'bold')} {prompt} [{tag}]: ").strip().lower()
        if not ans:
            return default
        if ans in ("s", "si", "sí", "y", "yes"):
            return True
        if ans in ("n", "no"):
            return False
        bad("Responde s (sí) o n (no).")


def pause(msg: str = "Pulsa Enter para continuar...") -> None:
    if not Cfg.interactive and not os.environ.get("LINUXADMIN_FORCE_PAUSE"):
        return
    try:
        input(c(f"\n  {msg}", "gray"))
    except EOFError:
        raise Abort()


def menu(title: str, items: Sequence[tuple[str, str, str]], subtitle: str = "", back: str = "Volver",
         top: bool = False, footer: str = "") -> str:
    """Muestra un menú numerado. items: (clave, etiqueta, descripción). Devuelve la clave elegida o '0'."""
    while True:
        header(title)
        if subtitle:
            print(c(f"  {subtitle}", "gray"))
        print()
        for i, (key, label, desc) in enumerate(items, 1):
            num = c(f"{i:>2}", "bold", "cyan")
            print(f"  {num}) {c(label, 'bold')}" + (c(f"  – {desc}", "gray") if desc else ""))
        print()
        print(f"  {c(' 0', 'bold', 'yellow')}) {back if not top else 'Salir'}"
              + c("      ?) ayuda   q) salir de la herramienta", "gray"))
        if footer:
            print(c(f"  {footer}", "gray"))
        raw = _input(f"\n  {c('Elige una opción', 'bold')} {c(sym('arrow'), 'cyan')} ").strip().lower()
        if raw in ("0", "b", "volver", "atras", "atrás"):
            if top:
                raise Quit()
            return "0"
        if raw in ("q", "salir", "exit", "quit"):
            raise Quit()
        if raw in ("?", "h", "help", "ayuda"):
            show_help()
            continue
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            return items[int(raw) - 1][0]
        for key, label, _ in items:  # también por clave o por texto
            if raw == key.lower() or (len(raw) >= 3 and raw in label.lower()):
                return key
        bad("Opción no válida. Escribe el número de la lista.")


def show_help() -> None:
    box("Ayuda rápida", [
        "• Escribe el NÚMERO de la opción y pulsa Enter.",
        "• 0 = volver atrás      q = salir de la herramienta",
        "• En cualquier pregunta: Enter acepta el valor [entre corchetes],",
        "  y '<' cancela la operación sin hacer cambios.",
        "• Todo cambio pide confirmación y se registra en el log.",
        "• Antes de modificar cuentas se hace una copia de seguridad",
        "  (menú Copias de seguridad > Restaurar para deshacer).",
        "• Con --dry-run (o el modo simulación) nada se modifica.",
    ], "yellow")
    pause()


def choose(prompt: str, options: Sequence[tuple[str, str]], default: int = 1) -> str:
    """Elige una opción de una lista corta. options: (valor, texto)."""
    for i, (_, text) in enumerate(options, 1):
        print(f"    {c(str(i), 'cyan', 'bold')}) {text}")

    def v(s: str):
        return None if s.isdigit() and 1 <= int(s) <= len(options) else f"Elige un número entre 1 y {len(options)}."
    n = int(ask(prompt, str(default), v))
    return options[n - 1][0]


def pick(prompt: str, items: Sequence[str], page_size: int = 15, labels: Sequence[str] | None = None,
         multi: bool = False) -> list[str] | str:
    """Selecciona uno (o varios) elementos de una lista larga, con búsqueda y paginación.

    Escribe un número, nombre exacto, texto para filtrar, 'a' para todos (multi), o rangos '1-5,8'.
    """
    items = list(items)
    labels = list(labels) if labels is not None else items
    if not items:
        raise Cancel()
    flt, page = "", 0
    while True:
        idx = [i for i, l in enumerate(labels) if flt.lower() in strip_ansi(l).lower()]
        pages = max(1, (len(idx) + page_size - 1) // page_size)
        page = min(page, pages - 1)
        for pos in idx[page * page_size:(page + 1) * page_size]:
            print(f"   {c(f'{pos + 1:>4}', 'cyan', 'bold')}) {labels[pos]}")
        print(c(f"   Página {page + 1}/{pages} · {len(idx)} de {len(items)} elementos"
                + (f" · filtro: '{flt}'" if flt else "")
                + "  [n]siguiente [p]anterior [/texto]filtrar [/]quitar filtro"
                + (" [a]todos rangos:1-5,8" if multi else ""), "gray"))
        raw = _input(f"  {c('?', 'magenta', 'bold')} {prompt}: ").strip()
        if raw == "<":
            raise Cancel()
        if raw == "n":
            page = min(page + 1, pages - 1); continue
        if raw == "p":
            page = max(page - 1, 0); continue
        if raw.startswith("/"):
            flt, page = raw[1:], 0; continue
        if multi and raw.lower() == "a":
            return [items[i] for i in idx]
        if raw in items:
            return [raw] if multi else raw
        sel = _parse_ranges(raw, len(items))
        if sel:
            chosen = [items[i - 1] for i in sel]
            if multi:
                return chosen
            if len(chosen) == 1:
                return chosen[0]
        if raw:
            flt, page = raw, 0  # texto libre = filtrar
            if len([i for i, l in enumerate(labels) if flt.lower() in strip_ansi(l).lower()]) == 0:
                bad("Sin coincidencias."); flt = ""


def _parse_ranges(raw: str, maximum: int) -> list[int]:
    out: list[int] = []
    for part in raw.replace(" ", "").split(","):
        if not part:
            continue
        if part.isdigit():
            out.append(int(part))
        elif re.fullmatch(r"\d+-\d+", part):
            a, b = map(int, part.split("-"))
            out.extend(range(a, b + 1))
        else:
            return []
    return [n for n in out if 1 <= n <= maximum]


def progress(i: int, total: int, label: str = "", width: int = 30) -> None:
    pct = 100 * i / max(1, total)
    end = "\n" if i >= total else "\r"
    if not sys.stdout.isatty():
        if i == total or i % max(1, total // 10) == 0:
            print(f"  [{i}/{total}] {label}")
        return
    print(f"  {bar(pct, width, 101, 101, label=False)} {i}/{total} {truncate(label, 30):<30}", end=end, flush=True)
