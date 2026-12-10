"""Menús de usuarios, grupos e importación masiva."""
from __future__ import annotations

import os

from . import backup, core, distro, lab, ui, users
from .core import AdminError, State
from .tui_common import (ask_path, ask_username, guarded, pick_group, pick_user, result, show_password_box,
                         status_colored, user_label, users_table)


def menu_users() -> None:
    while True:
        k = ui.menu(f"{ui.sym('user')} USUARIOS", [
            ("list", "Ver usuarios", "tabla con estado, grupos y permisos"),
            ("info", "Ficha de un usuario", "todos los detalles + diagnóstico"),
            ("new", "Crear usuario (asistente)", "paso a paso, con explicaciones"),
            ("quick", "Crear usuario rápido", "solo nombre; contraseña aleatoria"),
            ("lock", "Bloquear usuario", "impide entrar (también por SSH)"),
            ("unlock", "Desbloquear usuario", ""),
            ("del", "Eliminar usuario", "con copia del home opcional"),
            ("edit", "Modificar usuario", "shell, nombre, home, UID, grupos, caducidad..."),
            ("pw", "Contraseñas", "cambiar, generar, forzar cambio, política"),
            ("sudo", "Administradores (sudo)", "dar o quitar permisos de administrador"),
            ("ssh", "Claves SSH", "añadir, generar y listar"),
            ("sessions", "Sesiones y procesos", "quién está conectado; expulsar"),
            ("search", "Buscar usuarios", "por nombre, comentario, shell..."),
        ], subtitle="Gestiona cuentas de usuario del sistema")
        if k == "0":
            return
        {"list": list_users, "info": user_info, "new": create_wizard, "quick": quick_create, "lock": lock, "unlock": unlock,
         "del": delete, "edit": edit_menu, "pw": password_menu, "sudo": sudo_menu, "ssh": ssh_menu,
         "sessions": sessions, "search": search}[k]()
        ui.pause()


@guarded
def list_users() -> None:
    ui.header("Usuarios del sistema")
    scope = ui.choose("¿Qué usuarios quieres ver?", [("humans", "Solo usuarios normales (personas)"), ("all", "Todos (incluye cuentas del sistema)"),
                                                     ("locked", "Solo bloqueados / caducados / sin clave"), ("admins", "Solo administradores")])
    ul = users.list_users(include_system=scope == "all")
    if scope == "locked":
        ul = [u for u in users.list_users() if u.status in ("bloqueada", "expirada", "SIN CLAVE")]
    if scope == "admins":
        ag = distro.current().admin_group
        ul = [u for u in users.list_users() if ag in u.groups]
    users_table(ul)
    ui.info(f"{len(ul)} usuarios mostrados.")


def diagnose(u: users.UserInfo) -> list[tuple[str, str, str]]:
    """Lista (nivel, titulo, explicacion) de por qué un usuario podría no poder entrar."""
    out = []
    if u.expire_day == users.LOCK_EXPIRE_DAY:
        out.append(("bad", "Cuenta bloqueada", "Se bloqueó con la herramienta (contraseña + expiración). Usa 'Desbloquear'."))
    elif u.locked:
        out.append(("bad", "Contraseña bloqueada", "El campo de contraseña empieza por '!'. Usa 'Desbloquear'."))
    if u.expired:
        out.append(("bad", f"Cuenta caducada el {u.expire_date}", "Cambia la fecha en Modificar > Caducidad."))
    if not u.has_login_shell:
        out.append(("warn", f"Shell sin login ({u.shell})", "Es una cuenta de servicio o está deshabilitada; cambia la shell para permitir login."))
    if u.no_password:
        out.append(("bad", "Sin contraseña", "Cualquiera podría entrar sin clave si el sistema lo permite. Asigna una."))
    elif u.shadow_known and not u.has_password and not u.locked:
        out.append(("warn", "No tiene contraseña válida", "Solo podrá entrar con clave SSH. Asigna contraseña si la necesita."))
    if u.last_change == 0:
        out.append(("info", "Debe cambiar la contraseña en el próximo acceso", ""))
    if u.max_days is not None and u.max_days < 99999 and u.last_change and u.last_change > 0:
        left = u.last_change + u.max_days - users._today_days()
        if left < 0:
            out.append(("bad", "Contraseña caducada", f"Caducó hace {-left} días."))
        elif left < 15:
            out.append(("warn", "Contraseña a punto de caducar", f"Quedan {left} días."))
    if not os.path.isdir(u.home):
        out.append(("warn", f"La carpeta personal {u.home} no existe", "Créala con mkhomedir o modifica el home."))
    if not os.path.exists(u.shell) and u.shell:
        out.append(("bad", f"La shell {u.shell} no existe", "El login fallará. Cambia la shell."))
    if not out:
        out.append(("ok", "Todo en orden: el usuario puede iniciar sesión", ""))
    return out


@guarded
def user_info() -> None:
    name = pick_user(include_system=True)
    u = users.require_user(name)
    ui.header(f"Ficha de {name}")
    sess = users.logged_in_users().get(name, 0)
    last = users.last_logins().get(name, "nunca")
    size = users.dir_size(u.home)
    ui.kv([("Usuario", ui.c(u.name, "bold")), ("UID / GID", f"{u.uid} / {u.gid} ({u.primary_group})"),
           ("Nombre completo", u.comment or "-"), ("Estado", status_colored(u)), ("Shell", u.shell),
           ("Carpeta personal", f"{u.home}" + (f"  ({core.human_size(size)})" if size is not None else "  (no existe)")),
           ("Grupos", ", ".join(u.groups)), ("Administrador", "sí" if distro.current().admin_group in u.groups else "no"),
           ("Sesiones abiertas", str(sess)), ("Último acceso", last),
           ("Contraseña cambiada", u.last_change_date), ("Caducidad contraseña", f"{u.max_days} días" if u.max_days and u.max_days < 99999 else "nunca"),
           ("Cuenta expira", u.expire_date if u.expire_day not in (None, -1, users.LOCK_EXPIRE_DAY) else ("bloqueada" if u.expire_day == users.LOCK_EXPIRE_DAY else "nunca"))])
    ui.header("Diagnóstico")
    for lvl, title, why in diagnose(u):
        {"ok": ui.ok, "bad": ui.bad, "warn": ui.warn, "info": ui.info}[lvl](title)
        if why:
            ui.hint(why)


def _ask_groups(prompt: str = "Grupos secundarios (separados por coma, vacío = ninguno)") -> list[str]:
    raw = ui.ask(prompt, allow_empty=True, help="Ej: docker,www-data. Si un grupo no existe se creará.")
    return [g.strip() for g in raw.replace(";", ",").split(",") if g.strip()]


@guarded
def create_wizard() -> None:
    ui.header("Crear usuario · asistente")
    ui.info("Pulsa Enter para aceptar el valor por defecto [entre corchetes]. '<' cancela.")
    name = ask_username(must_exist=False)
    full = ui.ask("Nombre completo (opcional)", allow_empty=True, default="")
    mode = ui.choose("¿Cómo quieres la contraseña?", [("gen", "Generar una aleatoria segura (recomendado)"),
                                                       ("phrase", "Generar una frase fácil de recordar"),
                                                       ("own", "Escribirla yo"), ("none", "Sin contraseña (cuenta bloqueada, solo SSH por clave)")])
    pw = None
    if mode == "gen":
        pw = users.generate_password(ui.ask_int("Longitud", 16, 8, 64))
    elif mode == "phrase":
        pw = users.generate_passphrase()
    elif mode == "own":
        while True:
            pw = ui.ask_secret("Contraseña")
            p2 = ui.ask_secret("Repite la contraseña")
            if pw != p2:
                ui.bad("No coinciden."); continue
            sc, label, tips = users.password_strength(pw)
            ui.info(f"Fortaleza: {label} ({sc}/100)")
            if tips:
                ui.hint(" ".join(tips))
            if sc < 55 and not ui.confirm("La contraseña es débil. ¿Usarla igualmente?"):
                continue
            break
    spec = users.UserSpec(name=name, full_name=full, password=pw, locked=(mode == "none"))
    spec.force_change = ui.confirm("¿Obligar a cambiar la contraseña en el primer acceso?", default=mode != "own") if pw else False
    spec.sudo = ui.confirm("¿Será administrador (sudo)?", default=False)
    if ui.confirm("¿Quieres configurar opciones avanzadas (shell, grupos, caducidad, UID, home...)?", default=False):
        shells = distro.valid_shells()
        spec.shell = ui.choose("Shell", [(s, s) for s in shells] + [(distro.current().nologin, f"{distro.current().nologin}  (sin login: cuenta de servicio)")],
                               default=(shells.index(distro.default_shell()) + 1 if distro.default_shell() in shells else 1))
        pg = ui.ask("Grupo principal (vacío = crear uno con su nombre)", allow_empty=True, default="")
        spec.primary_group = pg or None
        spec.groups = _ask_groups()
        exp = ui.ask("Fecha de caducidad de la cuenta AAAA-MM-DD (vacío = nunca)", allow_empty=True, default="")
        spec.expire_date = exp or None
        md = ui.ask("Días máximos de validez de la contraseña (vacío = sin límite)", allow_empty=True, default="")
        spec.max_days = int(md) if md.isdigit() else None
        uid = ui.ask("UID concreto (vacío = automático)", allow_empty=True, default="")
        spec.uid = int(uid) if uid.isdigit() else None
        home = ui.ask("Carpeta personal (vacío = /home/usuario)", allow_empty=True, default="")
        spec.home = home or None
        hm = ui.ask("Permisos de la carpeta personal, p. ej. 750 (vacío = por defecto)", allow_empty=True, default="")
        spec.home_mode = hm or None
        key = ui.ask("Clave pública SSH (vacío = ninguna)", allow_empty=True, default="")
        spec.ssh_key = key or None
    errs = users.validate_spec(spec)
    if errs:
        for e in errs:
            ui.bad(e)
        return
    ui.box("Resumen", [f"Usuario: {spec.name}  ({spec.full_name or 'sin nombre'})", f"Shell: {spec.shell or distro.default_shell()}",
                       f"Grupo principal: {spec.primary_group or spec.name}   Extra: {', '.join(spec.groups) or '-'}",
                       f"Administrador: {'sí' if spec.sudo else 'no'}   Cambio de clave obligado: {'sí' if spec.force_change else 'no'}",
                       f"Caduca: {spec.expire_date or 'nunca'}   UID: {spec.uid or 'auto'}   Bloqueada: {'sí' if spec.locked else 'no'}"])
    if not ui.confirm("¿Crear el usuario?", default=True):
        raise ui.Cancel()
    r = users.create_user(spec)
    result(f"Usuario '{r.name}' creado (UID {r.uid}, home {r.home})")
    for w in r.warnings:
        ui.info(w)
    if r.password:
        show_password_box(r.name, r.password)


@guarded
def quick_create() -> None:
    ui.header("Crear usuario rápido")
    name = ask_username(must_exist=False)
    full = ui.ask("Nombre completo (opcional)", allow_empty=True, default="")
    r = users.create_user(users.UserSpec(name=name, full_name=full, generate_password=True, force_change=True))
    result(f"Usuario '{name}' creado.")
    if r.password:
        show_password_box(name, r.password)
        ui.hint("Deberá cambiarla en su primer acceso.")


@guarded
def lock() -> None:
    ui.header("Bloquear usuario")
    names = pick_user("Usuario(s) a bloquear", multi=True)
    full = ui.confirm("¿Bloqueo TOTAL? (también impide entrar por SSH con clave)", default=True)
    kill = ui.confirm("¿Cerrar sus sesiones y procesos ahora?", default=False)
    if not ui.confirm(f"¿Bloquear a {', '.join(names)}?", default=True):
        raise ui.Cancel()
    for n in names:
        try:
            result(users.lock_user(n, full=full, kill_sessions=kill))
        except AdminError as e:
            ui.bad(f"{n}: {e}")


@guarded
def unlock() -> None:
    ui.header("Desbloquear usuario")
    blocked = [u for u in users.list_users() if u.locked or u.expire_day == users.LOCK_EXPIRE_DAY]
    if not blocked:
        ui.info("No hay usuarios bloqueados."); return
    names = pick_user("Usuario(s) a desbloquear", multi=True, only=blocked)
    for n in names:
        try:
            result(users.unlock_user(n))
        except AdminError as e:
            ui.bad(f"{n}: {e}")


@guarded
def delete() -> None:
    ui.header("Eliminar usuario")
    ui.warn("Esta acción es irreversible para los archivos (haz copia del home si dudas).")
    names = pick_user("Usuario(s) a eliminar", multi=True)
    rm_home = ui.confirm("¿Borrar también su carpeta personal y buzón?", default=False)
    bk = None
    if rm_home and ui.confirm("¿Guardar antes una copia comprimida del home?", default=True):
        bk = ask_path("Carpeta donde guardar las copias", "/var/backups/linuxadmin/homes" if core.is_root() else os.path.expanduser("~/copias_homes"), must_exist=False)
    kill = ui.confirm("¿Terminar sus procesos en ejecución?", default=True)
    if not ui.confirm(f"Se eliminará: {', '.join(names)}.", critical=True, word="ELIMINAR"):
        raise ui.Cancel()
    for n in names:
        try:
            result(users.delete_user(n, remove_home=rm_home, backup_home=bk, kill=kill))
        except AdminError as e:
            ui.bad(f"{n}: {e}")


def edit_menu() -> None:
    @guarded
    def go(action: str) -> None:
        name = pick_user(include_system=True)
        u = users.require_user(name)
        if action == "shell":
            shells = distro.valid_shells() + [distro.current().nologin]
            sh = ui.choose(f"Nueva shell (actual: {u.shell})", [(s, s) for s in dict.fromkeys(shells)])
            result(users.modify(name, shell=sh))
        elif action == "comment":
            result(users.modify(name, comment=ui.ask("Nombre completo / comentario", u.comment, allow_empty=True)))
        elif action == "rename":
            new = ask_username("Nuevo nombre de login", must_exist=False)
            result(users.rename_user(name, new))
        elif action == "addgrp":
            result(users.add_to_groups(name, _ask_groups("Grupos a añadir (coma)") or [ui.ask("Grupo")], create_missing=ui.confirm("¿Crear los grupos que no existan?", True)))
        elif action == "delgrp":
            g = ui.pick("Grupo del que quitarlo", [x for x in u.groups if x != u.primary_group] or ["(ninguno)"])
            result(users.remove_from_group(name, g))
        elif action == "primary":
            result(users.modify(name, primary_group=ui.ask("Nuevo grupo principal", u.primary_group)))
        elif action == "uid":
            ui.warn("Cambiar el UID no actualiza los archivos fuera del home; se hará un chown de los que pertenecían al UID antiguo si lo confirmas.")
            new = ui.ask_int("Nuevo UID", u.uid + 1, 0)
            old = u.uid
            result(users.modify(name, uid=new))
            if ui.confirm("¿Reasignar los archivos del UID antiguo en /home?", True):
                from .core import run
                run(["find", "/home", "-xdev", "-uid", str(old), "-exec", "chown", "-h", str(new), "{}", "+"], mutating=True, timeout=900)
                ui.ok("Archivos reasignados.")
        elif action == "home":
            new = ui.ask("Nueva carpeta personal (ruta absoluta)", u.home)
            result(users.modify(name, home=new, move_home=ui.confirm("¿Mover los archivos a la nueva ruta?", True)))
        elif action == "expire":
            d = ui.ask("Fecha de caducidad AAAA-MM-DD (vacío = nunca caduca)", allow_empty=True, default="")
            result(users.modify(name, expire=d))
        elif action == "aging":
            ui.info("Política de contraseña (vacío = no cambiar).")
            def n(prompt):
                v = ui.ask(prompt, allow_empty=True, default="")
                return int(v) if v.lstrip("-").isdigit() else None
            result(users.set_aging(name, max_days=n("Días máximos de validez (99999 = nunca)"), min_days=n("Días mínimos entre cambios"),
                                   warn_days=n("Días de aviso antes de caducar"), inactive_days=n("Días de gracia tras caducar (-1 = ilimitado)")))
            ui.hint(users.aging_report(name))
    while True:
        k = ui.menu("Modificar usuario", [("shell", "Cambiar shell", ""), ("comment", "Cambiar nombre completo", ""), ("rename", "Renombrar login", "y su home/grupo"),
                                          ("addgrp", "Añadir a grupos", ""), ("delgrp", "Quitar de un grupo", ""), ("primary", "Cambiar grupo principal", ""),
                                          ("uid", "Cambiar UID", ""), ("home", "Cambiar carpeta personal", ""), ("expire", "Fecha de caducidad de la cuenta", ""),
                                          ("aging", "Política de caducidad de contraseña", "chage")])
        if k == "0":
            return
        go(k)
        ui.pause()


def password_menu() -> None:
    @guarded
    def go(action: str) -> None:
        if action == "gen":
            n = ui.ask_int("Longitud", 16, 8, 128)
            sym = ui.confirm("¿Incluir símbolos?", True)
            for _ in range(5):
                p = users.generate_password(n, sym)
                print(f"    {ui.c(p, 'bold', 'yellow')}   {ui.c(users.password_strength(p)[1], 'gray')}")
            print(f"    frase: {ui.c(users.generate_passphrase(), 'bold', 'yellow')}")
            return
        if action == "test":
            p = ui.ask_secret("Contraseña a evaluar (no se guarda)")
            sc, label, tips = users.password_strength(p)
            print(f"    {ui.bar(sc, 30, 55, 75, False)}  {label} ({sc}/100)")
            for t in tips:
                ui.hint("• " + t)
            return
        if action == "policy":
            txt = core.read_file("/etc/login.defs")
            for key in ("PASS_MAX_DAYS", "PASS_MIN_DAYS", "PASS_WARN_AGE", "PASS_MIN_LEN", "UMASK", "ENCRYPT_METHOD", "UID_MIN", "UID_MAX"):
                import re
                m = re.search(rf"^\s*{key}\s+(\S+)", txt, re.M)
                ui.kv([(key, m.group(1) if m else "(no definido)")], 18)
            pw = core.read_file("/etc/security/pwquality.conf")
            ui.info("pwquality " + ("configurado" if pw.strip() else "no encontrado (sin reglas de complejidad PAM)"))
            return
        name = pick_user(include_system=True)
        if action == "set":
            p = ui.ask_secret("Nueva contraseña")
            if p != ui.ask_secret("Repite"):
                raise AdminError("No coinciden.")
            result(users.set_password(name, p) or f"Contraseña de '{name}' cambiada")
        elif action == "reset":
            p = users.generate_password()
            users.set_password(name, p)
            result(f"Contraseña de '{name}' restablecida")
            show_password_box(name, p)
            if ui.confirm("¿Obligar a cambiarla al entrar?", True):
                result(users.force_password_change(name))
        elif action == "force":
            result(users.force_password_change(name))
    while True:
        k = ui.menu("Contraseñas", [("set", "Establecer contraseña a un usuario", ""), ("reset", "Restablecer con una aleatoria", "y mostrarla"),
                                    ("force", "Forzar cambio en el próximo acceso", ""), ("gen", "Generador de contraseñas", "aleatorias y frases"),
                                    ("test", "Medidor de fortaleza", ""), ("policy", "Ver política del sistema", "login.defs / pwquality")])
        if k == "0":
            return
        go(k)
        ui.pause()


def sudo_menu() -> None:
    @guarded
    def go(action: str) -> None:
        if action == "list":
            ag = distro.current().admin_group
            admins = [u for u in users.list_users() if ag in u.groups]
            ui.info(f"Grupo de administradores en esta distro: '{ag}'")
            users_table(admins, show_groups=False)
            ui.header("Reglas extra en sudoers")
            for f, r in users.list_sudo_rules():
                print(f"  {ui.c(os.path.basename(f), 'cyan')}: {r}")
            return
        name = pick_user()
        if action == "grant":
            result(users.grant_sudo(name))
        elif action == "revoke":
            result(users.revoke_sudo(name))
        elif action == "nopw":
            ui.warn("Sudo sin contraseña es cómodo pero peligroso.")
            if ui.confirm("¿Activar (s) o desactivar (n) sudo sin contraseña?", False):
                result(users.set_sudo_nopasswd(name, True))
            else:
                result(users.set_sudo_nopasswd(name, False))
    while True:
        k = ui.menu("Administradores (sudo)", [("list", "Ver administradores y reglas", ""), ("grant", "Dar permisos de administrador", ""),
                                               ("revoke", "Quitar permisos de administrador", ""), ("nopw", "Sudo sin contraseña (NOPASSWD)", "con validación visudo")])
        if k == "0":
            return
        go(k)
        ui.pause()


def ssh_menu() -> None:
    @guarded
    def go(action: str) -> None:
        name = pick_user()
        if action == "add":
            result(users.add_ssh_key(name, ui.ask("Pega la clave pública (ssh-ed25519 AAAA...)")))
        elif action == "gen":
            priv, pub = users.generate_ssh_key(name)
            result(f"Par de claves creado: {priv}")
            ui.box("Clave pública instalada", [pub[:90] + ("…" if len(pub) > 90 else "")])
            ui.warn("Entrega la clave PRIVADA al usuario por un canal seguro y bórrala del servidor si no la necesita.")
        elif action == "list":
            keys = users.list_ssh_keys(name)
            for k in keys:
                print("  " + ui.truncate(k, ui.term_width() - 6))
            if not keys:
                ui.info("Sin claves autorizadas.")
    while True:
        k = ui.menu("Claves SSH", [("add", "Añadir clave pública a un usuario", ""), ("gen", "Generar un par de claves nuevo", "ed25519"), ("list", "Listar claves autorizadas", "")])
        if k == "0":
            return
        go(k)
        ui.pause()


@guarded
def sessions() -> None:
    ui.header("Sesiones abiertas")
    rows = core.run(["who", "-u"]).lines()
    for r in rows:
        print("  " + r)
    if not rows:
        ui.info("Nadie conectado (aparte de este programa).")
    ui.header("Procesos por usuario")
    from . import system
    ui.table(["Usuario", "Procesos"], [[u, n] for u, n in system.process_count_by_user()[:15]], aligns="<>")
    if ui.confirm("¿Quieres cerrar los procesos de algún usuario?", False):
        n = pick_user()
        if ui.confirm(f"Terminar TODOS los procesos de {n}.", critical=True):
            ui.ok(f"{users.kill_user_processes(n)} procesos terminados.")


@guarded
def search() -> None:
    t = ui.ask("Texto a buscar (nombre, comentario, home, shell)")
    res = users.search_users(t)
    users_table(res)


# =============================================================== GRUPOS
def menu_groups() -> None:
    @guarded
    def go(k: str) -> None:
        if k == "list":
            gl = users.list_groups(include_system=ui.confirm("¿Incluir grupos de sistema?", False))
            ui.table(["Grupo", "GID", "Miembros", "Principal de"], [[g.name, g.gid, ", ".join(g.members) or "-", ", ".join(g.primary_of) or "-"] for g in gl])
        elif k == "new":
            name = ui.ask("Nombre del grupo", validate=users.validate_username)
            gid = ui.ask("GID (vacío = automático)", allow_empty=True, default="")
            result(users.create_group(name, int(gid) if gid.isdigit() else None))
        elif k == "del":
            g = pick_group()
            if ui.confirm(f"¿Eliminar el grupo '{g}'?", False):
                result(users.delete_group(g))
        elif k == "rename":
            g = pick_group()
            result(users.rename_group(g, ui.ask("Nuevo nombre", validate=users.validate_username)))
        elif k == "add":
            g = pick_group()
            for n in pick_user("Usuario(s) a añadir", multi=True):
                result(users.add_to_groups(n, [g]))
        elif k == "remove":
            g = pick_group()
            members = [m for m in next(x for x in users.list_groups() if x.name == g).members]
            if not members:
                ui.info("El grupo no tiene miembros secundarios."); return
            for n in ui.pick("Miembro(s) a quitar", members, multi=True):
                result(users.remove_from_group(n, g))
        elif k == "gid":
            result(users.set_group_gid(pick_group(), ui.ask_int("Nuevo GID", None, 0)))
    while True:
        k = ui.menu(f"{ui.sym('group')} GRUPOS", [("list", "Ver grupos", ""), ("new", "Crear grupo", ""), ("del", "Eliminar grupo", ""),
                                                  ("rename", "Renombrar grupo", ""), ("add", "Añadir usuarios a un grupo", ""),
                                                  ("remove", "Quitar usuarios de un grupo", ""), ("gid", "Cambiar GID", "")])
        if k == "0":
            return
        go(k)
        ui.pause()


# ============================================================ IMPORTACIÓN
def menu_bulk() -> None:
    while True:
        k = ui.menu(f"{ui.sym('box')} IMPORTACIÓN / ACCIONES MASIVAS", [
            ("tpl", "1. Generar plantilla CSV", "con instrucciones de qué es obligatorio y opcional"),
            ("imp", "2. Importar usuarios desde CSV", "valida, muestra vista previa y crea todos"),
            ("act", "Acciones masivas desde una lista", "bloquear / desbloquear / eliminar / resetear claves"),
            ("exp", "Exportar usuarios actuales a CSV", "para copia o migración"),
        ], subtitle="Crea cientos de usuarios de una vez")
        if k == "0":
            return
        {"tpl": bulk_template, "imp": bulk_import, "act": bulk_actions, "exp": bulk_export}[k]()
        ui.pause()


@guarded
def bulk_template() -> None:
    ui.header("Plantilla CSV")
    path = ask_path("¿Dónde guardar la plantilla?", os.path.expanduser("~/plantilla_usuarios.csv"), must_exist=False)
    delim = ui.choose("Separador", [(",", "Coma (,) - estándar"), (";", "Punto y coma (;) - Excel en español")])
    lab.write_template(path, delimiter=delim)
    ui.ok(f"Plantilla creada: {path}")
    ui.box("Columnas", [f"{ui.c('★' if r else ' ', 'yellow')} {n:<16} {'(obligatoria)' if r else '(opcional)  '} {e}" for n, r, _x, e in lab.CSV_COLUMNS], "cyan")
    ui.hint("Ábrela con LibreOffice/Excel, borra los ejemplos y rellena una fila por usuario. Después usa 'Importar'.")


@guarded
def bulk_import() -> None:
    ui.header("Importar usuarios desde CSV")
    path = ask_path("Ruta del fichero CSV", kind="file")
    specs, errs = lab.parse_csv(path)
    ui.info(f"{len(specs)} usuarios válidos · {len([e for e in errs if e[1] != '(cabecera)'])} con errores")
    for line, name, msgs in errs:
        for m in msgs:
            (ui.warn if name == "(cabecera)" else ui.bad)(f"línea {line} {name}: {m}")
    if not specs:
        raise AdminError("No hay ningún usuario válido que importar.")
    ui.table(["Usuario", "Nombre", "Grupo", "Extras", "Sudo", "Clave"],
             [[s.name, s.full_name, s.primary_group or "-", ",".join(s.groups) or "-", "sí" if s.sudo else "no",
               "dada" if s.password else "aleatoria"] for s in specs[:25]])
    if len(specs) > 25:
        ui.hint(f"... y {len(specs) - 25} más.")
    if errs and not ui.confirm("Hay filas con errores que se omitirán. ¿Continuar con las válidas?", False):
        raise ui.Cancel()
    if not ui.confirm(f"¿Crear {len(specs)} usuarios ahora?", True):
        raise ui.Cancel()
    out = os.path.splitext(path)[0] + "_resultado.csv"
    results = lab.bulk_create(specs, progress=ui.progress, results_path=out)
    okc = sum(r["estado"] in ("OK", "SIMULADO") for r in results)
    ui.header("Resultado")
    ui.ok(f"{okc} creados · {len(results) - okc} con error")
    for r in results:
        if r["estado"] == "ERROR":
            ui.bad(f"{r['usuario']}: {r['aviso']}")
    ui.ok(f"Informe con contraseñas generadas: {out} (permisos 600; bórralo tras repartirlas)")


@guarded
def bulk_actions() -> None:
    ui.header("Acciones masivas")
    src = ui.choose("¿De dónde salen los usuarios?", [("file", "De un fichero (uno por línea o CSV)"), ("pick", "Eligiéndolos de la lista"), ("lab", "Todos los de laboratorio (LAB)")])
    if src == "file":
        names = lab.read_name_list(ask_path("Fichero", kind="file"))
    elif src == "lab":
        names = [u.name for u in lab.lab_users()]
    else:
        names = pick_user("Usuarios", multi=True)
    names = [n for n in names if users.user_exists(n)] if not State.dry_run else names
    if not names:
        raise AdminError("No hay usuarios existentes en esa lista.")
    ui.info(f"{len(names)} usuarios: {', '.join(names[:10])}{'...' if len(names) > 10 else ''}")
    act = ui.choose("Acción", [("lock", "Bloquear"), ("unlock", "Desbloquear"), ("force_change", "Forzar cambio de contraseña"),
                               ("reset_password", "Resetear contraseña (aleatoria)"), ("delete", "ELIMINAR (con su home)")])
    kw = {}
    if act == "delete":
        if not ui.confirm(f"Se eliminarán {len(names)} usuarios.", critical=True, word="ELIMINAR"):
            raise ui.Cancel()
    elif not ui.confirm(f"¿Aplicar '{act}' a {len(names)} usuarios?", True):
        raise ui.Cancel()
    res = lab.bulk_apply(act, names, progress=ui.progress, **kw)
    okc = sum(r["estado"] == "OK" for r in res)
    ui.ok(f"{okc} correctos · {len(res) - okc} con error")
    for r in res:
        if r["estado"] == "ERROR":
            ui.bad(f"{r['usuario']}: {r['detalle']}")
    if act == "reset_password":
        out = ask_path("Guardar nuevas contraseñas en", os.path.expanduser("~/claves_nuevas.csv"), must_exist=False)
        lab.write_results([{"usuario": r["usuario"], "estado": r["estado"], "contrasena": r["detalle"].replace("nueva contraseña: ", ""), "uid": "", "home": "", "aviso": ""} for r in res], out)
        ui.ok(f"Guardado en {out} (600)")


@guarded
def bulk_export() -> None:
    from . import reports
    path = ask_path("Fichero de salida", os.path.expanduser("~/usuarios_exportados.csv"), must_exist=False)
    reports.to_users_csv({"usuarios": [dict(nombre=u.name, uid=u.uid, gid=u.gid, grupo_principal=u.primary_group, comentario=u.comment, home=u.home,
                                            shell=u.shell, estado=u.status, sudo=distro.current().admin_group in u.groups, grupos=u.groups,
                                            expira=u.expire_date, ultimo_acceso=users.last_logins().get(u.name, "nunca"))
                                       for u in users.list_users(include_system=ui.confirm("¿Incluir cuentas del sistema?", False))]}, path)
    ui.ok(f"Exportado a {path}")
