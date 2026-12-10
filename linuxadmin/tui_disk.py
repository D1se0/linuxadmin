"""Menú de discos y almacenamiento."""
from __future__ import annotations

import os

from . import core, disk, ui
from .core import AdminError, human_size
from .tui_common import ask_path, guarded, result


def menu_disk() -> None:
    while True:
        k = ui.menu(f"{ui.sym('disk')} DISCOS Y ALMACENAMIENTO", [
            ("over", "Resumen de espacio", "barras de uso por partición"),
            ("devs", "Dispositivos y particiones", "árbol de discos (lsblk)"),
            ("du", "¿Qué ocupa el espacio? (por carpetas)", "encuentra los 'devoradores' de disco"),
            ("big", "Archivos más grandes", "búsqueda con find"),
            ("inodes", "Inodos", "ficheros máximos por disco"),
            ("io", "Actividad de disco (E/S)", "lecturas/escrituras ahora mismo"),
            ("smart", "Salud del disco (SMART)", "¿se va a romper?"),
            ("mounts", "Montajes y fstab", "ver, montar, desmontar, añadir al arranque"),
            ("fmt", "Formatear una partición", "con todas las protecciones"),
            ("fsck", "Comprobar un sistema de ficheros", "fsck"),
            ("clean", "Limpieza / liberar espacio", "logs, cachés, temporales, docker"),
            ("lvm", "LVM, RAID y swap", "información"),
            ("loop", "Disco virtual de pruebas (loopback)", "crea un disco falso para practicar sin riesgo"),
        ])
        if k == "0":
            return
        {"over": overview, "devs": devices, "du": usage_tree, "big": big_files, "inodes": inodes, "io": io, "smart": smart,
         "mounts": mounts_menu, "fmt": format_dev, "fsck": do_fsck, "clean": cleanup, "lvm": lvm_raid, "loop": loop_menu}[k]()
        ui.pause()


@guarded
def overview() -> None:
    ui.header("Espacio en disco")
    for f in disk.filesystems():
        print(f"  {ui.c(f.mount, 'bold'):<28} {ui.c(f.device, 'gray')} ({f.fstype})")
        print(f"     {ui.bar(f.pct, 36)}   {human_size(f.used)} usados · {ui.c(human_size(f.avail), 'green')} libres de {human_size(f.total)}")
        if f.pct >= 90:
            ui.warn(f"¡{f.mount} casi lleno! Usa 'Limpieza' o 'Qué ocupa el espacio'.")
        if f.inode_pct is not None and f.inode_pct >= 85:
            ui.warn(f"Inodos al {f.inode_pct:.0f}% en {f.mount}")
    sw = disk.swap_info()
    for s in sw:
        pct = 100 * s["used"] / max(1, s["size"])
        print(f"  {ui.c('swap', 'bold')} {s['name']}\n     {ui.bar(pct, 36)}   {human_size(s['used'])} de {human_size(s['size'])}")


@guarded
def devices() -> None:
    ui.header("Dispositivos de bloque")
    rows = []
    for d in disk.block_devices():
        indent = "  " * d.depth + ("└ " if d.depth else "")
        rows.append([indent + d.name, human_size(d.size), d.kind, d.fstype or "-", d.mount or "-", d.label or "-", d.model or "-"])
    ui.table(["Nombre", "Tamaño", "Tipo", "FS", "Montaje", "Etiqueta", "Modelo"], rows, aligns="<>>><<<")
    ui.hint("Los discos 'loop' son imágenes (snap, laboratorio). 'rom' = lector óptico.")


@guarded
def usage_tree() -> None:
    path = ask_path("Carpeta a analizar", "/", kind="dir")
    depth = ui.ask_int("Profundidad", 1, 1, 4)
    ui.info("Calculando... (puede tardar en discos grandes)")
    rows = disk.dir_usage(path, depth)
    if not rows:
        ui.info("Sin datos."); return
    total = rows[-1][0] if rows and rows[0][1] == path else max(r[0] for r in rows)
    top = [r for r in rows if r[1] != path][:25]
    for size, p in top:
        pct = 100 * size / max(1, total)
        print(f"  {ui.pad(human_size(size), 10, '>')}  {ui.bar(pct, 22, 40, 70, False)} {pct:4.1f}%  {p}")
    ui.info(f"Total de {path}: {human_size(total)}")
    if ui.confirm("¿Quieres entrar en la carpeta más grande?", False) and top:
        nxt = next((p for s, p in top if os.path.isdir(p)), None)
        if nxt:
            for size, p in [r for r in disk.dir_usage(nxt, 1) if r[1] != nxt][:15]:
                print(f"  {ui.pad(human_size(size), 10, '>')}  {p}")


@guarded
def big_files() -> None:
    from . import tui_files
    tui_files.run_preset("grandes")


@guarded
def inodes() -> None:
    ui.header("Uso de inodos")
    ui.hint("Cada archivo/carpeta consume un inodo. Si se agotan no puedes crear más archivos aunque haya espacio.")
    for mnt, pct in disk.inode_usage():
        print(f"  {ui.pad(mnt, 22)} {ui.bar(pct, 30)}")


@guarded
def io() -> None:
    ui.header("Actividad de disco (muestreo de 2 s)")
    rows = disk.io_sample(2)
    ui.table(["Dispositivo", "Lect/s", "Escr/s", "Lectura", "Escritura"],
             [[r["dev"], f"{r['r_iops']:.0f}", f"{r['w_iops']:.0f}", human_size(r["r_bps"]) + "/s", human_size(r["w_bps"]) + "/s"] for r in rows], aligns="<>>>>")


@guarded
def smart() -> None:
    ds = disk.physical_disks()
    if not ds:
        ui.info("No se han encontrado discos físicos (¿entorno virtual?)."); return
    d = ui.pick("Disco", [x.path for x in ds], labels=[f"{x.path}  {human_size(x.size)}  {x.model}" for x in ds])
    r = disk.smart_health(d)
    if not r["available"]:
        ui.warn(r["text"]); return
    col = "green" if r["health"].upper() in ("PASSED", "OK") else "red"
    ui.kv([("Estado de salud", ui.c(r["health"], col, "bold")), ("Temperatura", f"{r['temp']} °C" if r["temp"] else "desconocida")])
    if r["health"] == "desconocido":
        ui.hint("Este disco no expone SMART (habitual en máquinas virtuales).")
    if ui.confirm("¿Ver informe completo?", False):
        ui.pager(r["text"].splitlines())


def mounts_menu() -> None:
    @guarded
    def go(k: str) -> None:
        if k == "list":
            ui.table(["Dispositivo", "Montaje", "FS", "Opciones"], [[m["device"], m["mount"], m["fstype"], m["options"][:40]] for m in disk.mounts() if m["fstype"] not in disk.PSEUDO_FS and not m["device"].startswith("/dev/loop") or "lab" in m["mount"]])
        elif k == "fstab":
            ui.table(["Dispositivo", "Montaje", "FS", "Opciones", "dump", "fsck"], [[r["device"], r["mount"], r["fstype"], r["options"], r["dump"], r["pass"]] for r in disk.read_fstab()])
            okv, msg = disk.verify_fstab()
            (ui.ok if okv else ui.bad)("fstab verificado" if okv else "fstab con problemas:")
            if not okv:
                print(msg)
        elif k == "mount":
            cands = [d for d in disk.block_devices() if d.fstype and not d.mount and d.type in ("part", "disk", "loop", "lvm")]
            dev = ui.pick("Dispositivo", [d.path for d in cands], labels=[f"{d.path} {human_size(d.size)} {d.fstype} {d.label}" for d in cands]) if cands else ui.ask("Dispositivo (/dev/...)")
            mp = ui.ask("Punto de montaje", f"/mnt/{os.path.basename(dev)}")
            result(disk.mount_device(dev, mp, options=ui.ask("Opciones (vacío = por defecto)", allow_empty=True, default="") or None))
        elif k == "umount":
            ms = [m for m in disk.mounts() if m["fstype"] not in disk.PSEUDO_FS and m["mount"] not in disk.NO_UMOUNT and not m["mount"].startswith("/snap")]
            if not ms:
                ui.info("No hay montajes extra que desmontar."); return
            t = ui.pick("Montaje", [m["mount"] for m in ms], labels=[f"{m['mount']}  ({m['device']})" for m in ms])
            users_ = disk.who_uses(t)
            if len(users_) > 1:
                ui.warn("Está en uso:")
                for l in users_[:6]:
                    print("   " + l)
            result(disk.umount(t, lazy=ui.confirm("¿Desmontaje diferido (lazy)?", False)))
        elif k == "add":
            cands = [d for d in disk.block_devices() if d.fstype and d.type in ("part", "disk", "lvm")]
            dev = ui.pick("Dispositivo", [d.path for d in cands], labels=[f"{d.path} {human_size(d.size)} {d.fstype} {d.mount}" for d in cands])
            d = next(x for x in cands if x.path == dev)
            mp = ui.ask("Punto de montaje", f"/mnt/{d.label or os.path.basename(dev)}")
            opts = ui.ask("Opciones", "defaults,nofail")
            ui.warn("Se hará copia de fstab y se verificará antes de escribir. 'nofail' evita que el equipo no arranque si falta el disco.")
            if ui.confirm("¿Añadir al arranque?", True):
                result("Añadido: " + disk.add_fstab_entry(dev, mp, d.fstype, opts))
    while True:
        k = ui.menu("Montajes y fstab", [("list", "Ver montajes activos", ""), ("fstab", "Ver y verificar /etc/fstab", ""), ("mount", "Montar un dispositivo", ""),
                                         ("umount", "Desmontar", ""), ("add", "Añadir al arranque (fstab)", "")])
        if k == "0":
            return
        go(k)
        ui.pause()


@guarded
def format_dev() -> None:
    ui.header("Formatear partición")
    ui.warn("Formatear BORRA todos los datos del dispositivo.")
    cands = [d for d in disk.block_devices() if d.type in ("part", "disk", "loop", "lvm") and not d.mount]
    cands = [d for d in cands if not any(c.parent == d.name for c in disk.block_devices())]
    ok_c = []
    for d in cands:
        try:
            disk.check_format_safe(d.path)
            ok_c.append(d)
        except AdminError:
            pass
    if not ok_c:
        ui.info("No hay dispositivos seguros para formatear (el disco del sistema está protegido). Prueba el 'Disco virtual de pruebas'.")
        return
    dev = ui.pick("Dispositivo", [d.path for d in ok_c], labels=[f"{d.path}  {human_size(d.size)}  {d.fstype or 'sin formato'}  {d.label}" for d in ok_c])
    fs = ui.choose("Sistema de ficheros", [(f, f) for f in disk.available_fs()])
    label = ui.ask("Etiqueta (opcional)", allow_empty=True, default="")
    if not ui.confirm(f"Se BORRARÁ {dev}. Escribe el nombre del dispositivo para confirmar:", critical=True, word=dev):
        raise ui.Cancel()
    result(disk.format_device(dev, fs, label))


@guarded
def do_fsck() -> None:
    cands = [d for d in disk.block_devices() if d.fstype and not d.mount and d.type in ("part", "loop", "lvm", "disk")]
    if not cands:
        ui.info("No hay dispositivos desmontados con sistema de ficheros."); return
    dev = ui.pick("Dispositivo", [d.path for d in cands], labels=[f"{d.path} {d.fstype} {human_size(d.size)}" for d in cands])
    rc, out = disk.fsck(dev, repair=False)
    (ui.ok if rc == 0 else ui.warn)(f"fsck (solo lectura) terminó con código {rc}")
    ui.pager(out.splitlines())
    if rc != 0 and ui.confirm("¿Intentar reparar?", False):
        rc, out = disk.fsck(dev, repair=True)
        ui.pager(out.splitlines())


@guarded
def cleanup() -> None:
    ui.header("Limpieza para liberar espacio")
    ui.info("Analizando candidatos...")
    cands = disk.cleanup_candidates()
    if not cands:
        ui.ok("No hay nada evidente que limpiar."); return
    total = sum(c.size for c in cands)
    for i, c in enumerate(cands, 1):
        print(f"  {ui.c(str(i), 'cyan', 'bold')}) {ui.c(c.title, 'bold')}  {ui.c(human_size(c.size) if c.size else '', 'yellow')}\n       {ui.c(c.desc, 'gray')}")
    ui.info(f"Recuperable aproximado: {human_size(total)}")
    sel = ui.pick("Números a limpiar (ej: 1,3 / a = todo lo seguro)", [str(i) for i in range(1, len(cands) + 1)], multi=True,
                  labels=[c.title for c in cands])
    before = {f.mount: f.avail for f in disk.filesystems()}
    for s in sel:
        c = cands[int(s) - 1]
        if not c.safe and not ui.confirm(f"'{c.title}' puede borrar datos útiles. ¿Continuar?", False):
            continue
        try:
            result(f"{c.title}: {disk.apply_cleanup(c.key)}")
        except AdminError as e:
            ui.bad(f"{c.title}: {e}")
    after = {f.mount: f.avail for f in disk.filesystems()}
    freed = after.get("/", 0) - before.get("/", 0)
    if freed > 0:
        ui.ok(f"Espacio libre recuperado en /: {human_size(freed)}")


@guarded
def lvm_raid() -> None:
    ui.header("LVM"); print(disk.lvm_info())
    ui.header("RAID por software"); print(disk.raid_info())
    ui.header("Swap")
    sw = disk.swap_info()
    ui.table(["Dispositivo", "Tipo", "Tamaño", "Usado"], [[s["name"], s["type"], human_size(s["size"]), human_size(s["used"])] for s in sw]) if sw else ui.info("Sin swap activo.")


def loop_menu() -> None:
    @guarded
    def go(k: str) -> None:
        if k == "new":
            ui.info("Se crea un fichero, se convierte en un disco virtual y se monta en /mnt/. 100% seguro para practicar.")
            size = ui.ask_int("Tamaño en MB", 64, 8, 4096)
            fs = ui.choose("Sistema de ficheros", [(f, f) for f in disk.available_fs() if f in ("ext4", "xfs", "btrfs", "ext3", "vfat")])
            lab = disk.create_loop_lab(size, fs)
            result(f"Disco de pruebas listo: {lab.device} montado en {lab.mountpoint}")
        elif k == "list":
            labs = disk.list_loop_labs()
            ui.table(["Dispositivo", "Imagen", "Montaje"], [[l.device, l.image, l.mountpoint or "-"] for l in labs]) if labs else ui.info("No hay discos de prueba.")
        elif k == "fill":
            labs = [l for l in disk.list_loop_labs() if l.mountpoint]
            if not labs:
                ui.info("Crea uno primero."); return
            l = ui.pick("Disco", [x.mountpoint for x in labs])
            result(disk.fill_filesystem(l, ui.ask_int("Rellenar hasta (%)", 90, 1, 98)))
        elif k == "del":
            labs = disk.list_loop_labs()
            if not labs:
                ui.info("No hay discos de prueba."); return
            l = ui.pick("Disco a eliminar", [x.device for x in labs])
            result(disk.destroy_loop_lab(next(x for x in labs if x.device == l)))
    while True:
        k = ui.menu("Disco virtual de pruebas", [("new", "Crear disco virtual", ""), ("list", "Ver discos virtuales", ""),
                                                 ("fill", "Rellenarlo hasta un % (probar alertas)", ""), ("del", "Eliminar disco virtual", "")])
        if k == "0":
            return
        go(k)
        ui.pause()
