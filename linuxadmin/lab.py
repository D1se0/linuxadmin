"""Laboratorio de pruebas: plantillas CSV, importación masiva, generación aleatoria y escenarios."""
from __future__ import annotations

import csv
import datetime
import io
import os
import random
import re
from dataclasses import dataclass, field

from . import core, users
from .core import AdminError, State, run

LAB_TAG = "[LAB]"   # marca en el campo de comentario (GECOS no admite ':')

FIRST = ("Alejandro Beatriz Carlos Daniela Eduardo Fernanda Gabriel Helena Ignacio Julia Karen Luis Marta Nicolas "
         "Olga Pablo Quirino Rosa Sergio Teresa Ulises Valeria Xavier Yolanda Zoe Andres Blanca Cesar Diana Emilio "
         "Fatima Gonzalo Irene Javier Lucia Manuel Nuria Oscar Patricia Raul Sofia Tomas").split()
LAST = ("Garcia Lopez Martinez Sanchez Perez Gomez Martin Jimenez Ruiz Hernandez Diaz Moreno Alvarez Romero Navarro "
        "Torres Dominguez Vazquez Ramos Gil Serrano Blanco Molina Castro Ortega Rubio Marin Sanz Iglesias Medina").split()
DEPARTMENTS = ["ventas", "soporte", "desarrollo", "contabilidad", "rrhh", "marketing", "sistemas"]

CSV_COLUMNS = [
    # (columna, obligatorio, ejemplo, explicación)
    ("usuario", True, "maria_lopez", "Nombre de login: minúsculas, números, _ y -. Máx. 32."),
    ("contrasena", False, "", "Vacío = se genera una aleatoria segura (se guarda en el informe de resultados)."),
    ("nombre_completo", False, "María López", "Nombre real (campo GECOS)."),
    ("grupo_principal", False, "ventas", "Grupo principal. Si no existe se crea. Vacío = grupo propio."),
    ("grupos_extra", False, "docker;lectores", "Grupos secundarios separados por ';' o ','. Se crean si no existen."),
    ("shell", False, "/bin/bash", "Intérprete de comandos. Vacío = la shell por defecto. /usr/sbin/nologin = sin login."),
    ("home", False, "", "Carpeta personal. Vacío = /home/usuario."),
    ("uid", False, "", "UID numérico. Vacío = automático."),
    ("expira", False, "2027-12-31", "Fecha en que caduca la cuenta (AAAA-MM-DD). Vacío = nunca."),
    ("sudo", False, "no", "si/no: ¿es administrador?"),
    ("cambiar_clave", False, "si", "si/no: obligar a cambiar la contraseña en el primer acceso. Vacío = si cuando la clave es generada."),
    ("max_dias_clave", False, "90", "Días máximos de validez de la contraseña. Vacío = sin límite."),
    ("bloqueado", False, "no", "si/no: crear la cuenta ya bloqueada."),
    ("clave_ssh", False, "", "Clave pública SSH (ssh-ed25519 AAAA...) para acceso sin contraseña."),
]
COL_NAMES = [c[0] for c in CSV_COLUMNS]
TRUE = {"si", "sí", "s", "yes", "y", "true", "1", "x"}
FALSE = {"no", "n", "false", "0", ""}


def write_template(path: str, examples: int = 3, delimiter: str = ",") -> str:
    """Genera una plantilla CSV con instrucciones en comentarios (#) y filas de ejemplo."""
    lines = ["# PLANTILLA DE IMPORTACIÓN MASIVA DE USUARIOS - LinuxAdmin",
             "# Las líneas que empiezan por # se ignoran. Borra los ejemplos y añade tus usuarios (una fila por usuario).",
             "# Guárdalo como CSV (UTF-8). Separador coma (,) o punto y coma (;) - se detecta solo.",
             "#"]
    for name, req, ex, expl in CSV_COLUMNS:
        lines.append(f"#   {name:<16} {'OBLIGATORIO' if req else 'opcional   '}  {expl}")
    lines.append("#")
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    w.writerow(COL_NAMES)
    rows = [
        ["maria_lopez", "", "María López", "ventas", "lectores", "/bin/bash", "", "", "2027-12-31", "no", "si", "90", "no", ""],
        ["juan_perez", "Cambiame#2025", "Juan Pérez", "soporte", "", "/bin/bash", "", "", "", "si", "si", "", "no", ""],
        ["servicio_backup", "", "Cuenta de servicio", "", "", "/usr/sbin/nologin", "/srv/backup", "", "", "no", "no", "", "no", ""],
    ]
    for r in rows[:examples]:
        w.writerow(r)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("\n".join(lines) + "\n" + buf.getvalue())
    return path


def _bool(v: str, field_name: str, errors: list[str]) -> bool | None:
    t = (v or "").strip().lower()
    if t in TRUE:
        return True
    if t in FALSE:
        return False if t else None
    errors.append(f"'{field_name}' debe ser si/no (valor: '{v}')")
    return None


def parse_csv(path: str) -> tuple[list[users.UserSpec], list[tuple[int, str, list[str]]]]:
    """Lee un CSV. Devuelve (specs_validos, errores[(linea, usuario, [mensajes])])."""
    if not os.path.isfile(path):
        raise AdminError(f"No existe el fichero '{path}'.")
    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        raw = [l for l in fh.read().splitlines()]
    body = [(i + 1, l) for i, l in enumerate(raw) if l.strip() and not l.lstrip().startswith("#")]
    if not body:
        raise AdminError("El fichero no contiene datos (solo comentarios o está vacío).")
    sample = body[0][1]
    delim = ";" if sample.count(";") > sample.count(",") else ("\t" if sample.count("\t") > sample.count(",") else ",")
    header_line = next(csv.reader([sample], delimiter=delim))
    header = [h.strip().lower().replace("ñ", "n").replace("á", "a").replace("é", "e").replace("í", "i").replace("ó", "o").replace("ú", "u")
              for h in header_line]
    if "usuario" not in header:
        raise AdminError("Falta la columna obligatoria 'usuario' en la cabecera.")
    unknown = [h for h in header if h not in COL_NAMES]
    specs, errs = [], []
    seen: set[str] = set()
    for lineno, line in body[1:]:
        row = next(csv.reader([line], delimiter=delim))
        row += [""] * (len(header) - len(row))
        d = {h: (row[i].strip() if i < len(row) else "") for i, h in enumerate(header)}
        e: list[str] = []
        name = d.get("usuario", "")
        if not name:
            errs.append((lineno, "", ["Fila sin nombre de usuario"]))
            continue
        if name in seen:
            e.append("Usuario repetido en el fichero")
        seen.add(name)
        gen = not d.get("contrasena")
        sudo = _bool(d.get("sudo", ""), "sudo", e)
        chg = _bool(d.get("cambiar_clave", ""), "cambiar_clave", e)
        locked = _bool(d.get("bloqueado", ""), "bloqueado", e)
        uid = None
        if d.get("uid"):
            if d["uid"].isdigit():
                uid = int(d["uid"])
            else:
                e.append(f"uid no numérico '{d['uid']}'")
        maxd = None
        if d.get("max_dias_clave"):
            if d["max_dias_clave"].isdigit():
                maxd = int(d["max_dias_clave"])
            else:
                e.append("max_dias_clave no numérico")
        extra = [g.strip() for g in re.split(r"[;,|]", d.get("grupos_extra", "")) if g.strip()]
        spec = users.UserSpec(
            name=name, password=d.get("contrasena") or None, generate_password=gen, full_name=d.get("nombre_completo", ""),
            shell=d.get("shell") or None, home=d.get("home") or None, uid=uid,
            primary_group=d.get("grupo_principal") or None, groups=extra, expire_date=d.get("expira") or None,
            sudo=bool(sudo), force_change=chg if chg is not None else gen, max_days=maxd,
            ssh_key=d.get("clave_ssh") or None, locked=bool(locked))
        e += users.validate_spec(spec)
        if e:
            errs.append((lineno, name, e))
        else:
            specs.append(spec)
    if unknown:
        errs.insert(0, (1, "(cabecera)", [f"Columnas desconocidas (se ignoran): {', '.join(unknown)}"]))
    return specs, errs


def bulk_create(specs: list[users.UserSpec], progress=None, results_path: str | None = None) -> list[dict]:
    """Crea muchos usuarios con UNA sola copia de seguridad previa. Continúa aunque alguno falle."""
    from . import backup
    backup.snapshot(f"importacion-masiva-{len(specs)}-usuarios")
    results = []
    for i, spec in enumerate(specs, 1):
        row = {"usuario": spec.name, "estado": "OK", "contrasena": "", "uid": "", "home": "", "aviso": ""}
        try:
            r = users.create_user(spec, snapshot=False)
            row.update(contrasena=r.password or "", uid=r.uid or "", home=r.home, aviso="; ".join(r.warnings))
            if State.dry_run:
                row["estado"] = "SIMULADO"
        except AdminError as exc:
            row.update(estado="ERROR", aviso=str(exc))
        results.append(row)
        if progress:
            progress(i, len(specs), spec.name)
    if results_path:
        write_results(results, results_path)
    core.log_action(f"importación masiva: {sum(r['estado'] in ('OK','SIMULADO') for r in results)}/{len(specs)} usuarios")
    return results


def write_results(results: list[dict], path: str) -> str:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["usuario", "estado", "contrasena", "uid", "home", "aviso"])
        w.writeheader()
        w.writerows(results)
    os.chmod(path, 0o600)
    return path


def bulk_apply(action: str, names: list[str], progress=None, **kw) -> list[dict]:
    """Aplica lock/unlock/delete/expire a una lista de usuarios."""
    from . import backup
    backup.snapshot(f"masivo-{action}-{len(names)}")
    out = []
    for i, n in enumerate(names, 1):
        try:
            if action == "lock":
                msg = users.lock_user(n, snapshot=False, kill_sessions=kw.get("kill", False))
            elif action == "unlock":
                msg = users.unlock_user(n, snapshot=False)
            elif action == "delete":
                msg = users.delete_user(n, remove_home=kw.get("remove_home", True), backup_home=kw.get("backup_home"),
                                        snapshot=False)
            elif action == "force_change":
                msg = users.force_password_change(n)
            elif action == "reset_password":
                pw = users.generate_password()
                users.set_password(n, pw, snapshot=False)
                msg = f"nueva contraseña: {pw}"
            else:
                raise AdminError("Acción masiva desconocida")
            out.append({"usuario": n, "estado": "OK", "detalle": msg})
        except AdminError as exc:
            out.append({"usuario": n, "estado": "ERROR", "detalle": str(exc)})
        if progress:
            progress(i, len(names), n)
    return out


def read_name_list(path: str) -> list[str]:
    """Lista de usuarios desde un fichero (uno por línea o primera columna de un CSV)."""
    if not os.path.isfile(path):
        raise AdminError(f"No existe '{path}'.")
    names = []
    for line in open(path, encoding="utf-8-sig", errors="replace"):
        s = line.strip()
        if s and not s.startswith("#"):
            first = re.split(r"[;,\t]", s)[0].strip()
            if first and first.lower() != "usuario":
                names.append(first)
    return list(dict.fromkeys(names))


# ------------------------------------------------------------- generadores
def random_people(n: int, prefix: str = "", seed: int | None = None, style: str = "nombre.apellido") -> list[tuple[str, str]]:
    """Devuelve [(login, nombre_completo)] únicos y válidos."""
    rnd = random.Random(seed)
    out, used = [], set()
    attempts = 0
    while len(out) < n:
        attempts += 1
        f, l = rnd.choice(FIRST), rnd.choice(LAST)
        if style == "numerado":
            login = f"{prefix or 'user'}{len(out) + 1:03d}"
        elif style == "inicial":
            login = f"{prefix}{f[0].lower()}{l.lower()}"
        else:
            login = f"{prefix}{f.lower()}_{l.lower()}"
        if login in used or users.user_exists(login):
            if attempts > n * 50:
                login = f"{login}{len(out)}"
            else:
                continue
        used.add(login)
        out.append((users.normalize_username(login), f"{f} {l}"))
    return out


def random_specs(n: int, prefix: str = "lab_", groups: list[str] | None = None, sudo_pct: int = 0, seed: int | None = None,
                 style: str = "nombre.apellido", expire_days: int | None = None) -> list[users.UserSpec]:
    rnd = random.Random(seed)
    groups = groups or []
    specs = []
    for login, full in random_people(n, prefix, seed, style):
        exp = (datetime.date.today() + datetime.timedelta(days=expire_days)).isoformat() if expire_days else None
        specs.append(users.UserSpec(
            name=login, generate_password=True, full_name=f"{LAB_TAG} {full}", force_change=False,
            groups=[g for g in groups if rnd.random() < 0.5] or (groups[:1] if groups else []),
            sudo=rnd.randint(1, 100) <= sudo_pct, expire_date=exp))
    return specs


def lab_users() -> list[users.UserInfo]:
    return [u for u in users.list_users(include_system=False) if u.comment.startswith(LAB_TAG)]


def clean_lab(progress=None) -> list[dict]:
    names = [u.name for u in lab_users()]
    return bulk_apply("delete", names, progress=progress, remove_home=True)


def generate_csv_for_import(path: str, n: int, prefix: str = "lab_", groups: list[str] | None = None, seed: int | None = None) -> str:
    """CSV listo para importar con n personas aleatorias (útil para demos y pruebas de carga)."""
    write_template(path, examples=0)
    with open(path, "a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        rnd = random.Random(seed)
        for login, full in random_people(n, prefix, seed):
            g = rnd.choice(groups) if groups else ""
            w.writerow([login, "", f"{LAB_TAG} {full}", g, "", "", "", "", "", "no", "si", "", "no", ""])
    return path


def random_files(directory: str, count: int = 50, max_mb: float = 5, seed: int | None = None, depth: int = 2) -> dict:
    """Crea un árbol de ficheros de prueba de tamaños/fechas/extensiones variadas (para probar búsquedas)."""
    rnd = random.Random(seed)
    exts = ["txt", "log", "jpg", "pdf", "mp3", "zip", "bak", "csv", "iso", "py"]
    os.makedirs(directory, exist_ok=True)
    dirs = [directory]
    for i in range(max(2, count // 8)):
        parent = rnd.choice(dirs)
        d = os.path.join(parent, f"carpeta_{i:02d}")
        if d.count(os.sep) - directory.count(os.sep) <= depth:
            os.makedirs(d, exist_ok=True)
            dirs.append(d)
    total, now = 0, datetime.datetime.now().timestamp()
    for i in range(count):
        d = rnd.choice(dirs)
        ext = rnd.choice(exts)
        size = int(rnd.random() ** 3 * max_mb * 1024 * 1024)
        p = os.path.join(d, f"fichero_{i:03d}.{ext}")
        with open(p, "wb") as fh:
            fh.truncate(size)             # fichero disperso: ocupa poco disco real, pero 'pesa' lo que toca
            fh.write(b"LAB" if size else b"")
        age = rnd.randint(0, 900) * 86400 + rnd.randint(0, 86400)
        os.utime(p, (now - age, now - age))
        total += size
    for i in range(3):
        open(os.path.join(rnd.choice(dirs), f"vacio_{i}.txt"), "w").close()
    return {"directory": directory, "files": count + 3, "dirs": len(dirs), "bytes": total}


# --------------------------------------------------------------- escenarios
SCENARIOS = {
    "aula": {"title": "Aula de informática", "desc": "30 alumnos con grupo común, 2 profesores administradores y carpeta compartida.",
             "groups": ["alumnos", "profesores"], "shared": [("aula", "profesores", "2775")]},
    "web": {"title": "Equipo de desarrollo web", "desc": "Devs, un usuario de despliegue sin login y carpeta /srv/web con setgid.",
            "groups": ["devs", "deploy"], "shared": [("web", "devs", "2775")]},
    "empresa": {"title": "Pequeña empresa por departamentos", "desc": "Usuarios repartidos por departamentos con carpetas privadas por grupo.",
                "groups": DEPARTMENTS, "shared": [(f"dept_{d}", d, "2770") for d in DEPARTMENTS]},
}


def build_scenario(key: str, prefix: str = "lab_", seed: int | None = 7, progress=None) -> dict:
    sc = SCENARIOS.get(key)
    if not sc:
        raise AdminError("Escenario desconocido.")
    pg = {g: f"{prefix}{g}" for g in sc["groups"]}
    for g in pg.values():
        users.ensure_group(g) if not State.dry_run else None
    specs: list[users.UserSpec] = []
    if key == "aula":
        specs += random_specs(30, prefix + "al_", [pg["alumnos"]], seed=seed, style="inicial")
        for s in specs:
            s.primary_group = pg["alumnos"]
            s.groups = []
        profs = random_specs(2, prefix + "prof_", [pg["profesores"]], sudo_pct=100, seed=(seed or 0) + 1, style="inicial")
        for s in profs:
            s.primary_group, s.groups = pg["profesores"], []
        specs += profs
    elif key == "web":
        specs += random_specs(6, prefix + "dev_", [pg["devs"]], seed=seed, style="inicial")
        for s in specs:
            s.primary_group, s.groups = pg["devs"], []
        specs.append(users.UserSpec(name=prefix + "deploy", full_name=f"{LAB_TAG} Cuenta de despliegue", shell=users.distro.current().nologin,
                                    primary_group=pg["deploy"], groups=[pg["devs"]], generate_password=False))
    elif key == "empresa":
        for i, dept in enumerate(DEPARTMENTS):
            part = random_specs(4, f"{prefix}{dept[:3]}_", [pg[dept]], seed=(seed or 0) + i, style="inicial")
            for s in part:
                s.primary_group, s.groups = pg[dept], []
            specs += part
    results = bulk_create(specs, progress=progress)
    shared = []
    for name, grp_, mode in sc["shared"]:
        real_group = pg.get(grp_, grp_)
        path = f"/srv/{prefix}{name}"
        run(["mkdir", "-p", path], mutating=True)
        run(["chgrp", real_group, path], mutating=True)
        run(["chmod", mode, path], mutating=True)
        shared.append(path)
    core.log_action(f"escenario {key} creado")
    return {"results": results, "shared": shared, "groups": list(pg.values())}


def remove_scenario(key: str, prefix: str = "lab_") -> list[str]:
    sc = SCENARIOS[key]
    msgs = []
    for name, _, _ in sc["shared"]:
        path = f"/srv/{prefix}{name}"
        if os.path.isdir(path):
            run(["rm", "-rf", path], mutating=True)
            msgs.append(f"{path} eliminado")
    for g in sc["groups"]:
        name = f"{prefix}{g}"
        if users.group_exists(name):
            try:
                msgs.append(users.delete_group(name))
            except AdminError as e:
                msgs.append(f"{name}: {e}")
    return msgs
