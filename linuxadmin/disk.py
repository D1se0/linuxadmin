"""Discos y sistemas de ficheros: uso, dispositivos, montajes, fstab, SMART, laboratorio loopback, limpieza."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field

from . import backup, core, distro
from .core import AdminError, State, have, human_size, read_file, run

PSEUDO_FS = {"tmpfs", "devtmpfs", "squashfs", "overlay", "proc", "sysfs", "cgroup", "cgroup2", "devpts",
             "securityfs", "efivarfs", "ramfs", "fuse.gvfsd-fuse", "fuse.portal", "nsfs", "tracefs", "debugfs",
             "bpf", "pstore", "configfs", "fusectl", "hugetlbfs", "mqueue", "autofs", "binfmt_misc"}


@dataclass
class FsUsage:
    device: str
    fstype: str
    total: int
    used: int
    avail: int
    pct: float
    mount: str
    inode_pct: float | None = None


def filesystems(include_pseudo: bool = False) -> list[FsUsage]:
    r = run(["df", "-PT", "-B1"])
    out = []
    for line in r.lines()[1:]:
        p = line.split(None, 6)
        if len(p) < 7:
            continue
        dev, fst, total, used, avail, pct, mnt = p
        if not include_pseudo and (fst in PSEUDO_FS or dev.startswith("/dev/loop") and "/snap/" in mnt):
            continue
        try:
            total_i, used_i, avail_i = int(total), int(used), int(avail)
        except ValueError:
            continue
        real_pct = (used_i / (used_i + avail_i) * 100) if (used_i + avail_i) else 0.0
        out.append(FsUsage(dev, fst, total_i, used_i, avail_i, real_pct, mnt))
    inodes = {}
    for line in run(["df", "-Pi"]).lines()[1:]:
        p = line.split(None, 5)
        if len(p) == 6:
            try:
                inodes[p[5]] = float(p[4].rstrip("%"))
            except ValueError:
                pass
    for f in out:
        f.inode_pct = inodes.get(f.mount)
    return out


@dataclass
class BlockDev:
    name: str
    size: int
    type: str
    fstype: str = ""
    mount: str = ""
    label: str = ""
    uuid: str = ""
    model: str = ""
    rota: bool = False
    ro: bool = False
    rm: bool = False
    depth: int = 0
    parent: str = ""

    @property
    def path(self) -> str:
        return f"/dev/{self.name}" if not self.name.startswith("/") else self.name

    @property
    def kind(self) -> str:
        if self.type == "disk":
            return "HDD" if self.rota else "SSD/NVMe"
        return self.type


def block_devices() -> list[BlockDev]:
    cols = "NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT,LABEL,UUID,MODEL,ROTA,RO,RM"
    r = run(["lsblk", "-J", "-b", "-o", cols])
    if not r.ok:
        return []
    try:
        tree = json.loads(r.out)["blockdevices"]
    except (ValueError, KeyError):
        return []
    out: list[BlockDev] = []

    def walk(nodes, depth, parent):
        for n in nodes:
            def b(v):
                return v in (True, "1", 1)
            out.append(BlockDev(n.get("name", ""), int(n.get("size") or 0), n.get("type") or "", n.get("fstype") or "",
                                n.get("mountpoint") or "", n.get("label") or "", n.get("uuid") or "",
                                (n.get("model") or "").strip(), b(n.get("rota")), b(n.get("ro")), b(n.get("rm")),
                                depth, parent))
            walk(n.get("children", []) or [], depth + 1, n.get("name", ""))
    walk(tree, 0, "")
    if any(d.fstype and not (d.label and d.uuid) for d in out) and have("blkid"):
        # lsblk usa la caché de udev (puede ir retrasada): completa con blkid, que lee el dispositivo
        info: dict[str, dict] = {}
        for line in run(["blkid"], root=True).lines():
            dev, _, rest = line.partition(":")
            info[dev] = dict(re.findall(r'(\w+)="([^"]*)"', rest))
        for d in out:
            extra = info.get(d.path, {})
            d.label = d.label or extra.get("LABEL", "")
            d.uuid = d.uuid or extra.get("UUID", "")
    return out


def physical_disks() -> list[BlockDev]:
    return [d for d in block_devices() if d.type == "disk" and not d.name.startswith(("loop", "ram", "zram", "sr"))]


def root_disk_names() -> set[str]:
    """Discos que contienen / o /boot (nunca se deben formatear)."""
    names = set()
    devs = block_devices()
    byname = {d.name: d for d in devs}
    for d in devs:
        if d.mount in ("/", "/boot", "/boot/efi", "/usr", "/var", "/home", "[SWAP]"):
            cur = d
            names.add(cur.name)
            while cur.parent and cur.parent in byname:
                cur = byname[cur.parent]
                names.add(cur.name)
    return names


def inode_usage() -> list[tuple[str, float]]:
    return [(f.mount, f.inode_pct) for f in filesystems() if f.inode_pct is not None]


def dir_usage(path: str, depth: int = 1, timeout: float = 300) -> list[tuple[int, str]]:
    path = os.path.expanduser(path)
    if not os.path.isdir(path):
        raise AdminError(f"'{path}' no es una carpeta.")
    r = run(["du", "-x", "-d", str(depth), "-B1", path], root=True, timeout=timeout)
    rows = []
    for line in r.lines():
        try:
            size, p = line.split("\t", 1)
            rows.append((int(size), p))
        except ValueError:
            continue
    rows.sort(reverse=True)
    return rows


def mounts() -> list[dict]:
    out = []
    for line in read_file("/proc/mounts").splitlines():
        p = line.split()
        if len(p) >= 4:
            out.append({"device": p[0], "mount": p[1].replace("\\040", " "), "fstype": p[2], "options": p[3]})
    return out


def is_mounted(target: str) -> bool:
    t = os.path.realpath(target)
    return any(os.path.realpath(m["mount"]) == t or m["device"] == target for m in mounts())


def read_fstab(path: str = "/etc/fstab") -> list[dict]:
    rows = []
    for line in read_file(path).splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        p = s.split()
        if len(p) >= 4:
            rows.append({"device": p[0], "mount": p[1], "fstype": p[2], "options": p[3],
                         "dump": p[4] if len(p) > 4 else "0", "pass": p[5] if len(p) > 5 else "0"})
    return rows


def _fstab_errors(path: str) -> tuple[set[tuple[str, str]], str]:
    """Ejecuta 'findmnt --verify' y devuelve {(destino, mensaje)} de errores [E]."""
    r = run(["findmnt", "--verify", "--tab-file", path], root=True)
    text = (r.out + r.err).strip()
    errs, target = set(), ""
    for line in text.splitlines():
        if line and not line[0].isspace():
            target = line.strip()
        elif line.strip().startswith("[E]"):
            errs.add((target, line.strip()[3:].strip()))
    return errs, text


def verify_fstab(path: str = "/etc/fstab") -> tuple[bool, str]:
    if not have("findmnt"):
        return True, "findmnt no disponible: no se pudo verificar."
    errs, text = _fstab_errors(path)
    return (not errs), text


def add_fstab_entry(device: str, mountpoint: str, fstype: str, options: str = "defaults", dump: int = 0, fsck: int = 2,
                    fstab: str = "/etc/fstab") -> str:
    """Añade una línea a fstab tras validar en una copia. Usa UUID si es un /dev/..."""
    if not mountpoint.startswith("/"):
        raise AdminError("El punto de montaje debe ser una ruta absoluta.")
    if any(r["mount"] == mountpoint for r in read_fstab(fstab)):
        raise AdminError(f"Ya hay una entrada para {mountpoint} en {fstab}.")
    dev = device
    if device.startswith("/dev/") and have("blkid"):
        r = run(["blkid", "-s", "UUID", "-o", "value", device], root=True)
        if r.ok and r.out.strip():
            dev = f"UUID={r.out.strip()}"
    line = f"{dev}\t{mountpoint}\t{fstype}\t{options}\t{dump}\t{fsck}\n"
    current = read_file(fstab)
    new = current + ("" if current.endswith("\n") or not current else "\n") + "# añadido por LinuxAdmin\n" + line
    with tempfile.NamedTemporaryFile("w", delete=False, suffix=".fstab") as tf:
        tf.write(new)
        tmp = tf.name
    try:
        if have("findmnt"):
            before, _ = _fstab_errors(fstab)
            after, text = _fstab_errors(tmp)
            # solo cuentan los errores NUEVOS; que falte la carpeta del punto de montaje no es un error (se crea al montar)
            new_errs = {e for e in after - before if not (e[0] == mountpoint and "No such file or directory" in e[1])}
            if new_errs:
                raise AdminError("La entrada no pasa la verificación de fstab:\n" + "\n".join(f"{t}: {m}" for t, m in sorted(new_errs)))
        if State.dry_run:
            core.log_action(f"[SIMULADO] añadir a fstab: {line.strip()}")
            return line.strip()
        backup.snapshot("fstab")
        r = run(["install", "-m", "0644", "-o", "root", "-g", "root", tmp, fstab], mutating=True)
        if not r.ok:
            raise AdminError(f"No se pudo escribir {fstab}: {r.text}")
    finally:
        os.unlink(tmp)
    core.log_action(f"fstab: {line.strip()}")
    return line.strip()


def mount_device(device: str, mountpoint: str, fstype: str | None = None, options: str | None = None) -> str:
    if not mountpoint.startswith("/"):
        raise AdminError("El punto de montaje debe ser una ruta absoluta.")
    if is_mounted(mountpoint):
        raise AdminError(f"Ya hay algo montado en {mountpoint}.")
    if not os.path.exists(device):
        raise AdminError(f"El dispositivo {device} no existe.")
    run(["mkdir", "-p", mountpoint], mutating=True)
    cmd = ["mount"] + (["-t", fstype] if fstype else []) + (["-o", options] if options else []) + [device, mountpoint]
    r = run(cmd, mutating=True)
    if not r.ok:
        raise AdminError(f"No se pudo montar: {r.text}")
    core.log_action(f"montado {device} en {mountpoint}")
    return f"{device} montado en {mountpoint}"


NO_UMOUNT = {"/", "/boot", "/boot/efi", "/usr", "/var", "/etc", "/proc", "/sys", "/dev", "/run", "/home"}


def umount(target: str, lazy: bool = False) -> str:
    real = os.path.realpath(target)
    if real in NO_UMOUNT:
        raise AdminError(f"No se permite desmontar {real}: es parte esencial del sistema.")
    r = run(["umount"] + (["-l"] if lazy else []) + [target], mutating=True)
    if not r.ok:
        busy = " (está en uso: cierra programas que usen esa carpeta o usa el desmontaje diferido)" if "busy" in r.err else ""
        raise AdminError(f"No se pudo desmontar: {r.text}{busy}")
    core.log_action(f"desmontado {target}")
    return f"{target} desmontado"


def who_uses(mountpoint: str) -> list[str]:
    if have("fuser"):
        r = run(["fuser", "-vm", mountpoint], root=True)
        return (r.out + r.err).splitlines()
    return []


MKFS = {"ext4": ["mkfs.ext4", "-q", "-F"], "ext3": ["mkfs.ext3", "-q", "-F"], "ext2": ["mkfs.ext2", "-q", "-F"],
        "xfs": ["mkfs.xfs", "-q", "-f"], "btrfs": ["mkfs.btrfs", "-q", "-f"], "vfat": ["mkfs.vfat"],
        "exfat": ["mkfs.exfat"], "ntfs": ["mkfs.ntfs", "-Q", "-F"], "f2fs": ["mkfs.f2fs", "-f"]}


def available_fs() -> list[str]:
    return [k for k, v in MKFS.items() if have(v[0])]


def check_format_safe(device: str) -> None:
    """Lanza AdminError si no es seguro formatear."""
    if not os.path.exists(device):
        raise AdminError(f"{device} no existe.")
    import stat as st
    if not st.S_ISBLK(os.stat(device).st_mode):
        raise AdminError(f"{device} no es un dispositivo de bloques.")
    name = os.path.basename(os.path.realpath(device))
    devs = block_devices()
    byname = {d.name: d for d in devs}
    if name in byname and (byname[name].type == "rom" or byname[name].ro):
        raise AdminError(f"{device} es de solo lectura (CD/DVD u otro): no se puede formatear.")
    protected = root_disk_names()
    cur = name
    while cur:  # el propio dispositivo o cualquiera de sus padres (disco completo) es del sistema
        if cur in protected:
            raise AdminError(f"{device} forma parte del disco del sistema (contiene / o /boot). Operación bloqueada.")
        cur = byname[cur].parent if cur in byname else ""
    if any(sw["name"] == os.path.realpath(device) for sw in swap_info()):
        raise AdminError(f"{device} se está usando como swap.")
    # nada montado en él ni en sus hijos
    def mounted_in(n: str) -> str | None:
        d = byname.get(n)
        if d and d.mount:
            return d.mount
        for c in devs:
            if c.parent == n:
                m = mounted_in(c.name)
                if m:
                    return m
        return None
    m = mounted_in(name)
    if m:
        raise AdminError(f"{device} está montado en {m}. Desmóntalo antes de formatear.")
    if any(c.parent == name for c in devs) and byname.get(name) and byname[name].type == "disk":
        raise AdminError(f"{device} es un disco con particiones. Formatea una partición concreta (o bórralas antes).")


def format_device(device: str, fstype: str, label: str = "") -> str:
    check_format_safe(device)
    if fstype not in MKFS or not have(MKFS[fstype][0]):
        raise AdminError(f"Sistema de ficheros '{fstype}' no disponible. Disponibles: {', '.join(available_fs())}")
    cmd = list(MKFS[fstype])
    if label:
        flag = {"vfat": "-n", "ntfs": "-L", "exfat": "-L"}.get(fstype, "-L")
        cmd += [flag, label]
    cmd.append(device)
    r = run(cmd, mutating=True, timeout=1800)
    if not r.ok:
        raise AdminError(f"mkfs falló: {r.text}")
    core.log_action(f"formateado {device} como {fstype} etiqueta={label}")
    return f"{device} formateado como {fstype}"


def fsck(device: str, repair: bool = False) -> tuple[int, str]:
    if is_mounted(device):
        raise AdminError("Desmonta el dispositivo antes de comprobarlo.")
    r = run(["fsck", "-f", "-y" if repair else "-n", device], mutating=repair, root=True, timeout=1800)
    return r.rc, (r.out + r.err).strip()


def smart_health(device: str) -> dict:
    if not have("smartctl"):
        return {"available": False, "text": "smartmontools no está instalado (paquete 'smartmontools')."}
    r = run(["smartctl", "-H", "-A", "-i", device], root=True)
    text = r.out
    m = re.search(r"overall-health.*?:\s*(\w+)|SMART Health Status:\s*(\w+)", text)
    health = (m.group(1) or m.group(2)) if m else "desconocido"
    temp = re.search(r"(?:Temperature_Celsius|Airflow_Temperature_Cel|Temperature:)[^\n]*?(\d+)(?:\s*\(|\s*Celsius|\s*$)", text)
    return {"available": True, "health": health, "temp": int(temp.group(1)) if temp else None, "text": text.strip(), "rc": r.rc}


def io_sample(seconds: float = 1.0) -> list[dict]:
    """Muestreo de /proc/diskstats: lecturas/escrituras por segundo."""
    def snap():
        d = {}
        for line in read_file("/proc/diskstats").splitlines():
            p = line.split()
            if len(p) >= 14 and re.fullmatch(r"(sd[a-z]+|vd[a-z]+|xvd[a-z]+|nvme\d+n\d+|mmcblk\d+|hd[a-z]+|dm-\d+|md\d+)", p[2]):
                d[p[2]] = (int(p[3]), int(p[5]), int(p[7]), int(p[9]))  # reads, sect read, writes, sect written
        return d
    a = snap()
    time.sleep(seconds)
    b = snap()
    out = []
    for k in b:
        if k in a:
            out.append({"dev": k, "r_iops": (b[k][0] - a[k][0]) / seconds, "w_iops": (b[k][2] - a[k][2]) / seconds,
                        "r_bps": (b[k][1] - a[k][1]) * 512 / seconds, "w_bps": (b[k][3] - a[k][3]) * 512 / seconds})
    return out


def swap_info() -> list[dict]:
    rows = []
    for line in read_file("/proc/swaps").splitlines()[1:]:
        p = line.split()
        if len(p) >= 5:
            rows.append({"name": p[0], "type": p[1], "size": int(p[2]) * 1024, "used": int(p[3]) * 1024, "prio": p[4]})
    return rows


def lvm_info() -> str:
    parts = []
    for c, title in ((["pvs"], "Volúmenes físicos"), (["vgs"], "Grupos de volúmenes"), (["lvs"], "Volúmenes lógicos")):
        if have(c[0]):
            r = run(c, root=True)
            if r.ok and r.out.strip():
                parts.append(f"## {title}\n{r.out.strip()}")
    return "\n\n".join(parts) or "LVM no está instalado o no hay volúmenes."


def raid_info() -> str:
    txt = read_file("/proc/mdstat")
    return txt.strip() if "md" in txt else "No hay RAID por software (mdadm) activo."


# ------------------------------------------------------------ laboratorio
@dataclass
class LoopLab:
    image: str
    device: str
    mountpoint: str
    fstype: str


def lab_dir() -> str:
    return "/var/lib/linuxadmin/lab" if core.is_root() else os.path.join(os.path.expanduser("~"), ".linuxadmin", "lab")


def create_loop_lab(size_mb: int = 64, fstype: str = "ext4", label: str = "LABTEST", name: str | None = None) -> LoopLab:
    """Crea un disco virtual (fichero + loop) con sistema de ficheros montado: banco de pruebas seguro."""
    if not have("losetup"):
        raise AdminError("Este sistema no tiene 'losetup'.")
    if fstype not in available_fs():
        raise AdminError(f"No hay herramientas para '{fstype}'. Disponibles: {', '.join(available_fs()) or 'ninguna'}")
    if size_mb < 8 or size_mb > 20480:
        raise AdminError("El tamaño debe estar entre 8 MB y 20 GB.")
    name = name or f"lab-{int(time.time())}"
    ld = lab_dir()
    run(["mkdir", "-p", ld], mutating=True, root=True)
    image = os.path.join(ld, f"{name}.img")
    mp = f"/mnt/{name}"
    r = run(["truncate", "-s", f"{size_mb}M", image], mutating=True)
    if not r.ok:
        raise AdminError(f"No se pudo crear la imagen: {r.text}")
    r = run(["losetup", "--find", "--show", image], mutating=True)
    if not r.ok:
        run(["rm", "-f", image], mutating=True)
        raise AdminError(f"losetup falló: {r.text}")
    dev = r.out.strip() or "/dev/loop-simulado"
    try:
        if not State.dry_run:
            format_device(dev, fstype, label)
            if have("udevadm"):
                run(["udevadm", "settle", "--timeout=5"], root=True)   # evita leer etiquetas obsoletas de la caché de udev
        mount_device(dev, mp, options=None) if not State.dry_run else None
    except AdminError:
        run(["losetup", "-d", dev], mutating=True)
        run(["rm", "-f", image], mutating=True)
        raise
    core.log_action(f"laboratorio loop creado {image} {dev} {mp}")
    return LoopLab(image, dev, mp, fstype)


def list_loop_labs() -> list[LoopLab]:
    out = []
    r = run(["losetup", "-a"], root=True)
    for line in r.lines():
        m = re.match(r"(/dev/loop\d+): \[.*?\]:\d+ \((.*?)\)", line)
        if m and "/linuxadmin/lab/" in m.group(2):
            dev, image = m.groups()
            image = image.replace(" (deleted)", "")
            mp = ""
            for mt in mounts():
                if mt["device"] == dev:
                    mp, fs = mt["mount"], mt["fstype"]
                    break
            out.append(LoopLab(image, dev, mp, ""))
    return out


def destroy_loop_lab(lab: LoopLab) -> str:
    if lab.mountpoint and is_mounted(lab.mountpoint):
        run(["umount", lab.mountpoint], mutating=True)
    if lab.mountpoint and lab.mountpoint.startswith("/mnt/") and not is_mounted(lab.mountpoint):
        run(["rmdir", lab.mountpoint], mutating=True)
    run(["losetup", "-d", lab.device], mutating=True)
    run(["rm", "-f", lab.image], mutating=True)
    core.log_action(f"laboratorio loop eliminado {lab.image}")
    return "Laboratorio eliminado"


def fill_filesystem(mountpoint: str, target_pct: int) -> str:
    """Rellena un sistema de ficheros hasta target_pct % (para probar alertas y limpieza)."""
    if not (1 <= target_pct <= 98):
        raise AdminError("El porcentaje debe estar entre 1 y 98.")
    if not mountpoint.startswith("/mnt/"):
        raise AdminError("Por seguridad solo se rellenan sistemas montados bajo /mnt/ (laboratorio).")
    fs = next((f for f in filesystems(True) if f.mount == mountpoint), None)
    if not fs:
        raise AdminError(f"{mountpoint} no está montado.")
    want = int(fs.total * target_pct / 100) - fs.used
    if want <= 0:
        return f"Ya está al {fs.pct:.0f}%."
    r = run(["fallocate", "-l", str(want), os.path.join(mountpoint, f"relleno-{int(time.time())}.bin")], mutating=True)
    if not r.ok:
        raise AdminError(f"fallocate falló: {r.text}")
    return f"Rellenado hasta ≈{target_pct}%"


# -------------------------------------------------------------- limpieza
@dataclass
class Cleanable:
    key: str
    title: str
    size: int
    desc: str
    safe: bool = True


def _du_bytes(path: str) -> int:
    if not os.path.exists(path):
        return 0
    r = run(["du", "-sxb", path], root=True, timeout=120)
    try:
        return int(r.out.split()[0])
    except (IndexError, ValueError):
        return 0


def cleanup_candidates() -> list[Cleanable]:
    out = []
    if have("journalctl"):
        r = run(["journalctl", "--disk-usage"], root=True)
        m = re.search(r"take up\s+([\d.]+)([KMGT]?)", r.out + r.err) or re.search(r"([\d.]+)([KMGT])", r.out)
        if m:
            mult = {"": 1, "K": 1024, "M": 1024 ** 2, "G": 1024 ** 3, "T": 1024 ** 4}[m.group(2)]
            out.append(Cleanable("journal", "Registros del sistema (journal)", int(float(m.group(1)) * mult),
                                 "Se reducirán a los últimos 200 MB / 14 días."))
    for key, title, path, desc in (
            ("apt", "Caché de paquetes (apt)", "/var/cache/apt/archives", "Paquetes .deb ya instalados."),
            ("dnf", "Caché de paquetes (dnf/yum)", "/var/cache/dnf", "Metadatos y RPM descargados."),
            ("pacman", "Caché de paquetes (pacman)", "/var/cache/pacman/pkg", "Versiones antiguas de paquetes."),
            ("tmp", "Temporales antiguos (/tmp)", "/tmp", "Solo ficheros sin tocar desde hace más de 7 días."),
            ("vartmp", "Temporales (/var/tmp)", "/var/tmp", "Solo ficheros sin tocar desde hace más de 30 días."),
            ("crash", "Informes de fallos", "/var/crash", "Volcados de programas que se cerraron."),
            ("oldlogs", "Logs comprimidos/rotados", "/var/log", "Solo *.gz, *.1, *.old con más de 30 días.")):
        if os.path.isdir(path):
            size = _du_bytes(path)
            if key == "oldlogs":
                r = run(["find", path, "-xdev", "-type", "f", "(", "-name", "*.gz", "-o", "-name", "*.[0-9]", "-o", "-name", "*.old", ")",
                         "-mtime", "+30", "-printf", "%s\\n"], root=True)
                size = sum(int(x) for x in r.lines() if x.isdigit())
            elif key in ("tmp", "vartmp"):
                days = 7 if key == "tmp" else 30
                r = run(["find", path, "-xdev", "-type", "f", "-atime", f"+{days}", "-printf", "%s\\n"], root=True)
                size = sum(int(x) for x in r.lines() if x.isdigit())
            if size > 0:
                out.append(Cleanable(key, title, size, desc))
    if have("docker"):
        r = run(["docker", "system", "df", "--format", "{{.Type}}\t{{.Reclaimable}}"], root=True, timeout=30)
        if r.ok and r.out.strip():
            out.append(Cleanable("docker", "Docker (imágenes/contenedores sin usar)", 0,
                                 "Reclamable: " + "; ".join(r.out.replace("\t", "=").splitlines()), safe=False))
    trash = os.path.join(os.path.expanduser("~"), ".local/share/Trash")
    if os.path.isdir(trash) and _du_bytes(trash) > 0:
        out.append(Cleanable("trash", "Papelera del usuario actual", _du_bytes(trash), "Vaciar la papelera de escritorio."))
    out.sort(key=lambda c: c.size, reverse=True)
    return out


def apply_cleanup(key: str) -> str:
    dist = distro.current()
    if key == "journal":
        r = run(["journalctl", "--vacuum-size=200M", "--vacuum-time=14d"], mutating=True)
    elif key in ("apt", "dnf", "pacman"):
        cmd = dist.pm_cmd("clean")
        if not cmd:
            raise AdminError("No se sabe limpiar la caché en esta distribución.")
        r = run(cmd, mutating=True)
    elif key == "tmp":
        r = run(["find", "/tmp", "-xdev", "-type", "f", "-atime", "+7", "-delete"], mutating=True)
    elif key == "vartmp":
        r = run(["find", "/var/tmp", "-xdev", "-type", "f", "-atime", "+30", "-delete"], mutating=True)
    elif key == "crash":
        r = run(["find", "/var/crash", "-xdev", "-type", "f", "-delete"], mutating=True)
    elif key == "oldlogs":
        r = run(["find", "/var/log", "-xdev", "-type", "f", "(", "-name", "*.gz", "-o", "-name", "*.[0-9]", "-o", "-name", "*.old", ")",
                 "-mtime", "+30", "-delete"], mutating=True)
    elif key == "docker":
        r = run(["docker", "system", "prune", "-f"], mutating=True, timeout=600)
    elif key == "trash":
        r = run(["find", os.path.join(os.path.expanduser("~"), ".local/share/Trash"), "-mindepth", "1", "-delete"], mutating=True)
    else:
        raise AdminError("Limpieza desconocida.")
    if not r.ok:
        raise AdminError(f"La limpieza falló: {r.text}")
    core.log_action(f"limpieza aplicada: {key}")
    return "Limpieza completada"
