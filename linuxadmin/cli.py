"""Interfaz de línea de comandos: menú interactivo por defecto y subcomandos para scripts."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import APP_NAME, __version__, backup, core, disk, distro, lab, perms, reports, search, security, system, ui, users
from .core import AdminError, State, human_size, parse_size


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="linuxadmin", description=f"{APP_NAME}: administración visual de usuarios, permisos, discos y seguridad en Linux. "
                                "Sin argumentos abre el menú interactivo.")
    p.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    p.add_argument("--dry-run", action="store_true", help="simula: no modifica nada")
    p.add_argument("-y", "--yes", action="store_true", help="responde sí a las confirmaciones normales")
    p.add_argument("--no-color", action="store_true")
    p.add_argument("--no-elevate", action="store_true", help="no reiniciar con sudo (modo solo lectura)")
    p.add_argument("-v", "--verbose", action="store_true", help="muestra los comandos que se ejecutan")
    p.add_argument("--log-file")
    p.add_argument("--backup-dir")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("menu", help="menú interactivo (por defecto)")
    sub.add_parser("distros", help="distribuciones soportadas")
    sub.add_parser("info", help="información del sistema")

    u = sub.add_parser("users", help="gestión de usuarios").add_subparsers(dest="sub", required=True)
    ul = u.add_parser("list"); ul.add_argument("--all", action="store_true"); ul.add_argument("--json", action="store_true")
    us = u.add_parser("show"); us.add_argument("name")
    uc = u.add_parser("create"); uc.add_argument("name"); uc.add_argument("--password"); uc.add_argument("--generate", action="store_true")
    uc.add_argument("--full-name", default=""); uc.add_argument("--groups", default=""); uc.add_argument("--group")
    uc.add_argument("--shell"); uc.add_argument("--home"); uc.add_argument("--uid", type=int); uc.add_argument("--expire")
    uc.add_argument("--sudo", action="store_true"); uc.add_argument("--force-change", action="store_true"); uc.add_argument("--system", action="store_true")
    uc.add_argument("--ssh-key"); uc.add_argument("--max-days", type=int)
    for nm in ("lock", "unlock"):
        x = u.add_parser(nm); x.add_argument("name")
        if nm == "lock":
            x.add_argument("--kill", action="store_true"); x.add_argument("--password-only", action="store_true")
    ud = u.add_parser("delete"); ud.add_argument("name"); ud.add_argument("--remove-home", action="store_true"); ud.add_argument("--backup-dir-home")
    ud.add_argument("--force", action="store_true")
    up = u.add_parser("passwd"); up.add_argument("name"); up.add_argument("--password"); up.add_argument("--generate", action="store_true")

    b = sub.add_parser("bulk", help="importación masiva").add_subparsers(dest="sub", required=True)
    bt = b.add_parser("template"); bt.add_argument("file"); bt.add_argument("--delimiter", default=",")
    bv = b.add_parser("validate"); bv.add_argument("file")
    bi = b.add_parser("import"); bi.add_argument("file"); bi.add_argument("--results")
    ba = b.add_parser("action"); ba.add_argument("action", choices=["lock", "unlock", "delete", "force_change", "reset_password"]); ba.add_argument("file")

    f = sub.add_parser("find", help="buscar archivos con find")
    f.add_argument("path", nargs="?", default="."); f.add_argument("--name", action="append", default=[])
    f.add_argument("--type", choices=["f", "d", "l"]); f.add_argument("--min-size"); f.add_argument("--max-size")
    f.add_argument("--older", type=float, help="modificados hace más de N días"); f.add_argument("--newer", type=float, help="modificados hace menos de N días")
    f.add_argument("--user"); f.add_argument("--group"); f.add_argument("--perm"); f.add_argument("--empty", action="store_true")
    f.add_argument("--top", type=int, default=50); f.add_argument("--sort", choices=["size", "date", "path"], default="size")
    f.add_argument("--all-fs", action="store_true"); f.add_argument("--csv"); f.add_argument("--show-command", action="store_true")

    d = sub.add_parser("disk", help="discos").add_subparsers(dest="sub", required=True)
    d.add_parser("usage"); d.add_parser("devices"); d.add_parser("cleanup")
    dd = d.add_parser("dirs"); dd.add_argument("path"); dd.add_argument("--depth", type=int, default=1)

    pm = sub.add_parser("perms", help="permisos").add_subparsers(dest="sub", required=True)
    ps = pm.add_parser("show"); ps.add_argument("path")
    pst = pm.add_parser("set"); pst.add_argument("path"); pst.add_argument("mode"); pst.add_argument("-R", action="store_true")
    pc = pm.add_parser("calc"); pc.add_argument("mode")

    a = sub.add_parser("audit", help="auditoría de seguridad"); a.add_argument("--quick", action="store_true"); a.add_argument("--json", action="store_true")
    r = sub.add_parser("report", help="generar informes"); r.add_argument("--format", default="html,md,json"); r.add_argument("--out"); r.add_argument("--quick", action="store_true")

    l = sub.add_parser("lab", help="laboratorio").add_subparsers(dest="sub", required=True)
    lu = l.add_parser("users"); lu.add_argument("count", type=int); lu.add_argument("--prefix", default="lab_"); lu.add_argument("--groups", default=""); lu.add_argument("--seed", type=int)
    lc = l.add_parser("csv"); lc.add_argument("file"); lc.add_argument("count", type=int); lc.add_argument("--prefix", default="lab_"); lc.add_argument("--groups", default="")
    lf = l.add_parser("files"); lf.add_argument("dir"); lf.add_argument("count", type=int)
    l.add_parser("clean")
    ls = l.add_parser("scenario"); ls.add_argument("name", choices=list(lab.SCENARIOS)); ls.add_argument("--remove", action="store_true")

    bk = sub.add_parser("backup", help="copias").add_subparsers(dest="sub", required=True)
    bk.add_parser("create"); bk.add_parser("list")
    br = bk.add_parser("restore"); br.add_argument("file"); br.add_argument("--only", default="passwd,shadow,group,gshadow")
    return p


def need_root_for(args) -> bool:
    if args.cmd in (None, "menu"):
        return True
    if args.cmd in ("users",):
        return args.sub != "list" or True
    if args.cmd in ("bulk", "lab", "backup", "audit", "report"):
        return True
    if args.cmd == "perms":
        return args.sub == "set"
    if args.cmd in ("find", "disk"):
        return False
    return False


def maybe_elevate(args) -> None:
    if core.is_root() or args.no_elevate or os.environ.get("LINUXADMIN_NO_ELEVATE") or args.dry_run:
        return
    if not core.have("sudo"):
        return
    if args.cmd in (None, "menu"):
        if not sys.stdin.isatty():
            return
        print("Esta herramienta necesita permisos de administrador para modificar el sistema y leer /etc/shadow.")
        ans = input("¿Reiniciar con sudo ahora? [S/n]: ").strip().lower()
        if ans in ("", "s", "si", "sí", "y", "yes"):
            core.sudo_reexec()
    elif need_root_for(args):
        core.sudo_reexec()


GLOBAL_FLAGS = {"--dry-run", "-y", "--yes", "--no-color", "--no-elevate", "-v", "--verbose"}
GLOBAL_VALUE_FLAGS = {"--log-file", "--backup-dir"}


def hoist_globals(argv: list[str]) -> list[str]:
    """Permite escribir los flags globales en cualquier posición (p. ej. 'users delete x -y')."""
    front, rest, i = [], [], 0
    while i < len(argv):
        a = argv[i]
        if a in GLOBAL_FLAGS:
            front.append(a)
        elif a in GLOBAL_VALUE_FLAGS and i + 1 < len(argv):
            front += [a, argv[i + 1]]
            i += 1
        elif a.split("=")[0] in GLOBAL_VALUE_FLAGS and "=" in a:
            front.append(a)
        else:
            rest.append(a)
        i += 1
    return front + rest


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(hoist_globals(sys.argv[1:] if argv is None else list(argv)))
    State.dry_run, State.assume_yes, State.verbose = args.dry_run, args.yes, args.verbose
    State.log_file, State.backup_dir = args.log_file, args.backup_dir
    if args.no_color:
        ui.Cfg.color = False
    maybe_elevate(args)
    try:
        return dispatch(args)
    except AdminError as e:
        ui.bad(str(e))
        return 1
    except ui.Cancel:
        ui.info("Cancelado.")
        return 130
    except (ui.Quit, ui.Abort):
        print()
        ui.info("Hasta pronto.")
        return 0
    except KeyboardInterrupt:
        print()
        return 130
    except BrokenPipeError:
        return 0


def dispatch(a) -> int:
    c = a.cmd
    if c in (None, "menu"):
        from .tui_main import main_menu
        main_menu()
        return 0
    if c == "distros":
        from .tui_main import show_distros
        show_distros(); return 0
    if c == "info":
        from .tui_system import sys_info
        sys_info(); return 0
    if c == "users":
        return cmd_users(a)
    if c == "bulk":
        return cmd_bulk(a)
    if c == "find":
        return cmd_find(a)
    if c == "disk":
        return cmd_disk(a)
    if c == "perms":
        return cmd_perms(a)
    if c == "audit":
        fs = security.audit(quick=a.quick)
        if a.json:
            print(json.dumps([f.__dict__ for f in fs], indent=2, ensure_ascii=False))
        else:
            from .tui_system import print_findings
            print_findings(fs)
        return 0 if not any(f.sev in ("critico", "alto") for f in fs) else 2
    if c == "report":
        for pth in reports.generate([x.strip() for x in a.format.split(",")], a.out, deep=not a.quick):
            ui.ok(pth)
        return 0
    if c == "lab":
        return cmd_lab(a)
    if c == "backup":
        return cmd_backup(a)
    return 1


def cmd_users(a) -> int:
    s = a.sub
    if s == "list":
        ul = users.list_users(include_system=a.all)
        if a.json:
            print(json.dumps([{"name": u.name, "uid": u.uid, "gid": u.gid, "status": u.status, "groups": u.groups, "home": u.home, "shell": u.shell, "comment": u.comment} for u in ul], indent=2, ensure_ascii=False))
        else:
            from .tui_common import users_table
            users_table(ul)
    elif s == "show":
        from .tui_users import diagnose
        u = users.require_user(a.name)
        for l in users.user_summary_lines(u):
            print("  " + l)
        for lvl, t, w in diagnose(u):
            print(f"  [{lvl}] {t} {w}")
    elif s == "create":
        spec = users.UserSpec(name=a.name, password=a.password, generate_password=a.generate or a.password is None, full_name=a.full_name,
                              groups=[g for g in a.groups.split(",") if g], primary_group=a.group, shell=a.shell, home=a.home, uid=a.uid,
                              expire_date=a.expire, sudo=a.sudo, force_change=a.force_change, system=a.system, ssh_key=a.ssh_key, max_days=a.max_days)
        r = users.create_user(spec)
        ui.ok(f"Usuario '{r.name}' creado (UID {r.uid})")
        if r.password:
            print(f"  contraseña: {r.password}")
    elif s == "lock":
        ui.ok(users.lock_user(a.name, full=not a.password_only, kill_sessions=a.kill))
    elif s == "unlock":
        ui.ok(users.unlock_user(a.name))
    elif s == "delete":
        if not a.yes and not ui.confirm(f"¿Eliminar a '{a.name}'?", critical=True, word="ELIMINAR"):
            return 1
        ui.ok(users.delete_user(a.name, remove_home=a.remove_home, backup_home=a.backup_dir_home, force=a.force))
    elif s == "passwd":
        pw = a.password or (users.generate_password() if a.generate else ui.ask_secret("Nueva contraseña"))
        users.set_password(a.name, pw)
        ui.ok("Contraseña cambiada")
        if a.generate:
            print(f"  contraseña: {pw}")
    return 0


def cmd_bulk(a) -> int:
    s = a.sub
    if s == "template":
        ui.ok("Plantilla creada: " + lab.write_template(a.file, delimiter=a.delimiter))
    elif s == "validate":
        specs, errs = lab.parse_csv(a.file)
        ui.ok(f"{len(specs)} usuarios válidos")
        for line, name, msgs in errs:
            for m in msgs:
                ui.bad(f"línea {line} {name}: {m}")
        return 0 if not errs else 1
    elif s == "import":
        specs, errs = lab.parse_csv(a.file)
        for line, name, msgs in errs:
            for m in msgs:
                ui.bad(f"línea {line} {name}: {m}")
        out = a.results or os.path.splitext(a.file)[0] + "_resultado.csv"
        res = lab.bulk_create(specs, ui.progress, out)
        okc = sum(r["estado"] in ("OK", "SIMULADO") for r in res)
        ui.ok(f"{okc}/{len(res)} creados. Resultado (con contraseñas): {out}")
        return 0 if okc == len(res) and not errs else 1
    elif s == "action":
        names = lab.read_name_list(a.file)
        res = lab.bulk_apply(a.action, names, ui.progress)
        for r in res:
            (ui.ok if r["estado"] == "OK" else ui.bad)(f"{r['usuario']}: {r['detalle']}")
        return 0 if all(r["estado"] == "OK" for r in res) else 1
    return 0


def cmd_find(a) -> int:
    q = search.FindQuery(paths=[a.path], names=a.name, ftype=a.type, min_size=parse_size(a.min_size) if a.min_size else None,
                         max_size=parse_size(a.max_size) if a.max_size else None, older_days=a.older, newer_days=a.newer,
                         user=a.user, group=a.group, perm=a.perm, empty=a.empty, one_fs=not a.all_fs)
    if a.show_command:
        print(q.display())
    hits, err = search.execute(q)
    key = {"size": lambda h: -h.size, "date": lambda h: -h.mtime, "path": lambda h: h.path}[a.sort]
    hits.sort(key=key)
    ui.table(["Tamaño", "Modificado", "Dueño", "Perm", "Ruta"], [[human_size(h.size), h.date, h.user, h.mode, h.path] for h in hits[:a.top]], aligns=">>><<")
    ui.info(f"{len(hits)} resultados · {human_size(search.total_size(hits))} en total")
    if a.csv:
        ui.ok("CSV: " + search.export_csv(hits, a.csv))
    return 0


def cmd_disk(a) -> int:
    from . import tui_disk
    if a.sub == "usage":
        tui_disk.overview()
    elif a.sub == "devices":
        tui_disk.devices()
    elif a.sub == "dirs":
        for s, p in disk.dir_usage(a.path, a.depth)[:30]:
            print(f"  {human_size(s):>10}  {p}")
    elif a.sub == "cleanup":
        for c in disk.cleanup_candidates():
            print(f"  {human_size(c.size):>10}  {c.title}")
    return 0


def cmd_perms(a) -> int:
    from . import tui_files
    if a.sub == "show":
        tui_files.show_perm_card(perms.check_path(a.path))
    elif a.sub == "set":
        ui.ok(perms.chmod(a.path, a.mode, a.R))
    elif a.sub == "calc":
        m = perms.parse_mode(a.mode)
        print(f"  octal {m:04o}  simbólico {perms.mode_to_symbolic(m)}")
        for l in perms.explain_mode(m):
            print("  - " + l)
    return 0


def cmd_lab(a) -> int:
    if a.sub == "users":
        groups = [g for g in a.groups.split(",") if g]
        specs = lab.random_specs(a.count, a.prefix, groups, seed=a.seed)
        res = lab.bulk_create(specs, ui.progress)
        ui.ok(f"{sum(r['estado'] in ('OK', 'SIMULADO') for r in res)}/{a.count} usuarios de laboratorio creados")
    elif a.sub == "csv":
        ui.ok(lab.generate_csv_for_import(a.file, a.count, a.prefix, [g for g in a.groups.split(",") if g]))
    elif a.sub == "files":
        r = lab.random_files(a.dir, a.count)
        ui.ok(f"{r['files']} ficheros en {r['dirs']} carpetas")
    elif a.sub == "clean":
        res = lab.clean_lab(ui.progress)
        ui.ok(f"{sum(r['estado'] == 'OK' for r in res)} usuarios de laboratorio eliminados")
        for key in lab.SCENARIOS:
            lab.remove_scenario(key)
    elif a.sub == "scenario":
        if a.remove:
            for m in lab.remove_scenario(a.name):
                ui.info(m)
        else:
            r = lab.build_scenario(a.name, progress=ui.progress)
            ui.ok(f"{len(r['results'])} usuarios, carpetas {', '.join(r['shared'])}")
    return 0


def cmd_backup(a) -> int:
    if a.sub == "create":
        ui.ok(str(backup.snapshot("manual-cli")))
    elif a.sub == "list":
        for s in backup.list_snapshots():
            print(f"  {s['when']:%Y-%m-%d %H:%M:%S}  {s['label']:<30} {s['file']}")
    elif a.sub == "restore":
        ui.ok("Restaurado: " + ", ".join(backup.restore(a.file, a.only.split(","))))
    return 0
