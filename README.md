<div align="center">

# 🐧 LinuxAdmin

**Administra usuarios, permisos, discos y seguridad en cualquier Linux, sin miedo.**
Menús visuales para quien nunca abrió una terminal. Subcomandos limpios para quien vive en ella.

[![Web](https://img.shields.io/badge/web-documentaci%C3%B3n-ff6a2b?style=for-the-badge)](https://d1se0.github.io/linuxadmin/)
[![Pages](https://github.com/D1se0/linuxadmin/actions/workflows/pages.yml/badge.svg)](https://github.com/D1se0/linuxadmin/actions/workflows/pages.yml)
![Python](https://img.shields.io/badge/python-3.8%2B-3776ab?logo=python&logoColor=white)
![Dependencias](https://img.shields.io/badge/dependencias-0-c6ff3d)
![Pruebas](https://img.shields.io/badge/pruebas-163%20OK-2ea44f)

**[📖 Ver la web con demos interactivas](https://d1se0.github.io/linuxadmin/)**

</div>

---

## ✨ Por qué existe

Administrar Linux no debería exigir memorizar 400 flags, pero tampoco esconder lo que pasa.
LinuxAdmin pone una interfaz clara y segura sobre los comandos que **ya trae tu sistema**
(`useradd`, `usermod`, `chage`, `find`, `lsblk`, `setfacl`, `mount`, `visudo`…) y **te enseña el comando real**
de cada acción. Tú decides si prefieres menús… o scripts.

| Situación | A mano | Con LinuxAdmin |
|---|---|---|
| Crear 100 usuarios | Bucle de bash sin validar | CSV con plantilla, validación fila a fila e informe con contraseñas |
| Bloquear a alguien | `passwd -l` y descubrir que sigue entrando por SSH | Bloqueo total (contraseña + expiración): corta también SSH |
| Entender un `2750` | Buscar en un foro | Rejilla de casillas, explicación en español y avisos de riesgo |
| Disco lleno | `du \| sort \| head` y borrar a ciegas | Carpetas, archivos grandes y limpieza segura |
| Equivocarse | Rezar | Copia automática antes de cada cambio y restauración |

## 🚀 Inicio rápido

No hay nada que instalar: solo la librería estándar de Python 3.8+ y los comandos de tu distro.

```bash
git clone https://github.com/D1se0/linuxadmin.git
cd linuxadmin

python3 linuxadmin.py --dry-run      # 1) pruébalo SIN riesgo: simula y no cambia nada
sudo python3 linuxadmin.py           # 2) menú interactivo (pide sudo si lo lanzas sin permisos)
```

En el menú escribes el número de la opción y Enter. `0` vuelve, `q` sale, `?` ayuda y `<` cancela cualquier pregunta.
El **menú 1 (Asistentes)** resuelve de principio a fin las tareas más habituales: nuevo empleado, baja, «no puedo entrar» y disco lleno.

## 🧰 Qué incluye

| Área | Qué puedes hacer |
|---|---|
| 👤 **Usuarios y grupos** | Crear, modificar, bloquear/desbloquear, eliminar, contraseñas, caducidad, sudo y claves SSH |
| 📦 **Importación masiva** | CSV de 14 columnas (plantilla generada diciendo qué es obligatorio y qué opcional), validación e informe `600` con contraseñas |
| 🔒 **Permisos** | Editor visual rwx/octal/simbólico, propietarios, ACL, plantillas de carpetas y avisos de riesgo |
| 🔎 **Buscador** | Por tamaño, fecha, tipo, dueño, permisos o duplicados, construido sobre `find` y **mostrando el comando** |
| 💽 **Discos** | Uso, SMART, fstab, montaje, formateo protegido, discos loopback de prueba y limpieza segura |
| 🛡 **Auditoría** | 17 comprobaciones con puntuación 0-100 y nota A-E |
| 📊 **Informes** | HTML, Markdown, JSON, TXT y CSV |
| 🧪 **Laboratorio** | Usuarios aleatorios, escenarios de práctica y ficheros de prueba (marcados `[LAB]` y limpiables) |
| ↩ **Copias** | Snapshot antes de cada cambio y restauración con validación |

## 💻 Línea de comandos

Los flags globales valen en cualquier posición: `--dry-run`, `-y`, `--no-color`, `--no-elevate`, `-v`, `--log-file`, `--backup-dir`.

```bash
python3 linuxadmin.py distros                       # distribuciones soportadas
sudo python3 linuxadmin.py users create ana --generate --sudo

sudo python3 linuxadmin.py bulk template plantilla.csv
sudo python3 linuxadmin.py bulk import plantilla.csv

sudo python3 linuxadmin.py find /var --min-size 500M --older 90 --show-command
sudo python3 linuxadmin.py audit
sudo python3 linuxadmin.py report --format html,json
python3 linuxadmin.py --help                         # todos los subcomandos
```

Subcomandos: `menu` · `distros` · `info` · `users` · `bulk` · `find` · `disk` · `perms` · `audit` · `report` · `lab` · `backup`.
La referencia completa y filtrable está en la [web](https://d1se0.github.io/linuxadmin/#cli).

## 🛡 Modelo de seguridad

Una herramienta que toca cuentas y discos tiene que desconfiar de sí misma:

1. **`--dry-run`**: muestra y registra cada comando como `[SIMULADO]` sin ejecutarlo.
2. **Copia previa** (tar.gz, modo 600, últimas 60) en `/var/backups/linuxadmin`, restaurable.
3. **Confirmaciones escritas** para lo crítico (`ELIMINAR`, `BORRAR`, el nombre del dispositivo). `--yes` nunca las salta.
4. **Protecciones fijas**: no toca root, ni tu cuenta, ni cuentas de sistema (sin `--force`), ni el disco del sistema y sus hijos, ni swap.
5. **Recursión acotada**: operaciones recursivas bloqueadas sobre `/`, `/etc`, `/usr`, `/bin`, `/boot`, `/var`, `/home`…
6. **sudoers validado** con `visudo -cf` antes de instalar cada regla.
7. **Sin shell**: los comandos se ejecutan con listas de argumentos; un nombre con `;` o `$()` no inyecta nada.
8. **Registro de auditoría** en `/var/log/linuxadmin.log` (las contraseñas nunca se escriben).

## 🐧 Distribuciones

Detecta la familia por `ID`/`ID_LIKE` de `/etc/os-release`: Debian/Ubuntu, RHEL/Fedora, Arch, SUSE, Alpine, Gentoo, Void y NixOS.

| Estado | Detalle |
|---|---|
| ✅ **Probado a fondo** | Ubuntu 24.04 (suite completa de 163 pruebas) |
| 🟡 **Soportado, sin probar en vivo** | Resto de familias: mismos comandos estándar y detección verificada con 23 ficheros `os-release` de ejemplo |
| ⚠ **Básico / parcial** | Alpine (BusyBox) y NixOS (gestión declarativa) |

Dicho con honestidad: si lo usas en otra distro y algo falla, abre una *issue*.

## 🧪 Pruebas

```bash
sudo python3 -m unittest discover -s tests -t .
```

163 pruebas (43 unitarias, 94 de integración y 26 de interfaz) que usan **usuarios, discos y permisos reales** con prefijo `lat_`
y lo limpian todo al empezar y al terminar. Cazaron 10 bugs reales durante el desarrollo; están contados en la [web](https://d1se0.github.io/linuxadmin/#pruebas).

> ⚠ Ejecútalas solo en una máquina de pruebas o VM: crean y borran cuentas, loops y montajes de verdad.

## 🌐 La web

Carpeta [`web/`](web/): React + Vite + framer-motion, con demos interactivas cuya lógica está portada de Python y verificada
contra `chmod` y `find` reales. Se despliega sola en GitHub Pages con [`.github/workflows/pages.yml`](.github/workflows/pages.yml).

```bash
cd web && npm ci
npm run dev                            # desarrollo
npm test                               # 17 pruebas técnicas
npm run build && npm run test:visual   # capturas y comprobaciones con Playwright
```

La hoja de ruta (propuestas, **no implementadas todavía**) está en `web/src/data/roadmap.js`.

## 🗂 Estructura

```
linuxadmin.py        lanzador
linuxadmin/          paquete: core, distro, users, perms, search, disk, security, lab, reports, backup, tui_*, cli
tests/               unit, integración y TUI
web/                 documentación interactiva (React)
.github/workflows/   despliegue a GitHub Pages
```

## 🤝 Créditos y colaboradores

Proyecto creado en colaboración:

| | Rol |
|---|---|
| **[@D1se0](https://github.com/D1se0)** | Idea, dirección del proyecto, requisitos y revisión |
| **Claude** (Anthropic) | Desarrollo de la herramienta, de las pruebas y de la web, junto a D1se0 |

Las contribuciones son bienvenidas: abre una *issue* o un *pull request*.
