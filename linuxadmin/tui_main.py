"""Menú principal, pantalla de bienvenida y ayuda."""
from __future__ import annotations

import os

from . import APP_NAME, __version__, core, disk, distro, system, ui, users
from .tui_common import banner_privileges, guarded


def distros_lines(highlight: bool = True) -> list[str]:
    cur = distro.current()
    lines = []
    for fam, name, ids, pm, admin, status in distro.SUPPORTED:
        mark = ui.c(ui.sym("ok"), "green", "bold") if fam == cur.family and highlight else " "
        you = ui.c("  ← tu sistema", "cyan", "bold") if fam == cur.family and highlight else ""
        lines.append(f"{mark} {ui.c(name, 'bold')}{you}")
        lines.append(ui.c(f"    gestor: {pm} · admin: {admin} · {status}", "gray"))
    return lines


def show_distros() -> None:
    cur = distro.current()
    ui.header("Distribuciones soportadas")
    ui.box("Linux compatibles", distros_lines())
    if cur.known:
        ui.ok(f"Detectado: {cur.pretty} → familia '{cur.family}' totalmente reconocida.")
    else:
        ui.warn(f"Detectado: {cur.pretty}. Familia no reconocida: se usarán los comandos estándar (useradd, usermod, chage...) y puede que algunas funciones de paquetes no estén disponibles.")
    ui.kv([("Gestor de paquetes", cur.pkg_manager or "no detectado"), ("Grupo de administradores", cur.admin_group), ("Shell sin login", cur.nologin),
           ("systemd", "sí" if cur.has_systemd else "no"), ("useradd disponible", "sí" if cur.has_useradd else "no (se usa adduser de BusyBox)")], 26)


def welcome() -> None:
    ui.banner(f"{APP_NAME} {__version__}  ·  Administración visual de Linux", "Usuarios · Permisos · Discos · Búsqueda · Seguridad · Informes · Laboratorio")
    cur = distro.current()
    ui.box("Compatibilidad", [
        f"Sistema detectado: {ui.c(cur.pretty, 'bold')}  →  " + (ui.c("SOPORTADO " + ui.sym("ok"), "green", "bold") if cur.known else ui.c("no reconocido (modo genérico)", "yellow")),
        "Funciona en: Debian/Ubuntu/Mint/Kali · RHEL/Rocky/Alma/CentOS/Fedora · Arch/Manjaro · openSUSE/SLES",
        "              Alpine · Gentoo · Void · NixOS (parcial).  Más detalle: Ayuda > Distribuciones",
    ], "green" if cur.known else "yellow")
    banner_privileges()


def dashboard() -> None:
    i = system.system_info()
    ul = users.list_users(include_system=False)
    locked = sum(1 for u in ul if u.status in ("bloqueada", "expirada"))
    lines = [f"{ui.c(i['hostname'], 'bold')} · {i['distro']} · kernel {i['kernel']} · up {system.fmt_uptime(i['uptime'])}",
             f"Usuarios: {ui.c(len(ul), 'bold')} normales ({locked} bloqueados/caducados) · Memoria {ui.bar(100 * i['mem_used'] / max(1, i['mem_total']), 14)} · Carga {i['load'][0]:.2f}"]
    for f in sorted(disk.filesystems(), key=lambda f: f.mount)[:4]:
        lines.append(f"{ui.pad(f.mount, 12)} {ui.bar(f.pct, 20)}  {core.human_size(f.avail)} libres")
    ui.box("Panel", lines)


def show_about() -> None:
    ui.header("Acerca de")
    ui.kv([("Herramienta", f"{APP_NAME} {__version__}"), ("Log de acciones", core.log_path()), ("Copias de seguridad", __import__("linuxadmin.backup", fromlist=["x"]).backup_dir()),
           ("Modo simulación", "ACTIVO" if core.State.dry_run else "no"), ("Administrador", "sí" if core.is_root() else "no (solo lectura)")], 22)
    ui.hint("Todo se realiza con las herramientas del propio sistema: useradd, usermod, chage, find, lsblk, setfacl, mount...")
    ui.hint("Los comandos ejecutados quedan en el log. Con --verbose se muestran en pantalla.")


def toggle_dry() -> None:
    core.State.dry_run = not core.State.dry_run
    ui.ok("Modo simulación " + ("ACTIVADO: nada se modificará." if core.State.dry_run else "desactivado: los cambios serán reales."))


def menu_help() -> None:
    while True:
        k = ui.menu("❓ AYUDA", [("guide", "Guía rápida para empezar", ""), ("distros", "Distribuciones soportadas", ""), ("gloss", "Glosario (UID, sudo, chmod...)", ""),
                               ("dry", "Activar/desactivar modo simulación", "prueba sin riesgo"), ("about", "Acerca de / rutas de log y copias", "")])
        if k == "0":
            return
        if k == "guide":
            ui.box("Guía rápida", [
                "1. Para empezar sin saber nada:  menú  Asistentes.",
                "2. Crear muchos usuarios:  Importación masiva > Plantilla CSV > rellénala > Importar.",
                "3. ¿Te da miedo romper algo?  Activa el modo simulación (Ayuda > simulación).",
                "4. Antes de cada cambio se guarda una copia: Copias de seguridad > Restaurar.",
                "5. Para practicar con datos falsos:  Laboratorio.",
                "6. Todo comando se registra en el log; nada se hace a escondidas."])
        elif k == "distros":
            show_distros()
        elif k == "gloss":
            ui.box("Glosario", [
                "UID/GID     Número que identifica a un usuario/grupo (los normales empiezan en 1000).",
                "root        Superusuario: puede hacerlo todo. UID 0.",
                "sudo/wheel  Grupo cuyos miembros pueden actuar como root.",
                "shell       Programa que se abre al entrar (/bin/bash). nologin = no permite entrar.",
                "home        Carpeta personal del usuario (/home/nombre).",
                "chmod 755   Permisos octales: dueño rwx(7), grupo r-x(5), otros r-x(5).",
                "setgid      En carpetas: lo nuevo hereda el grupo de la carpeta.",
                "sticky      En carpetas: solo el dueño puede borrar sus archivos (/tmp).",
                "ACL         Permisos extra para personas concretas.",
                "inodo       Registro que representa un archivo; si se agotan no puedes crear más.",
                "fstab       Lista de discos que se montan al arrancar.",
                "SMART       Autodiagnóstico del disco duro.", "loopback   Un fichero que se usa como si fuera un disco."])
        elif k == "dry":
            toggle_dry()
        else:
            show_about()
        ui.pause()


def main_menu() -> None:
    from . import tui_disk, tui_files, tui_system, tui_users
    welcome()
    ui.pause("Pulsa Enter para empezar...")
    while True:
        try:
            ui.clear()
            dashboard()
        except Exception as exc:  # el panel nunca debe impedir usar la herramienta
            ui.warn(f"No se pudo cargar el panel: {exc}")
        k = ui.menu(f"MENÚ PRINCIPAL {'· SIMULACIÓN' if core.State.dry_run else ''}", [
            ("wiz", f"{ui.sym('wand')} Asistentes", "tareas guiadas: nuevo empleado, disco lleno, no puedo entrar..."),
            ("users", f"{ui.sym('user')} Usuarios", "crear, bloquear, eliminar, modificar, contraseñas, sudo, SSH"),
            ("groups", f"{ui.sym('group')} Grupos", ""),
            ("bulk", f"{ui.sym('box')} Importación masiva (CSV)", "crea cientos de usuarios de golpe"),
            ("perms", f"{ui.sym('lock')} Permisos y propietarios", "editor visual, ACL, plantillas"),
            ("disk", f"{ui.sym('disk')} Discos y almacenamiento", "espacio, montajes, SMART, limpieza"),
            ("search", f"{ui.sym('search')} Buscador de archivos", "por tamaño, fecha, tipo, dueño, duplicados..."),
            ("sec", f"{ui.sym('shield')} Auditoría de seguridad", "puntuación y correcciones"),
            ("sys", f"{ui.sym('gear')} Sistema", "procesos, servicios, red, accesos, paquetes"),
            ("rep", f"{ui.sym('chart')} Informes", "HTML, Markdown, JSON, CSV"),
            ("lab", f"{ui.sym('flask')} Laboratorio de pruebas", "usuarios aleatorios, escenarios, discos virtuales"),
            ("bak", f"{ui.sym('undo')} Copias de seguridad / Deshacer", ""),
            ("help", f"{ui.sym('help')} Ayuda y distribuciones soportadas", ""),
        ], top=True)
        if k == "wiz":
            tui_system.menu_wizards()
        elif k == "users":
            tui_users.menu_users()
        elif k == "groups":
            tui_users.menu_groups()
        elif k == "bulk":
            tui_users.menu_bulk()
        elif k == "perms":
            tui_files.menu_perms()
        elif k == "disk":
            tui_disk.menu_disk()
        elif k == "search":
            tui_files.menu_search()
        elif k == "sec":
            tui_system.menu_security(); ui.pause()
        elif k == "sys":
            tui_system.menu_system()
        elif k == "rep":
            tui_system.menu_reports(); ui.pause()
        elif k == "lab":
            tui_system.menu_lab()
        elif k == "bak":
            tui_system.menu_backup()
        elif k == "help":
            menu_help()
