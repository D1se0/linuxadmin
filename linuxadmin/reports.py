"""Generación de informes en HTML, Markdown, JSON, TXT y CSV."""
from __future__ import annotations

import csv
import datetime
import html
import json
import os

from . import core, disk, distro, security, system, users
from .core import human_size


def collect(deep: bool = True) -> dict:
    """Reúne toda la información del sistema en un diccionario serializable."""
    now = datetime.datetime.now()
    info = system.system_info()
    ulist = users.list_users()
    ll = users.last_logins()
    glist = users.list_groups()
    findings = security.audit(quick=not deep)
    pts, grade = security.score(findings)
    fs = disk.filesystems()
    data = {
        "generado": now.strftime("%Y-%m-%d %H:%M:%S"),
        "herramienta": "LinuxAdmin",
        "sistema": {k: (list(v) if isinstance(v, tuple) else v) for k, v in info.items()},
        "seguridad_modulos": system.security_modules(),
        "usuarios": [{"nombre": u.name, "uid": u.uid, "gid": u.gid, "grupo_principal": u.primary_group, "comentario": u.comment,
                      "home": u.home, "shell": u.shell, "estado": u.status, "sistema": u.is_system, "sudo": distro.current().admin_group in u.groups,
                      "grupos": u.groups, "ultimo_cambio_clave": u.last_change_date, "expira": u.expire_date,
                      "ultimo_acceso": ll.get(u.name, "nunca")} for u in ulist],
        "grupos": [{"nombre": g.name, "gid": g.gid, "miembros": g.members, "principal_de": g.primary_of} for g in glist],
        "discos": [{"dispositivo": f.device, "tipo": f.fstype, "montaje": f.mount, "total": f.total, "usado": f.used,
                    "libre": f.avail, "porcentaje": round(f.pct, 1), "inodos_pct": f.inode_pct} for f in fs],
        "dispositivos_bloque": [{"nombre": d.name, "tamano": d.size, "tipo": d.type, "fs": d.fstype, "montaje": d.mount, "modelo": d.model}
                                for d in disk.block_devices()],
        "seguridad": {"puntuacion": pts, "nota": grade, "hallazgos": [
            {"severidad": f.sev, "titulo": f.title, "detalle": f.detail, "consejo": f.advice, "elementos": f.items} for f in findings]},
        "puertos": system.listening_ports(),
        "servicios_fallidos": system.failed_services(),
        "procesos_top": system.top_processes(10),
    }
    if deep:
        data["limpieza"] = [{"titulo": c.title, "bytes": c.size, "detalle": c.desc} for c in disk.cleanup_candidates()]
    return data


SEV_COLORS = {"critico": "#d32f2f", "alto": "#f57c00", "medio": "#fbc02d", "bajo": "#388e3c", "info": "#1976d2"}


def to_markdown(d: dict) -> str:
    s = d["sistema"]
    L = [f"# Informe del sistema - {s['hostname']}", f"*Generado: {d['generado']} por {d['herramienta']}*", "",
         "## Resumen", f"- **Distribución:** {s['distro']}", f"- **Kernel:** {s['kernel']} ({s['arch']})",
         f"- **CPU:** {s['cores']} núcleos · {s['cpu']}",
         f"- **Memoria:** {human_size(s['mem_used'])} / {human_size(s['mem_total'])}",
         f"- **Encendido:** {system.fmt_uptime(s['uptime'])}",
         f"- **Seguridad:** {d['seguridad']['puntuacion']}/100 (nota {d['seguridad']['nota']})", "",
         "## Discos", "| Montaje | Dispositivo | FS | Total | Usado | Libre | % |", "|---|---|---|---|---|---|---|"]
    for f in d["discos"]:
        L.append(f"| {f['montaje']} | {f['dispositivo']} | {f['tipo']} | {human_size(f['total'])} | {human_size(f['usado'])} | {human_size(f['libre'])} | {f['porcentaje']}% |")
    hum = [u for u in d["usuarios"] if not u["sistema"]]
    L += ["", f"## Usuarios ({len(hum)} de personas / {len(d['usuarios'])} totales)", "| Usuario | UID | Estado | Sudo | Grupos | Último acceso |", "|---|---|---|---|---|---|"]
    for u in hum:
        L.append(f"| {u['nombre']} | {u['uid']} | {u['estado']} | {'sí' if u['sudo'] else 'no'} | {', '.join(u['grupos'])} | {u['ultimo_acceso']} |")
    L += ["", "## Hallazgos de seguridad"]
    for f in d["seguridad"]["hallazgos"]:
        L.append(f"- **[{f['severidad'].upper()}] {f['titulo']}** - {f['detalle']} {f['consejo']}")
        for it in f["elementos"][:15]:
            L.append(f"  - `{it}`")
    if d.get("limpieza"):
        L += ["", "## Espacio recuperable"] + [f"- {c['titulo']}: {human_size(c['bytes'])}" for c in d["limpieza"]]
    if d["puertos"]:
        L += ["", "## Puertos en escucha", "| Proto | Dirección | Puerto | Proceso |", "|---|---|---|---|"]
        L += [f"| {p['proto']} | {p['addr']} | {p['port']} | {p['proc']} |" for p in d["puertos"]]
    return "\n".join(L) + "\n"


def to_text(d: dict) -> str:
    import re
    md = to_markdown(d)
    md = re.sub(r"[*`]", "", md)
    md = md.replace("| ", "  ").replace(" |", "")
    return "\n".join(l for l in md.splitlines() if not set(l.strip()) <= set("-|"))


def to_html(d: dict) -> str:
    e = html.escape
    s = d["sistema"]
    pts, grade = d["seguridad"]["puntuacion"], d["seguridad"]["nota"]
    gcol = "#2e7d32" if pts >= 75 else "#f9a825" if pts >= 50 else "#c62828"

    def bar(p):
        col = "#2e7d32" if p < 75 else "#f9a825" if p < 90 else "#c62828"
        return f'<div class="bar"><div style="width:{min(100, p)}%;background:{col}"></div><span>{p:.0f}%</span></div>'
    rows_d = "".join(f"<tr><td>{e(f['montaje'])}</td><td>{e(f['dispositivo'])}</td><td>{e(f['tipo'])}</td><td>{human_size(f['total'])}</td>"
                     f"<td>{human_size(f['usado'])}</td><td>{human_size(f['libre'])}</td><td>{bar(f['porcentaje'])}</td></tr>" for f in d["discos"])
    cls = {"activa": "ok", "bloqueada": "bad", "expirada": "warn", "SIN CLAVE": "bad", "sin login": "mute", "sin clave": "mute"}
    rows_u = "".join(f"<tr><td><b>{e(u['nombre'])}</b></td><td>{u['uid']}</td><td><span class='pill {cls.get(u['estado'], 'mute')}'>{e(u['estado'])}</span></td>"
                     f"<td>{'★ sudo' if u['sudo'] else ''}</td><td>{e(', '.join(u['grupos']))}</td><td>{e(u['comentario'])}</td><td>{e(u['ultimo_acceso'])}</td></tr>"
                     for u in d["usuarios"] if not u["sistema"])
    n_sys = sum(1 for u in d["usuarios"] if u["sistema"])
    finds = ""
    for f in d["seguridad"]["hallazgos"]:
        items = "".join(f"<li><code>{e(i)}</code></li>" for i in f["elementos"][:20])
        finds += (f"<div class='find' style='border-left-color:{SEV_COLORS.get(f['severidad'], '#999')}'>"
                  f"<b>{e(f['titulo'])}</b> <span class='pill' style='background:{SEV_COLORS.get(f['severidad'], '#999')}'>{e(f['severidad'])}</span>"
                  f"<p>{e(f['detalle'])} <i>{e(f['consejo'])}</i></p>{'<ul>' + items + '</ul>' if items else ''}</div>")
    ports = "".join(f"<tr><td>{e(p['proto'])}</td><td>{e(p['addr'])}</td><td>{e(p['port'])}</td><td>{e(p['proc'])}</td><td>{'⚠ pública' if p['public'] else 'local'}</td></tr>" for p in d["puertos"])
    clean = "".join(f"<tr><td>{e(c['titulo'])}</td><td>{human_size(c['bytes'])}</td><td>{e(c['detalle'])}</td></tr>" for c in d.get("limpieza", []))
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>Informe {e(s['hostname'])}</title>
<style>body{{font-family:system-ui,Segoe UI,sans-serif;margin:0;background:#f4f6f9;color:#222}}header{{background:#0d47a1;color:#fff;padding:24px 40px}}
main{{padding:20px 40px;max-width:1200px;margin:auto}}h2{{border-bottom:2px solid #0d47a1;padding-bottom:4px;margin-top:36px}}
.cards{{display:flex;gap:16px;flex-wrap:wrap}}.card{{background:#fff;border-radius:10px;padding:16px 22px;box-shadow:0 1px 4px #0002;min-width:170px}}
.card b{{display:block;font-size:22px}}table{{border-collapse:collapse;width:100%;background:#fff;border-radius:8px;overflow:hidden;box-shadow:0 1px 4px #0002}}
th{{background:#e3eaf5;text-align:left}}td,th{{padding:7px 12px;border-bottom:1px solid #eee;font-size:14px}}.bar{{position:relative;background:#e0e0e0;border-radius:6px;height:18px;min-width:120px}}
.bar div{{height:100%;border-radius:6px}}.bar span{{position:absolute;left:8px;top:0;font-size:12px;line-height:18px}}.pill{{padding:2px 9px;border-radius:12px;font-size:12px;color:#fff;background:#777}}
.pill.ok{{background:#2e7d32}}.pill.bad{{background:#c62828}}.pill.warn{{background:#f57c00}}.pill.mute{{background:#78909c}}
.find{{background:#fff;border-left:6px solid #999;padding:8px 16px;margin:10px 0;border-radius:6px;box-shadow:0 1px 3px #0002}}
.grade{{font-size:54px;color:{gcol};font-weight:bold}}footer{{text-align:center;color:#888;padding:20px}}code{{background:#eef;padding:1px 5px;border-radius:4px}}</style></head><body>
<header><h1>Informe del sistema · {e(s['hostname'])}</h1><div>{e(s['distro'])} · generado el {e(d['generado'])}</div></header><main>
<div class="cards"><div class="card">Seguridad<span class="grade">{grade}</span><b>{pts}/100</b></div>
<div class="card">CPU<b>{s['cores']} núcleos</b>{e(s['cpu'][:34])}</div>
<div class="card">Memoria<b>{human_size(s['mem_used'])}</b>de {human_size(s['mem_total'])}{bar(100 * s['mem_used'] / max(1, s['mem_total']))}</div>
<div class="card">Encendido<b>{system.fmt_uptime(s['uptime'])}</b>kernel {e(s['kernel'])}</div>
<div class="card">Usuarios<b>{sum(1 for u in d['usuarios'] if not u['sistema'])}</b>+ {n_sys} de sistema</div></div>
<h2>Discos</h2><table><tr><th>Montaje</th><th>Dispositivo</th><th>FS</th><th>Total</th><th>Usado</th><th>Libre</th><th>Uso</th></tr>{rows_d}</table>
<h2>Usuarios</h2><table><tr><th>Usuario</th><th>UID</th><th>Estado</th><th>Sudo</th><th>Grupos</th><th>Nombre</th><th>Último acceso</th></tr>{rows_u}</table>
<h2>Hallazgos de seguridad</h2>{finds or '<p>Sin hallazgos 🎉</p>'}
<h2>Puertos en escucha</h2><table><tr><th>Proto</th><th>Dirección</th><th>Puerto</th><th>Proceso</th><th>Alcance</th></tr>{ports}</table>
{'<h2>Espacio recuperable</h2><table><tr><th>Qué</th><th>Tamaño</th><th>Detalle</th></tr>' + clean + '</table>' if clean else ''}
</main><footer>Generado con LinuxAdmin</footer></body></html>"""


def to_users_csv(d: dict, path: str) -> str:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["usuario", "uid", "gid", "grupo_principal", "grupos", "nombre", "home", "shell", "estado", "sudo", "expira", "ultimo_acceso"])
        for u in d["usuarios"]:
            w.writerow([u["nombre"], u["uid"], u["gid"], u["grupo_principal"], ";".join(u["grupos"]), u["comentario"], u["home"],
                        u["shell"], u["estado"], "si" if u["sudo"] else "no", u["expira"], u["ultimo_acceso"]])
    return path


def default_dir() -> str:
    base = os.path.join(os.path.expanduser("~" if not os.environ.get("SUDO_USER") else f"~{os.environ['SUDO_USER']}"), "informes_linuxadmin")
    return base


def generate(formats: list[str], outdir: str | None = None, deep: bool = True, data: dict | None = None) -> list[str]:
    outdir = outdir or default_dir()
    os.makedirs(outdir, exist_ok=True)
    data = data or collect(deep)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    base = os.path.join(outdir, f"informe-{data['sistema']['hostname']}-{stamp}")
    out = []
    for fmt in formats:
        fmt = fmt.lower()
        if fmt == "html":
            content, ext = to_html(data), "html"
        elif fmt in ("md", "markdown"):
            content, ext = to_markdown(data), "md"
        elif fmt == "json":
            content, ext = json.dumps(data, indent=2, ensure_ascii=False, default=str), "json"
        elif fmt in ("txt", "text"):
            content, ext = to_text(data), "txt"
        elif fmt == "csv":
            out.append(to_users_csv(data, f"{base}-usuarios.csv"))
            continue
        else:
            raise core.AdminError(f"Formato desconocido: {fmt} (usa html, md, json, txt, csv)")
        path = f"{base}.{ext}"
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        out.append(path)
    # si se ejecutó con sudo, el informe pertenece al usuario real
    su = os.environ.get("SUDO_USER")
    if su and core.is_root():
        try:
            import pwd
            pw = pwd.getpwnam(su)
            for p in [outdir] + out:
                os.chown(p, pw.pw_uid, pw.pw_gid)
        except (KeyError, OSError):
            pass
    core.log_action(f"informe generado: {out}")
    return out
