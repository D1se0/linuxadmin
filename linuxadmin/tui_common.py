"""Utilidades compartidas por los menús."""
from __future__ import annotations

import functools
import os

from . import core, distro, ui, users
from .core import AdminError


def guarded(fn):
    """Decorador: captura errores y cancelaciones para que ningún menú se caiga."""
    @functools.wraps(fn)
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except ui.Cancel:
            ui.info("Operación cancelada. No se ha cambiado nada.")
        except AdminError as e:
            ui.bad(str(e))
        except PermissionError as e:
            ui.bad(f"Permiso denegado: {e}. Ejecuta la herramienta con sudo.")
        except (ui.Abort, ui.Quit):
            raise
        except KeyboardInterrupt:
            print()
            ui.info("Interrumpido.")
        return None
    return wrapper


def result(msg) -> None:
    if isinstance(msg, str) and msg:
        ui.ok(msg)
    if core.State.dry_run:
        ui.warn("MODO SIMULACIÓN: no se ha modificado nada realmente.")


def status_colored(u: users.UserInfo) -> str:
    s = u.status
    col = {"activa": "green", "bloqueada": "red", "expirada": "yellow", "SIN CLAVE": "red",
           "sin login": "gray", "sin clave": "gray"}.get(s, "white")
    return ui.c(s, col, "bold" if s in ("SIN CLAVE", "bloqueada") else "")


def user_label(u: users.UserInfo) -> str:
    name = ui.pad(ui.c(u.name, "bold"), 18)
    return f"{name} uid {u.uid:<6} {ui.pad(status_colored(u), 10)} {ui.truncate(u.comment, 28)}"


def pick_user(prompt: str = "Elige un usuario (número o nombre)", include_system: bool = False, multi: bool = False,
              only: list[users.UserInfo] | None = None):
    ul = only if only is not None else users.list_users(include_system=include_system)
    if not ul:
        ui.warn("No hay usuarios que mostrar." + ("" if include_system else " (los de sistema están ocultos)"))
        raise ui.Cancel()
    return ui.pick(prompt, [u.name for u in ul], labels=[user_label(u) for u in ul], multi=multi)


def pick_group(prompt: str = "Elige un grupo", include_system: bool = False):
    gl = users.list_groups(include_system=include_system)
    if not gl:
        raise ui.Cancel()
    return ui.pick(prompt, [g.name for g in gl],
                   labels=[f"{ui.pad(ui.c(g.name, 'bold'), 20)} gid {g.gid:<6} {len(g.members)} miembros" for g in gl])


def users_table(ul: list[users.UserInfo], show_groups: bool = True) -> None:
    ag = distro.current().admin_group
    rows = []
    for u in ul:
        rows.append([u.name, u.uid, u.comment, status_colored(u), "★" if ag in u.groups else "",
                     ", ".join(u.groups) if show_groups else "", u.shell])
    ui.table(["Usuario", "UID", "Nombre", "Estado", "Adm", "Grupos", "Shell"] if show_groups
             else ["Usuario", "UID", "Nombre", "Estado", "Adm", "", "Shell"], rows)


def ask_path(prompt: str, default: str | None = None, must_exist: bool = True, kind: str = "any") -> str:
    def v(s: str):
        p = os.path.expanduser(s)
        if must_exist and not os.path.exists(p):
            return f"'{s}' no existe."
        if kind == "dir" and os.path.exists(p) and not os.path.isdir(p):
            return f"'{s}' no es una carpeta."
        if kind == "file" and os.path.exists(p) and not os.path.isfile(p):
            return f"'{s}' no es un fichero."
        return None
    return os.path.abspath(os.path.expanduser(ui.ask(prompt, default, v)))


def ask_username(prompt: str = "Nombre de usuario (login)", must_exist: bool | None = None) -> str:
    def v(s: str):
        e = users.validate_username(s)
        if e:
            return e
        if must_exist is False and users.user_exists(s):
            return f"'{s}' ya existe."
        if must_exist is True and not users.user_exists(s):
            return f"'{s}' no existe."
        return None
    return ui.ask(prompt, validate=v, help="Solo minúsculas, números, _ y -  (ej: maria_lopez)")


def banner_privileges() -> None:
    if not core.is_root():
        ui.warn("No eres administrador: solo funcionarán las opciones de consulta. Reinicia con 'sudo' para poder modificar.")
    if core.State.dry_run:
        ui.warn("MODO SIMULACIÓN activo: los cambios se muestran pero NO se ejecutan.")


def show_password_box(name: str, pw: str) -> None:
    score, label, _ = users.password_strength(pw)
    ui.box("Contraseña generada", [f"Usuario:     {name}", f"Contraseña:  {ui.c(pw, 'bold', 'yellow')}",
                                   f"Fortaleza:   {label} ({score}/100)", "", "Anótala ahora: no se vuelve a mostrar."], "yellow")
