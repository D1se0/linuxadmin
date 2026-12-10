"""Menús de permisos/propietarios y buscador de archivos."""
from __future__ import annotations

import datetime
import os

from . import core, perms, search, ui, users
from .core import AdminError, human_size, parse_size
from .tui_common import ask_path, guarded, pick_group, pick_user, result


# ------------------------------------------------------------- visual
def mode_grid(mode: int, numbered: bool = False) -> list[str]:
    cols = ["Leer (r)", "Escribir (w)", "Ejecutar (x)"]
    rows = ["Propietario", "Grupo", "Otros"]
    lines = [f"  {'':<12}" + "".join(f"{c:^15}" for c in cols)]
    for i, who in enumerate(rows):
        cells = ""
        for j, bit in enumerate((4, 2, 1)):
            on = bool((mode >> (6 - 3 * i)) & bit)
            mark = (ui.c(ui.sym("ok") + " SÍ", "green", "bold") if on else ui.c(ui.sym("bad") + " no", "red"))
            n = f"[{i * 3 + j + 1}] " if numbered else ""
            cells += ui.pad(f"{n}{mark}", 15, "^")
        lines.append(f"  {ui.c(f'{who:<12}', 'cyan', 'bold')}{cells}")
    return lines


def show_perm_card(path: str) -> dict:
    i = perms.stat_info(path)
    ui.header(f"Permisos de {path}")
    print(f"  {ui.c(i['symbolic'], 'bold', 'yellow')}   octal {ui.c(i['octal'], 'bold', 'yellow')}   dueño {ui.c(i['owner'], 'bold')}:{ui.c(i['group'], 'bold')}   {'carpeta' if i['is_dir'] else 'enlace' if i['is_link'] else 'archivo'}")
    print()
    for l in mode_grid(i["mode"]):
        print(l)
    print()
    for l in perms.explain_mode(i["mode"], i["is_dir"]):
        print(f"  {ui.sym('bullet')} {l}")
    for n in perms.risk_notes(i["mode"], i["is_dir"]):
        ui.warn(n)
    attrs = perms.get_attrs(path)
    if attrs and ("i" in attrs.split()[0] or "a" in attrs.split()[0]):
        ui.info(f"Atributos especiales: {attrs}")
    return i


def mode_editor(mode: int, is_dir: bool = False) -> int:
    """Editor visual: pulsa números 1-9 para activar/desactivar casillas."""
    while True:
        print()
        for l in mode_grid(mode, numbered=True):
            print(l)
        extras = [f"s=setuid({'ON' if mode & 0o4000 else 'off'})", f"g=setgid({'ON' if mode & 0o2000 else 'off'})", f"t=sticky({'ON' if mode & 0o1000 else 'off'})"]
        print(c_hint(f"\n  Resultado: {perms.mode_to_symbolic(mode, is_dir)}  ({mode:04o})    Extras: {'  '.join(extras)}"))
        raw = ui.ask("Casillas a invertir (ej: 3 5), o 'ok' para aplicar", "ok").lower()
        if raw in ("ok", "aplicar", "a", ""):
            return mode
        for tok in raw.replace(",", " ").split():
            if tok.isdigit() and 1 <= int(tok) <= 9:
                n = int(tok) - 1
                mode ^= (4, 2, 1)[n % 3] << (6 - 3 * (n // 3))
            elif tok == "s":
                mode ^= 0o4000
            elif tok == "g":
                mode ^= 0o2000
            elif tok == "t":
                mode ^= 0o1000
            elif tok.isdigit() or tok:
                try:
                    mode = perms.parse_mode(tok, mode, is_dir)
                except AdminError as e:
                    ui.bad(str(e))


def c_hint(s: str) -> str:
    return ui.c(s, "gray")


# ------------------------------------------------------------- menú
def menu_perms() -> None:
    while True:
        k = ui.menu(f"{ui.sym('lock')} PERMISOS Y PROPIETARIOS", [
            ("show", "Inspeccionar un archivo o carpeta", "tabla visual de permisos explicada"),
            ("edit", "Cambiar permisos (editor visual)", "marca casillas con números"),
            ("mode", "Cambiar permisos escribiendo el modo", "755, rwxr-xr-x, u+x,g-w..."),
            ("tpl", "Aplicar una plantilla de permisos", "privado, compartido, web, ssh..."),
            ("own", "Cambiar propietario y grupo", "chown / chgrp"),
            ("acl", "ACL: permisos para usuarios concretos", "setfacl: da acceso a UNA persona"),
            ("special", "Bits especiales (setuid, setgid, sticky)", ""),
            ("imm", "Proteger contra borrado (inmutable)", "chattr +i"),
            ("calc", "Calculadora octal ↔ simbólico y umask", "aprende cómo funciona"),
            ("audit", "Auditar permisos peligrosos en una ruta", "world-writable, setuid, huérfanos"),
            ("ssh", "Reparar permisos de ~/.ssh de un usuario", "el clásico 'Permission denied (publickey)'"),
            ("share", "Crear carpeta compartida para un grupo", "asistente: grupo + setgid + ACL"),
        ])
        if k == "0":
            return
        {"show": p_show, "edit": p_edit, "mode": p_mode, "tpl": p_template, "own": p_owner, "acl": p_acl, "special": p_special,
         "imm": p_immutable, "calc": p_calc, "audit": p_audit, "ssh": p_ssh, "share": p_share}[k]()
        ui.pause()


@guarded
def p_show() -> None:
    path = ask_path("Ruta del archivo o carpeta", os.path.expanduser("~"))
    show_perm_card(path)
    if os.path.isdir(path) and ui.confirm("¿Ver también el contenido?", False):
        rows = []
        for n in sorted(os.listdir(path))[:40]:
            try:
                i = perms.stat_info(os.path.join(path, n))
                rows.append([i["symbolic"], i["octal"], i["owner"], i["group"], human_size(i["size"]), n])
            except OSError:
                pass
        ui.table(["Permisos", "Octal", "Dueño", "Grupo", "Tamaño", "Nombre"], rows, aligns="<<<<><")
    if perms.acl_available():
        acl = [l for l in perms.get_acl(path) if not l.startswith("#")]
        if any(("user:" in l and not l.startswith("user::")) or ("group:" in l and not l.startswith("group::")) for l in acl):
            ui.header("ACL extra")
            for l in acl:
                print("  " + l)


def _recursive_options(path: str) -> tuple[bool, bool, bool]:
    if not os.path.isdir(path):
        return False, False, False
    rec = ui.confirm("¿Aplicar a TODO el contenido (recursivo)?", False)
    d_only = f_only = False
    if rec:
        which = ui.choose("¿A qué elementos?", [("all", "Archivos y carpetas"), ("dirs", "Solo carpetas"), ("files", "Solo archivos")])
        d_only, f_only = which == "dirs", which == "files"
    return rec, d_only, f_only


@guarded
def p_edit() -> None:
    path = ask_path("Ruta del archivo o carpeta")
    i = show_perm_card(path)
    new = mode_editor(i["mode"], i["is_dir"])
    if new == i["mode"]:
        ui.info("Sin cambios."); return
    rec, d_only, f_only = _recursive_options(path)
    ui.info(f"Cambio: {i['octal']} → {new:04o}  ({perms.mode_to_symbolic(new, i['is_dir'])})")
    for n in perms.risk_notes(new, i["is_dir"]):
        ui.warn(n)
    if ui.confirm("¿Aplicar?", True):
        result(perms.chmod(path, f"{new:04o}", rec, d_only, f_only))
        show_perm_card(path)


@guarded
def p_mode() -> None:
    path = ask_path("Ruta del archivo o carpeta")
    i = show_perm_card(path)
    txt = ui.ask("Nuevo modo (755 · rwxr-xr-x · u+x,g-w · a=r)", help="Octal: 4=leer 2=escribir 1=ejecutar; tres cifras: dueño, grupo, otros")
    new = perms.parse_mode(txt, i["mode"], i["is_dir"])
    ui.info(f"Quedará: {perms.mode_to_symbolic(new, i['is_dir'])} ({new:04o})")
    for l in mode_grid(new):
        print(l)
    rec, d_only, f_only = _recursive_options(path)
    if ui.confirm("¿Aplicar?", True):
        result(perms.chmod(path, txt, rec, d_only, f_only))


@guarded
def p_template() -> None:
    path = ask_path("Ruta a la que aplicar la plantilla")
    ui.header("Plantillas")
    for n, (key, name, fm, dm, expl) in enumerate(perms.TEMPLATES, 1):
        print(f"  {ui.c(str(n), 'cyan', 'bold')}) {ui.c(name, 'bold')}  {ui.c(f'ficheros {fm} · carpetas {dm}', 'yellow')}\n       {ui.c(expl, 'gray')}")
    n = ui.ask_int("Plantilla", 1, 1, len(perms.TEMPLATES))
    rec = ui.confirm("¿Aplicar recursivamente (todo el contenido)?", os.path.isdir(path))
    if ui.confirm("¿Aplicar?", True):
        result(perms.apply_template(path, perms.TEMPLATES[n - 1][0], rec))


@guarded
def p_owner() -> None:
    path = ask_path("Ruta")
    i = show_perm_card(path)
    owner = ui.ask("Nuevo propietario (vacío = no cambiar)", allow_empty=True, default="")
    group = ui.ask("Nuevo grupo (vacío = no cambiar)", allow_empty=True, default="")
    rec = ui.confirm("¿Recursivo?", False) if os.path.isdir(path) else False
    if ui.confirm("¿Aplicar?", True):
        result(perms.chown(path, owner or None, group or None, rec))


@guarded
def p_acl() -> None:
    if not perms.acl_available():
        raise AdminError("Faltan las herramientas ACL (instala el paquete 'acl').")
    path = ask_path("Ruta")
    ui.info("Las ACL permiten dar acceso a una persona o grupo concreto sin cambiar el dueño.")
    for l in perms.get_acl(path):
        print("  " + l)
    act = ui.choose("¿Qué quieres hacer?", [("add", "Dar acceso a un usuario/grupo"), ("rm", "Quitar TODAS las ACL de esta ruta")])
    if act == "rm":
        result(perms.remove_acl(path, ui.confirm("¿Recursivo?", False)))
        return
    kind = ui.choose("¿A un usuario o a un grupo?", [("u", "Usuario"), ("g", "Grupo")])
    name = pick_user() if kind == "u" else pick_group()
    p = ui.ask("Permisos (rwx, r-x, r--)", "r-x", lambda s: None if len(s) == 3 and all(c in "rwx-" for c in s) else "Formato rwx")
    default = os.path.isdir(path) and ui.confirm("¿Heredar en archivos NUEVOS (ACL por defecto)?", True)
    rec = os.path.isdir(path) and ui.confirm("¿Aplicar también a lo existente?", True)
    result(perms.set_acl(path, kind, name, p, rec, False))
    if default:
        result(perms.set_acl(path, kind, name, p, rec, True))


@guarded
def p_special() -> None:
    path = ask_path("Ruta")
    show_perm_card(path)
    ui.info("setuid: ejecuta como el dueño · setgid: hereda grupo en carpetas · sticky: solo el dueño borra (como /tmp)")
    which = ui.choose("Bit", [("g", "setgid (carpetas compartidas)"), ("t", "sticky (carpetas tipo /tmp)"), ("u", "setuid (¡peligroso!)")])
    on = ui.confirm("¿Activar? (n = desactivar)", True)
    kw = {{"g": "setgid", "t": "sticky", "u": "setuid"}[which]: on}
    if which == "u" and on and not ui.confirm("setuid da privilegios del dueño a cualquiera que ejecute el archivo.", critical=True):
        raise ui.Cancel()
    result(perms.set_special(path, **kw))


@guarded
def p_immutable() -> None:
    path = ask_path("Ruta")
    ui.info(f"Atributos actuales: {perms.get_attrs(path) or '(no disponible)'}")
    on = ui.confirm("¿Hacerlo INMUTABLE (nadie puede modificar/borrar, ni root)? (n = quitar)", True)
    result(perms.set_immutable(path, on))


@guarded
def p_calc() -> None:
    ui.header("Calculadora de permisos")
    ui.info("Escribe un modo en octal (755), simbólico (rwxr-xr-x) o 'umask 022'.")
    txt = ui.ask("Modo")
    if txt.lower().startswith("umask"):
        try:
            um = int(txt.split()[1], 8)
        except (IndexError, ValueError):
            raise AdminError("Ejemplo: umask 022")
        f, d = perms.umask_effect(um)
        ui.ok(f"Con umask {um:03o}: archivos nuevos {f}, carpetas nuevas {d}")
        return
    m = perms.parse_mode(txt)
    ui.kv([("Octal", f"{m:04o}"), ("Simbólico", perms.mode_to_symbolic(m)), ("chmod", f"chmod {m:03o} archivo")])
    for l in mode_grid(m):
        print(l)
    for l in perms.explain_mode(m):
        print(f"  {ui.sym('bullet')} {l}")
    ui.hint("Truco: r=4, w=2, x=1 → suma por cada grupo: rwx=7, r-x=5, r--=4")


@guarded
def p_audit() -> None:
    path = ask_path("Ruta a auditar", "/home")
    ui.info("Buscando... (puede tardar en rutas grandes)")
    res = perms.audit_path(path)
    total = 0
    for title, items in res.items():
        total += len(items)
        (ui.warn if items else ui.ok)(f"{title}: {len(items)}")
        for it in items[:8]:
            print(f"      {it}")
        if len(items) > 8:
            ui.hint(f"... y {len(items) - 8} más")
    if not total:
        ui.ok("Sin hallazgos.")


@guarded
def p_ssh() -> None:
    name = pick_user()
    u = users.require_user(name)
    for ch in perms.fix_ssh_dir(u.home, u.uid, u.gid):
        ui.ok(ch)


@guarded
def p_share() -> None:
    ui.header("Carpeta compartida para un grupo")
    path = ask_path("Ruta de la carpeta (se crea si no existe)", "/srv/compartido", must_exist=False)
    grp = ui.ask("Grupo que podrá colaborar (se crea si no existe)", validate=users.validate_username)
    members = ui.ask("Usuarios a añadir al grupo (coma, vacío = ninguno)", allow_empty=True, default="")
    others = ui.choose("¿Qué pueden hacer los demás usuarios?", [("none", "Nada (privada)"), ("read", "Solo leer"),]) 
    mode = "2770" if others == "none" else "2775"
    if not ui.confirm(f"Se creará {path} con grupo '{grp}' y modo {mode} (los archivos nuevos heredan el grupo).", True):
        raise ui.Cancel()
    users.ensure_group(grp) if not core.State.dry_run else None
    core.run(["mkdir", "-p", path], mutating=True)
    core.run(["chgrp", grp, path], mutating=True)
    core.run(["chmod", mode, path], mutating=True)
    for m in [x.strip() for x in members.split(",") if x.strip()]:
        try:
            users.add_to_groups(m, [grp])
        except AdminError as e:
            ui.bad(f"{m}: {e}")
    if perms.acl_available():
        core.run(["setfacl", "-d", "-m", f"g:{grp}:rwx", path], mutating=True)
    result(f"Carpeta {path} lista. Los miembros de '{grp}' deben volver a iniciar sesión para que el grupo se aplique.")


# ============================================================== BUSCADOR
def menu_search() -> None:
    while True:
        items = [(k, label, desc) for k, label, desc in search.PRESETS]
        k = ui.menu(f"{ui.sym('search')} BUSCADOR DE ARCHIVOS", items, subtitle="Usa 'find' por detrás y te enseña el comando")
        if k == "0":
            return
        run_preset(k)
        ui.pause()


def ask_size(prompt: str, default: str | None = None) -> int:
    def v(s):
        try:
            parse_size(s); return None
        except ValueError as e:
            return str(e)
    return parse_size(ui.ask(prompt, default, v, help="Ejemplos: 500K, 10M, 2G"))


def search_path(default: str = "/") -> str:
    return ask_path("¿Dónde buscar? (carpeta)", default, kind="dir")


@guarded
def run_preset(key: str) -> None:
    q = search.FindQuery()
    q.ftype = "f"
    if key == "grandes":
        q.paths = [search_path("/")]
        n = ui.ask_int("¿Cuántos mostrar?", 20, 1, 500)
        q.one_fs = ui.confirm("¿Quedarse en este disco (no entrar en otros montajes)?", True)
        if q.paths[0] == "/":
            q.exclude = ["/proc", "/sys", "/dev", "/run"]
        q.limit = 0
        hits = _run(q)
        hits.sort(key=lambda h: h.size, reverse=True)
        show_hits(hits[:n], f"Los {n} archivos más grandes", total=hits)
        return
    elif key == "gigantes":
        q.paths = [search_path("/")]
        q.min_size = ask_size("Tamaño mínimo", "500M")
    elif key == "antiguos":
        q.paths = [search_path(os.path.expanduser("~"))]
        q.older_days = ui.ask_int("Sin modificar desde hace más de (días)", 365, 1)
        q.min_size = ask_size("Tamaño mínimo (0 = cualquiera)", "0")
    elif key == "recientes":
        q.paths = [search_path(os.path.expanduser("~"))]
        hrs = ui.ask_int("Modificados en las últimas (horas)", 24, 1)
        q.newer_days = hrs / 24
    elif key == "vacios":
        q.ftype = None
        q.empty = True
        q.paths = [search_path(os.path.expanduser("~"))]
    elif key == "tipo":
        q.paths = [search_path(os.path.expanduser("~"))]
        grp = ui.choose("Tipo", [(k, f"{k}  ({' '.join(v[:4])}...)") for k, v in search.EXTENSION_GROUPS.items()] + [("custom", "Otra extensión...")])
        if grp == "custom":
            exts = ui.ask("Extensiones separadas por coma (ej: pdf,docx)")
            q.names = [f"*.{e.strip().lstrip('.*')}" for e in exts.split(",") if e.strip()]
        else:
            q.names = search.EXTENSION_GROUPS[grp]
        q.min_size = ask_size("Tamaño mínimo (0 = cualquiera)", "0")
    elif key == "nombre":
        q.ftype = None
        q.paths = [search_path(os.path.expanduser("~"))]
        q.names = [ui.ask("Nombre o patrón (usa * como comodín; no distingue mayúsculas)", help="Ej: *factura*  ·  informe_2024.*")]
    elif key == "usuario":
        q.paths = [search_path("/")]
        q.user = pick_user(include_system=True)
        q.min_size = ask_size("Tamaño mínimo (0 = cualquiera)", "0")
    elif key == "permisos":
        q.paths = [search_path("/home")]
        c = ui.choose("¿Qué buscar?", [("-0002", "Escribibles por cualquiera (world-writable)"), ("-4000", "Con SETUID"), ("-2000", "Con SETGID"),
                                       ("777", "Exactamente 777"), ("-0111", "Ejecutables por todos")])
        q.perm = c
    elif key == "huerfanos":
        q.ftype = None
        q.paths = [search_path("/")]
        q.nouser = True
    elif key == "enlaces":
        p = search_path(os.path.expanduser("~"))
        res = search.broken_symlinks(p)
        ui.info(f"{len(res)} enlaces rotos")
        for r in res[:50]:
            print("   " + r)
        if res and ui.confirm("¿Eliminarlos?", False):
            ui.ok(f"{search.delete_paths(res)} eliminados")
        return
    elif key == "duplicados":
        p = search_path(os.path.expanduser("~"))
        mn = ask_size("Ignorar archivos menores de", "1M")
        ui.info("Comparando contenido (SHA-256)...")
        groups = search.find_duplicates([p], mn)
        if not groups:
            ui.ok("No hay duplicados."); return
        wasted = sum(g[0].size * (len(g) - 1) for g in groups)
        ui.warn(f"{len(groups)} grupos de duplicados · {human_size(wasted)} recuperables")
        for g in groups[:15]:
            print(f"  {ui.c(human_size(g[0].size), 'yellow')} x{len(g)}")
            for h in g:
                print(f"      {h.path}")
        if ui.confirm("¿Mover a la papelera todas las copias menos la primera de cada grupo?", False):
            victims = [h.path for g in groups for h in g[1:]]
            dest, n = search.move_to_trash(victims)
            ui.ok(f"{n} archivos movidos a {dest}")
        return
    elif key == "contenido":
        p = search_path(os.path.expanduser("~"))
        t = ui.ask("Texto a buscar dentro de los archivos")
        inc = ui.ask("Limitar a archivos tipo (ej: *.py, vacío = todos)", allow_empty=True, default="")
        res = search.grep_content(p, t, True, inc or None)
        ui.info(f"{len(res)} coincidencias")
        for r in res[:60]:
            print("   " + ui.truncate(r, ui.term_width() - 6))
        return
    elif key == "avanzada":
        advanced(q)
        return
    hits = _run(q)
    hits.sort(key=lambda h: h.size, reverse=True)
    show_hits(hits[:100], f"{len(hits)} resultados", total=hits)


def advanced(q: search.FindQuery) -> None:
    ui.info("Deja vacío lo que no quieras filtrar.")
    q.paths = [search_path(os.path.expanduser("~"))]
    t = ui.choose("Tipo", [("f", "Archivos"), ("d", "Carpetas"), ("l", "Enlaces"), ("", "Cualquiera")])
    q.ftype = t or None
    nm = ui.ask("Nombre/patrón (ej: *.log)", allow_empty=True, default="")
    q.names = [x.strip() for x in nm.split(",") if x.strip()]
    mn = ui.ask("Tamaño mínimo (ej 10M)", allow_empty=True, default="")
    mx = ui.ask("Tamaño máximo (ej 1G)", allow_empty=True, default="")
    q.min_size = parse_size(mn) if mn else None
    q.max_size = parse_size(mx) if mx else None
    od = ui.ask("Modificado hace MÁS de N días", allow_empty=True, default="")
    nd = ui.ask("Modificado hace MENOS de N días", allow_empty=True, default="")
    q.older_days = float(od) if od else None
    q.newer_days = float(nd) if nd else None
    usr = ui.ask("Usuario propietario", allow_empty=True, default="")
    q.user = usr or None
    grp = ui.ask("Grupo propietario", allow_empty=True, default="")
    q.group = grp or None
    pm = ui.ask("Permisos (ej 644, -0002, /4000)", allow_empty=True, default="")
    q.perm = pm or None
    dep = ui.ask("Profundidad máxima (vacío = sin límite)", allow_empty=True, default="")
    q.max_depth = int(dep) if dep.isdigit() else None
    q.one_fs = ui.confirm("¿Quedarse en un solo disco?", True)
    hits = _run(q)
    sort = ui.choose("Ordenar por", [("size", "Tamaño"), ("date", "Fecha"), ("path", "Ruta")])
    hits.sort(key=(lambda h: -h.size) if sort == "size" else (lambda h: -h.mtime) if sort == "date" else (lambda h: h.path))
    show_hits(hits[:100], f"{len(hits)} resultados", total=hits)


def _run(q: search.FindQuery) -> list[search.Hit]:
    ui.hint("Comando equivalente:  " + q.display())
    ui.info("Buscando...")
    hits, err = search.execute(q, timeout=600)
    denied = err.count("Permission denied")
    if denied and not core.is_root():
        ui.warn(f"{denied} rutas sin permiso (ejecuta con sudo para ver todo).")
    return hits


def show_hits(hits: list[search.Hit], title: str, total: list[search.Hit] | None = None) -> None:
    allh = total if total is not None else hits
    ui.header(title)
    ui.table(["Tamaño", "Modificado", "Dueño", "Perm", "Ruta"], [[human_size(h.size), h.date, h.user, h.mode, h.path] for h in hits], aligns=">>><<")
    ui.info(f"Total de {len(allh)} elementos: {human_size(search.total_size(allh))}")
    if not allh:
        return
    while True:
        act = ui.choose("¿Qué hacer con los resultados?", [
            ("none", "Nada, seguir"), ("csv", "Exportar a CSV"), ("trash", "Mover a la papelera (recuperable)"),
            ("tar", "Comprimir en un .tar.gz"), ("del", "Borrar definitivamente"), ("chmod", "Cambiar permisos"), ("chown", "Cambiar propietario")])
        if act == "none":
            return
        scope = ui.choose("¿A cuáles?", [("shown", f"Los {len(hits)} mostrados"), ("all", f"Los {len(allh)} del resultado"), ("some", "Elegir por números")])
        sel = hits if scope == "shown" else allh
        if scope == "some":
            chosen = ui.pick("Elementos", [h.path for h in hits], labels=[f"{human_size(h.size):>10}  {h.path}" for h in hits], multi=True)
            sel = [h for h in hits if h.path in set(chosen)]
        paths = [h.path for h in sel]
        try:
            if act == "csv":
                ui.ok("Guardado en " + search.export_csv(sel, ask_path("Fichero CSV", os.path.expanduser("~/busqueda.csv"), must_exist=False)))
            elif act == "trash":
                if ui.confirm(f"¿Mover {len(paths)} elementos a la papelera?", False):
                    d, n = search.move_to_trash(paths)
                    ui.ok(f"{n} movidos a {d}")
            elif act == "tar":
                ui.ok("Creado " + search.compress_paths(paths, ask_path("Archivo de salida", os.path.expanduser("~/busqueda.tar.gz"), must_exist=False)))
            elif act == "del":
                if ui.confirm(f"Se borrarán {len(paths)} elementos ({human_size(search.total_size(sel))}).", critical=True, word="BORRAR"):
                    ui.ok(f"{search.delete_paths(paths)} elementos borrados")
            elif act == "chmod":
                m = ui.ask("Nuevo modo (755, u+x...)")
                for p in paths:
                    perms.chmod(p, m)
                ui.ok(f"{len(paths)} cambiados")
            elif act == "chown":
                o = ui.ask("Propietario (vacío = no cambiar)", allow_empty=True, default="")
                g = ui.ask("Grupo (vacío = no cambiar)", allow_empty=True, default="")
                for p in paths:
                    perms.chown(p, o or None, g or None)
                ui.ok(f"{len(paths)} cambiados")
        except (AdminError, ui.Cancel) as e:
            ui.bad(str(e)) if isinstance(e, AdminError) else ui.info("Cancelado")
