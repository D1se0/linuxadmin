# LinuxAdmin

Herramienta en Python 3 (solo librería estándar) para administrar usuarios, grupos, permisos, discos,
búsquedas, seguridad e informes en Linux, con menús visuales para quien tiene poca experiencia y
subcomandos para scripts. Usa las herramientas del propio sistema (`useradd`, `usermod`, `chage`, `find`, `lsblk`, `setfacl`, `mount`…).

## Uso
    sudo python3 linuxadmin.py            # menú interactivo
    python3 linuxadmin.py --dry-run       # simulación: no modifica nada
    python3 linuxadmin.py distros         # distribuciones soportadas
    sudo python3 linuxadmin.py bulk template plantilla.csv && sudo python3 linuxadmin.py bulk import plantilla.csv
    sudo python3 linuxadmin.py find /var --min-size 500M --older 90 --show-command
    sudo python3 linuxadmin.py audit | report --format html,json

## Qué incluye
Asistentes (nuevo empleado, baja, "no puedo entrar", disco lleno), usuarios/grupos/sudo/SSH, importación masiva CSV
(plantilla con campos obligatorios/opcionales, validación, informe con contraseñas 600), editor visual de permisos, ACL,
plantillas, buscador sobre `find` (muestra el comando), duplicados, discos (uso, SMART, fstab, montaje, formateo protegido,
disco loopback de pruebas, limpieza), auditoría con puntuación, informes HTML/MD/JSON/TXT/CSV, laboratorio (usuarios
aleatorios, escenarios, ficheros), copias automáticas antes de cada cambio y restauración.

## Seguridad
Sin shell en subprocesos; confirmación escrita para acciones críticas; protección de root, del usuario actual,
del disco del sistema y de rutas críticas en operaciones recursivas; `visudo -cf` antes de instalar reglas; log en
`/var/log/linuxadmin.log`; snapshots en `/var/backups/linuxadmin`.

## Pruebas
    sudo python3 -m unittest discover -s tests -t .     # usa usuarios/discos reales con prefijo lat_ y los limpia
Probado en Ubuntu 24.04. Las demás familias usan los mismos comandos estándar pero NO se han probado en vivo.
