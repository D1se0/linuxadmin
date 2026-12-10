"""Menús de sistema, seguridad, informes, copias, laboratorio y asistentes guiados."""
from __future__ import annotations

import os

from . import backup, core, disk, distro, lab, perms, reports, search, security, system, ui, users
from .core import AdminError, human_size
from .tui_common import (ask_path, ask_username, guarded, pick_user, result, show_password_box, status_colored)


# ================================================================ SISTEMA
def menu_system() -> None:
    while True:
        k = ui.menu(f"{ui.sym('gear')} SISTEMA", [
            ("info", "Información general", "CPU, memoria, kernel, uptime..."),
            ("proc", "Procesos", "los que más consumen; terminar uno"),
            ("svc", "Servicios", "ver, iniciar, parar, habilitar (systemd)"),
            ("net", "Red y puertos abiertos", "quién escucha en qué puerto"),
            ("login", "Accesos al sistema", "sesiones, últimos accesos, intentos fallidos"),
            ("cron", "Tareas programadas", "cron y timers"),
            ("pkg", "Paquetes y actualizaciones", "agnóstico de distro"),
            ("logs", "Errores recientes del sistema", "journal"),
            ("host", "Nombre del equipo y hora", ""),
        ])
        if k == "0":
            return
        {"info": sys_info, "proc": processes, "svc": services, "net": network, "login": logins, "cron": cron, "pkg": packages,
         "logs": logs, "host": hostname}[k]()
        ui.pause()


@guarded
def sys_info() -> None:
    i = system.system_info()
    ui.header("Información del sistema")
    ui.kv([("Equipo", ui.c(i["hostname"], "bold")), ("Distribución", i["distro"] + f"  (familia {i['family']})"), ("Kernel", f"{i['kernel']} {i['arch']}"),
           ("CPU", f"{i['cores']} núcleos · {i['cpu']}"), ("Virtualización", i["virt"]), ("Encendido desde hace", system.fmt_uptime(i["uptime"])),
           ("Carga (1/5/15 min)", " / ".join(f"{x:.2f}" for x in i["load"])), ("Gestor de paquetes", i["pkg_manager"] or "?"), ("Init", i["init"])])
    print(f"\n  Memoria  {ui.bar(100 * i['mem_used'] / max(1, i['mem_total']), 30)}  {human_size(i['mem_used'])} / {human_size(i['mem_total'])}")
    if i["swap_total"]:
        print(f"  Swap     {ui.bar(100 * i['swap_used'] / i['swap_total'], 30)}  {human_size(i['swap_used'])} / {human_size(i['swap_total'])}")
    print(f"  Carga    {ui.bar(100 * i['load'][0] / max(1, i['cores']), 30, 70, 100)}  ({i['load'][0]:.2f} sobre {i['cores']} núcleos)")
    m = system.security_modules()
    ui.header("Defensas")
    ui.kv([("SELinux", m["selinux"]), ("AppArmor", m["apparmor"]), ("Firewall", m["firewall"])])


@guarded
def processes() -> None:
    sort = ui.choose("Ordenar por", [("cpu", "Consumo de CPU"), ("mem", "Consumo de memoria")])
    ps = system.top_processes(15, sort)
    ui.table(["PID", "Usuario", "CPU%", "MEM%", "Memoria", "Tiempo", "Comando"], [[p["pid"], p["user"], p["cpu"], p["mem"], human_size(p["rss"]), p["time"], p["cmd"]] for p in ps], aligns="><>>>><")
    if ui.confirm("¿Terminar algún proceso?", False):
        pid = ui.ask_int("PID", None, 2)
        sig = ui.choose("Cómo", [("TERM", "Amable (TERM): le pide cerrarse"), ("KILL", "A la fuerza (KILL)"), ("STOP", "Pausar (STOP)"), ("CONT", "Reanudar (CONT)")])
        result(system.kill_process(pid, sig))


@guarded
def services() -> None:
    if not distro.current().has_systemd:
        ui.warn("Este sistema no usa systemd; esta sección no está disponible."); return
    flt = ui.choose("Mostrar", [("failed", "Con fallos"), ("running", "En ejecución"), ("all", "Todos")])
    svc = system.list_services(None if flt == "all" else flt)
    ui.table(["Servicio", "Estado", "Sub", "Descripción"], [[s["name"], s["active"], s["sub"], s["desc"]] for s in svc[:60]])
    if len(svc) > 60:
        ui.hint(f"... {len(svc)} en total. Filtra con 'Con fallos' o 'En ejecución'.")
    if svc and ui.confirm("¿Gestionar un servicio?", False):
        name = ui.pick("Servicio", [s["name"] for s in svc])
        act = ui.choose("Acción", [("status", "Ver estado"), ("start", "Iniciar"), ("stop", "Parar"), ("restart", "Reiniciar"), ("enable", "Activar en el arranque"), ("disable", "Desactivar del arranque")])
        out = system.service_action(name, act)
        print(out) if act == "status" else result(out)


@guarded
def network() -> None:
    n = system.network_summary()
    ui.header("Interfaces")
    for l in n["interfaces"]:
        print("  " + l)
    ui.kv([("Puerta de enlace", n["gateway"] or "-"), ("DNS", ", ".join(n["dns"]) or "-")])
    ui.header("Puertos en escucha")
    ports = system.listening_ports()
    ui.table(["Proto", "Dirección", "Puerto", "Proceso", "Alcance"], [[p["proto"], p["addr"], p["port"], p["proc"], ui.c("PÚBLICO", "yellow", "bold") if p["public"] else "local"] for p in ports])


@guarded
def logins() -> None:
    ui.header("Sesiones actuales")
    for l in system.current_sessions() or ["(ninguna)"]:
        print("  " + l)
    ui.header("Últimos accesos")
    for l in system.last_logins_list(12):
        print("  " + l)
    ui.header("Intentos fallidos (7 días)")
    f = system.failed_logins_summary()
    if not f["total"]:
        ui.ok("Ninguno registrado.")
    else:
        ui.warn(f"{f['total']} intentos fallidos")
        ui.table(["IP origen", "Intentos"], [[a, b] for a, b in f["ips"]], aligns="<>")
        ui.table(["Usuario probado", "Intentos"], [[a, b] for a, b in f["users"]], aligns="<>")


@guarded
def cron() -> None:
    ui.header("Cron")
    rows = system.cron_entries()
    ui.table(["Usuario", "Tarea"], [[u, t] for u, t in rows]) if rows else ui.info("Sin tareas cron.")
    ui.header("Timers de systemd")
    for l in system.timers():
        print("  " + ui.truncate(l, ui.term_width() - 4))


@guarded
def packages() -> None:
    d = distro.current()
    ui.info(f"Gestor detectado: {d.pkg_manager or 'ninguno'} (familia {d.family})")
    k = ui.choose("Acción", [("list", "Ver actualizaciones pendientes"), ("search", "Buscar paquete"), ("install", "Instalar"), ("remove", "Desinstalar"),
                             ("update", "Actualizar lista de paquetes"), ("upgrade", "Actualizar el sistema")])
    if k == "list":
        up = system.pending_updates()
        ui.info(f"{len(up)} actualizaciones pendientes")
        for l in up[:30]:
            print("   " + l)
    elif k == "search":
        for l in system.search_package(ui.ask("Término")):
            print("   " + l)
    elif k in ("install", "remove"):
        pk = ui.ask("Paquete(s) separados por espacio").split()
        if ui.confirm(f"¿{k} {' '.join(pk)}?", True):
            result(system.package_action(k, pk))
    else:
        if ui.confirm(f"¿Ejecutar '{k}'? Puede tardar.", True):
            result(system.package_action(k, []))


@guarded
def logs() -> None:
    ui.header("Errores recientes")
    ui.pager([ui.truncate(l, ui.term_width() - 2) for l in system.recent_log_errors(40)] or ["(sin errores)"])


@guarded
def hostname() -> None:
    for l in system.time_info():
        print("  " + l)
    if ui.confirm("¿Cambiar el nombre del equipo?", False):
        result(system.set_hostname(ui.ask("Nuevo nombre")))


# ============================================================== SEGURIDAD
SEV_COL = {"critico": ("red", "CRÍTICO"), "alto": ("red", "ALTO"), "medio": ("yellow", "MEDIO"), "bajo": ("cyan", "BAJO"), "info": ("gray", "INFO")}


def print_findings(fs: list[security.Finding]) -> None:
    pts, grade = security.score(fs)
    col = "green" if pts >= 75 else "yellow" if pts >= 50 else "red"
    ui.box("Resultado de la auditoría", [f"Puntuación de seguridad: {ui.c(f'{pts}/100', col, 'bold')}   Nota: {ui.c(grade, col, 'bold')}",
                                         ui.bar(pts, 40, 0, 0, False)] + [f"{SEV_COL[s][1]:<8} {sum(1 for f in fs if f.sev == s)}" for s in security.SEV_ORDER if any(f.sev == s for f in fs)], col)
    for f in fs:
        c, label = SEV_COL[f.sev]
        print(f"\n  {ui.c(f' {label} ', c, 'bold')} {ui.c(f.title, 'bold')}\n     {f.detail}" + (f"\n     {ui.c('→ ' + f.advice, 'green')}" if f.advice else ""))
        for it in f.items[:6]:
            print(f"       {ui.sym('bullet')} {it}")
        if len(f.items) > 6:
            ui.hint(f"... y {len(f.items) - 6} más")


@guarded
def menu_security() -> None:
    ui.header("Auditoría de seguridad")
    deep = ui.confirm("¿Auditoría completa? (más lenta: SUID, logs, /etc)", True)
    ui.info("Analizando el sistema...")
    fs = security.audit(quick=not deep)
    print_findings(fs)
    fixable = sorted({f.fix_key for f in fs if f.fix_key})
    if fixable and core.is_root():
        for key in fixable:
            f = next(x for x in fs if x.fix_key == key)
            if ui.confirm(f"¿Corregir automáticamente «{f.title}»?", False):
                for d in security.apply_fix(key, fs):
                    ui.ok(d)
    if ui.confirm("¿Guardar este análisis como informe HTML?", False):
        ui.ok(reports.generate(["html"], deep=deep)[0])


# ================================================================ INFORMES
@guarded
def menu_reports() -> None:
    ui.header("Informes")
    ui.info("Genera un informe completo: sistema, usuarios, discos, seguridad, puertos y espacio recuperable.")
    fmts = ui.pick("Formatos (ej: 1,2)", ["html", "md", "json", "txt", "csv"], labels=["HTML  (bonito, para abrir en el navegador)", "Markdown", "JSON  (para otros programas)", "Texto plano", "CSV de usuarios (Excel)"], multi=True)
    out = ask_path("Carpeta de destino", reports.default_dir(), must_exist=False)
    ui.info("Recopilando datos...")
    for p in reports.generate(list(fmts), out):
        ui.ok(p)
    ui.hint("El informe HTML se abre con cualquier navegador.")


# =========================================================== COPIAS / UNDO
def menu_backup() -> None:
    @guarded
    def go(k: str) -> None:
        if k == "list":
            snaps = backup.list_snapshots()
            ui.table(["Fecha", "Motivo", "Tamaño", "Fichero"], [[s["when"].strftime("%Y-%m-%d %H:%M:%S"), s["label"], human_size(s["size"]), s["name"]] for s in snaps[:40]]) if snaps else ui.info("Aún no hay copias.")
            ui.hint(f"Carpeta: {backup.backup_dir()}")
        elif k == "new":
            p = backup.snapshot(ui.ask("Motivo/nota", "manual"))
            result(f"Copia creada: {p}")
        elif k == "restore":
            snaps = backup.list_snapshots()
            if not snaps:
                ui.info("No hay copias."); return
            s = ui.pick("Copia a restaurar", [x["file"] for x in snaps[:40]], labels=[f"{x['when']:%Y-%m-%d %H:%M:%S}  {x['label']}" for x in snaps[:40]])
            ui.warn("Restaurar sustituye /etc/passwd, shadow, group y gshadow por los de esa copia.")
            ui.warn("Los usuarios creados DESPUÉS de la copia desaparecerán de la lista (sus carpetas siguen en disco).")
            which = ui.choose("¿Qué restaurar?", [("acc", "Solo cuentas (passwd, shadow, group, gshadow)"), ("one", "Elegir ficheros")])
            only = backup.ACCOUNT_FILES[:4] if which == "acc" else ui.pick("Ficheros", [c[4:] for c in backup.snapshot_contents(s)], multi=True)
            if ui.confirm("Se hará antes una copia de seguridad del estado actual.", critical=True, word="RESTAURAR"):
                result("Restaurado: " + ", ".join(backup.restore(s, list(only))))
        elif k == "show":
            snaps = backup.list_snapshots()
            if snaps:
                s = ui.pick("Copia", [x["file"] for x in snaps[:40]], labels=[f"{x['when']:%Y-%m-%d %H:%M:%S}  {x['label']}" for x in snaps[:40]])
                for c in backup.snapshot_contents(s):
                    print("   " + c)
        elif k == "log":
            lines = core.read_file(core.log_path()).splitlines()[-40:]
            ui.pager(lines or ["(vacío)"])
    while True:
        k = ui.menu(f"{ui.sym('undo')} COPIAS DE SEGURIDAD Y DESHACER", [("list", "Ver copias", "se crean solas antes de cada cambio"), ("new", "Crear copia ahora", ""),
                                                                     ("restore", "Restaurar / deshacer", "vuelve a un estado anterior"), ("show", "Ver contenido de una copia", ""),
                                                                     ("log", "Registro de acciones (log)", "qué se ha hecho y cuándo")])
        if k == "0":
            return
        go(k)
        ui.pause()


# =============================================================== LABORATORIO
def menu_lab() -> None:
    @guarded
    def go(k: str) -> None:
        if k == "users":
            n = ui.ask_int("¿Cuántos usuarios aleatorios?", 10, 1, 2000)
            prefix = ui.ask("Prefijo de login", "lab_", validate=lambda s: users.validate_username(s + "x"))
            style = ui.choose("Estilo de nombre", [("nombre.apellido", "nombre_apellido"), ("inicial", "inicial+apellido"), ("numerado", "numerado (user001...)")])
            groups = [g for g in ui.ask("Grupos a repartir (coma, vacío = ninguno)", allow_empty=True, default="").replace(" ", "").split(",") if g]
            sudo = ui.ask_int("% que serán administradores", 0, 0, 100)
            exp = ui.ask("Caducar cuentas en N días (vacío = nunca)", allow_empty=True, default="")
            specs = lab.random_specs(n, prefix, groups, sudo, style=style, expire_days=int(exp) if exp.isdigit() else None)
            ui.table(["Usuario", "Nombre", "Sudo"], [[s.name, s.full_name, "sí" if s.sudo else ""] for s in specs[:10]])
            if not ui.confirm(f"¿Crear {n} usuarios de laboratorio (marcados [LAB])?", True):
                raise ui.Cancel()
            out = os.path.expanduser("~/lab_usuarios_resultado.csv")
            res = lab.bulk_create(specs, ui.progress, out)
            ui.ok(f"{sum(r['estado'] in ('OK', 'SIMULADO') for r in res)}/{n} creados. Contraseñas en {out}")
        elif k == "csv":
            n = ui.ask_int("¿Cuántas filas?", 100, 1, 100000)
            p = ask_path("Fichero CSV a generar", os.path.expanduser("~/usuarios_aleatorios.csv"), must_exist=False)
            result("CSV generado: " + lab.generate_csv_for_import(p, n, groups=[g for g in ui.ask("Grupos (coma, opcional)", allow_empty=True, default="").split(",") if g]))
        elif k == "scen":
            keys = list(lab.SCENARIOS)
            sk = ui.pick("Escenario", keys, labels=[f"{lab.SCENARIOS[x]['title']} – {lab.SCENARIOS[x]['desc']}" for x in keys])
            if ui.confirm(f"¿Montar el escenario '{lab.SCENARIOS[sk]['title']}'?", True):
                r = lab.build_scenario(sk, progress=ui.progress)
                ui.ok(f"{sum(x['estado'] in ('OK', 'SIMULADO') for x in r['results'])} usuarios · grupos {', '.join(r['groups'])} · carpetas {', '.join(r['shared'])}")
        elif k == "files":
            d = ask_path("Carpeta donde crear el árbol de pruebas", os.path.expanduser("~/lab_ficheros"), must_exist=False)
            r = lab.random_files(d, ui.ask_int("Número de ficheros", 100, 1, 20000), float(ui.ask("Tamaño máximo (MB)", "20")))
            ui.ok(f"{r['files']} ficheros en {r['dirs']} carpetas ({human_size(r['bytes'])} aparentes, dispersos)")
            ui.hint("Ahora prueba el Buscador: grandes, antiguos, por tipo...")
        elif k == "loop":
            from . import tui_disk
            tui_disk.loop_menu()
        elif k == "clean":
            lu = lab.lab_users()
            ui.info(f"{len(lu)} usuarios de laboratorio encontrados")
            if lu and ui.confirm("Se eliminarán TODOS (con sus carpetas).", critical=True, word="LIMPIAR"):
                res = lab.clean_lab(ui.progress)
                ui.ok(f"{sum(r['estado'] == 'OK' for r in res)} eliminados")
            for key in lab.SCENARIOS:
                for m in lab.remove_scenario(key):
                    ui.info(m)
    while True:
        k = ui.menu(f"{ui.sym('flask')} LABORATORIO DE PRUEBAS", [
            ("users", "Generar usuarios aleatorios", "N usuarios de prueba directamente"),
            ("csv", "Generar un CSV de personas aleatorias", "para probar la importación"),
            ("scen", "Escenarios completos", "aula, equipo web, empresa por departamentos"),
            ("files", "Árbol de ficheros de prueba", "tamaños, fechas y tipos variados"),
            ("loop", "Disco virtual de pruebas", "loopback + formato + montaje"),
            ("clean", "LIMPIAR todo el laboratorio", "elimina usuarios LAB y escenarios"),
        ], subtitle="Todo lo creado aquí se marca como LAB para poder borrarlo después")
        if k == "0":
            return
        go(k)
        ui.pause()


# ================================================================ ASISTENTES
def menu_wizards() -> None:
    while True:
        k = ui.menu(f"{ui.sym('wand')} ASISTENTES (tareas habituales)", [
            ("onboard", "Ha llegado un nuevo empleado", "crea usuario, grupos, carpeta y clave"),
            ("offboard", "Alguien se marcha", "bloquea, copia su home, quita permisos"),
            ("cantlogin", "«No puedo iniciar sesión»", "diagnostica por qué un usuario no entra"),
            ("full", "Mi disco está lleno", "encuentra qué ocupa y libera espacio"),
            ("who", "¿Quién ha entrado en mi equipo?", "sesiones, accesos y fallos"),
            ("health", "Chequeo de salud rápido", "discos, servicios, seguridad, actualizaciones"),
        ])
        if k == "0":
            return
        {"onboard": w_onboard, "offboard": w_offboard, "cantlogin": w_cantlogin, "full": w_full, "who": w_who, "health": w_health}[k]()
        ui.pause()


@guarded
def w_onboard() -> None:
    ui.header("Nuevo empleado")
    name = ask_username("Login del nuevo usuario", must_exist=False)
    full = ui.ask("Nombre completo")
    role = ui.choose("Perfil", [("std", "Usuario estándar"), ("dev", "Desarrollador (grupo 'devs', sudo)"), ("adm", "Administrador (sudo)"), ("svc", "Cuenta de servicio (sin login)")])
    groups = ["devs"] if role == "dev" else []
    spec = users.UserSpec(name=name, full_name=full, generate_password=role != "svc", force_change=role != "svc", groups=groups, sudo=role in ("dev", "adm"),
                          shell=distro.current().nologin if role == "svc" else None, system=False)
    exp = ui.ask("¿Caduca la cuenta? Fecha AAAA-MM-DD (vacío = no)", allow_empty=True, default="")
    spec.expire_date = exp or None
    shared = ui.ask("Carpeta compartida a la que dar acceso (ruta, vacío = ninguna)", allow_empty=True, default="")
    r = users.create_user(spec)
    result(f"Usuario '{name}' creado")
    if shared and os.path.isdir(shared) and perms.acl_available():
        result(perms.set_acl(shared, "u", name, "rwx", True))
    if r.password:
        show_password_box(name, r.password)
        ui.hint("Entrégasela por un canal seguro; deberá cambiarla en su primer acceso.")


@guarded
def w_offboard() -> None:
    ui.header("Baja de usuario")
    name = pick_user()
    u = users.require_user(name)
    steps = ["Bloquear la cuenta (contraseña + expiración, impide SSH)", "Cerrar sus sesiones y procesos", "Quitar permisos de administrador",
             "Guardar copia comprimida de su carpeta personal", "Pasar sus archivos a otro usuario (opcional)", "Eliminar la cuenta (opcional)"]
    ui.box("Pasos del asistente", [f"{i}. {s}" for i, s in enumerate(steps, 1)])
    if not ui.confirm(f"¿Continuar con {name}?", True):
        raise ui.Cancel()
    result(users.lock_user(name, full=True, kill_sessions=True))
    if users.is_admin(name):
        result(users.revoke_sudo(name))
    dest = ask_path("¿Dónde guardar la copia de su home?", "/var/backups/linuxadmin/homes" if core.is_root() else os.path.expanduser("~/copias_homes"), must_exist=False)
    if os.path.isdir(u.home) and ui.confirm("¿Crear la copia ahora?", True):
        os.makedirs(dest, exist_ok=True)
        import datetime
        tarp = os.path.join(dest, f"home-{name}-{datetime.datetime.now():%Y%m%d-%H%M%S}.tar.gz")
        r = core.run(["tar", "-czf", tarp, "-C", os.path.dirname(u.home.rstrip('/')), os.path.basename(u.home.rstrip('/'))], mutating=True, root=True, timeout=3600)
        core.run(["chmod", "600", tarp], mutating=True)
        (ui.ok if r.rc in (0, 1) else ui.bad)(f"Copia en {tarp}" if r.rc in (0, 1) else r.text)
    if ui.confirm("¿Transferir la propiedad de sus archivos a otro usuario?", False):
        heir = pick_user("Nuevo propietario")
        res = core.run(["find", u.home, "-xdev", "-exec", "chown", "-h", f"{heir}", "{}", "+"], mutating=True, timeout=1800)
        ui.ok(f"Archivos de {u.home} ahora pertenecen a {heir}") if res.ok else ui.bad(res.text)
    if ui.confirm("¿Eliminar definitivamente la cuenta ahora?", False):
        result(users.delete_user(name, remove_home=ui.confirm("¿Borrar también su home?", False)))
    else:
        ui.info("La cuenta queda bloqueada; podrás eliminarla más adelante.")


@guarded
def w_cantlogin() -> None:
    from .tui_users import diagnose
    name = pick_user(include_system=True)
    u = users.require_user(name)
    ui.header(f"Diagnóstico de {name}")
    problems = diagnose(u)
    for lvl, title, why in problems:
        {"ok": ui.ok, "bad": ui.bad, "warn": ui.warn, "info": ui.info}[lvl](title)
        if why:
            ui.hint(why)
    ssh = os.path.join(u.home, ".ssh")
    if os.path.isdir(ssh):
        m = perms.stat_info(ssh)["mode"]
        if m & 0o077:
            ui.warn(f"~/.ssh tiene permisos {m:04o}: SSH rechazará las claves. Corrígelo en Permisos > Reparar ~/.ssh")
    if any(l in ("bad",) for l, _, _ in problems) and core.is_root() and ui.confirm("¿Intentar arreglarlo (desbloquear/ampliar caducidad)?", False):
        if u.locked or u.expire_day == users.LOCK_EXPIRE_DAY:
            result(users.unlock_user(name))
        if u.expired:
            result(users.modify(name, expire=""))


@guarded
def w_full() -> None:
    ui.header("Mi disco está lleno")
    fs = sorted(disk.filesystems(), key=lambda f: -f.pct)
    for f in fs:
        print(f"  {ui.pad(f.mount, 14)} {ui.bar(f.pct, 30)}  libres {human_size(f.avail)}")
    target = ask_path("¿Qué sistema de ficheros investigamos?", fs[0].mount if fs else "/", kind="dir")
    ui.info("Paso 1: carpetas que más ocupan")
    rows = [r for r in disk.dir_usage(target, 1) if r[1] != target][:8]
    for s, p in rows:
        print(f"   {ui.pad(human_size(s), 10, '>')}  {p}")
    ui.info("Paso 2: archivos individuales más grandes")
    for h in search.top_files(target, 8):
        print(f"   {ui.pad(human_size(h.size), 10, '>')}  {h.path}")
    ui.info("Paso 3: limpieza segura sugerida")
    cands = disk.cleanup_candidates()
    for i, c in enumerate(cands, 1):
        print(f"   {i}) {c.title}: {human_size(c.size)}")
    if cands and core.is_root() and ui.confirm("¿Aplicar toda la limpieza SEGURA?", False):
        for c in cands:
            if c.safe:
                try:
                    result(f"{c.title}: {disk.apply_cleanup(c.key)}")
                except AdminError as e:
                    ui.bad(str(e))


@guarded
def w_who() -> None:
    logins()
    ui.header("Cuentas con acceso reciente")
    ll = users.last_logins()
    ui.table(["Usuario", "Último acceso"], [[u.name, ll.get(u.name, "nunca")] for u in users.list_users(False)])


@guarded
def w_health() -> None:
    ui.header("Chequeo de salud")
    ui.info("Discos")
    for f in disk.filesystems():
        (ui.warn if f.pct >= 85 else ui.ok)(f"{f.mount}: {f.pct:.0f}% usado")
    fsv = system.failed_services()
    (ui.warn if fsv else ui.ok)(f"Servicios con fallo: {len(fsv)} {', '.join(fsv[:5])}")
    inf = system.system_info()
    mp = 100 * inf["mem_used"] / max(1, inf["mem_total"])
    (ui.warn if mp > 90 else ui.ok)(f"Memoria: {mp:.0f}% usada")
    (ui.warn if inf["load"][0] > inf["cores"] * 1.5 else ui.ok)(f"Carga: {inf['load'][0]:.2f} ({inf['cores']} núcleos)")
    up = system.pending_updates()
    (ui.warn if len(up) > 0 else ui.ok)(f"Actualizaciones pendientes: {len(up)}")
    fs = security.audit(quick=True)
    pts, grade = security.score(fs)
    (ui.warn if pts < 75 else ui.ok)(f"Seguridad: {pts}/100 ({grade}) · {sum(1 for f in fs if f.sev in ('critico', 'alto'))} hallazgos graves")
