// Propuestas de mejora: NO están implementadas. La web las marca como planes, no como promesas.
export const roadmap = [
  { id: 'ci-matrix', stage: 'next', title: 'Matriz de pruebas por distribución', why: 'Convertir «soportado» en «probado»: ejecutar la suite en contenedores Rocky, Arch, openSUSE, Alpine y Debian dentro de GitHub Actions.', effort: 3, impact: 5, tags: ['calidad', 'distros'] },
  { id: 'curses', stage: 'next', title: 'Navegación con flechas (TUI curses)', why: 'Moverse con ↑↓ y Enter, atajos y búsqueda incremental en listas largas, manteniendo el modo numérico como alternativa.', effort: 4, impact: 4, tags: ['ux'] },
  { id: 'i18n', stage: 'next', title: 'Interfaz multilingüe', why: 'Catálogo de textos ES / EN / PT y selección automática por LANG.', effort: 3, impact: 4, tags: ['ux'] },
  { id: 'pam', stage: 'next', title: 'Asistente de política de contraseñas (PAM)', why: 'Configurar pwquality y faillock/tally (bloqueo tras N intentos) con vista previa del fichero y validación.', effort: 3, impact: 5, tags: ['seguridad'] },
  { id: 'timer', stage: 'next', title: 'Auditorías programadas + diferencias', why: 'Timer de systemd que ejecuta la auditoría cada noche, guarda el JSON y avisa de lo NUEVO respecto a la anterior.', effort: 3, impact: 5, tags: ['seguridad', 'informes'] },
  { id: 'quota', stage: 'study', title: 'Cuotas de disco por usuario', why: 'Gestionar quotas ext4/xfs (setquota, repquota) desde el menú de discos.', effort: 3, impact: 3, tags: ['discos'] },
  { id: 'fw', stage: 'study', title: 'Asistente de firewall', why: 'Abrir/cerrar puertos con ufw, firewalld o nftables de forma uniforme, mostrando la regla resultante.', effort: 4, impact: 4, tags: ['red', 'seguridad'] },
  { id: 'f2b', stage: 'study', title: 'Integración con fail2ban', why: 'Ver IPs baneadas, desbanear y activar jails recomendados para SSH.', effort: 2, impact: 3, tags: ['seguridad'] },
  { id: 'sshwiz', stage: 'study', title: 'Asistente de endurecimiento SSH', why: 'Cambiar PermitRootLogin, PasswordAuthentication y puerto con prueba de sintaxis (sshd -t) y copia previa.', effort: 3, impact: 4, tags: ['seguridad'] },
  { id: 'sudoers', stage: 'study', title: 'Editor granular de sudoers', why: 'Permitir comandos concretos a un usuario o grupo, siempre validado con visudo.', effort: 3, impact: 4, tags: ['usuarios'] },
  { id: 'xlsx', stage: 'study', title: 'Importar directamente desde .xlsx / .ods', why: 'Sin pasar por CSV, con la misma validación y vista previa.', effort: 2, impact: 3, tags: ['masiva'] },
  { id: 'pkg', stage: 'study', title: 'Paquetes nativos (.deb, .rpm, AUR, pipx)', why: 'Instalación con un comando y actualizaciones automáticas.', effort: 3, impact: 4, tags: ['distribución'] },
  { id: 'ldap', stage: 'idea', title: 'Lectura de usuarios LDAP / AD / SSSD', why: 'Listar y auditar cuentas de directorio (solo lectura primero).', effort: 4, impact: 3, tags: ['usuarios'] },
  { id: 'parted', stage: 'idea', title: 'Asistente de particionado', why: 'parted/sfdisk con vista previa y simulación obligatoria antes de aplicar.', effort: 5, impact: 3, tags: ['discos'] },
  { id: 'lvm', stage: 'idea', title: 'Gestión de LVM', why: 'Crear y ampliar volúmenes lógicos en caliente con asistente.', effort: 4, impact: 3, tags: ['discos'] },
  { id: 'ansible', stage: 'idea', title: 'Exportar a Ansible', why: 'Convertir las acciones realizadas (usuarios, grupos, permisos) en un playbook reproducible.', effort: 4, impact: 4, tags: ['automatización'] },
  { id: '2fa', stage: 'idea', title: 'Alta de 2FA (TOTP) para SSH', why: 'Asistente con google-authenticator y QR en terminal.', effort: 3, impact: 3, tags: ['seguridad'] },
  { id: 'web', stage: 'idea', title: 'Panel web local de solo lectura', why: 'Los informes en vivo, accesibles solo desde localhost.', effort: 5, impact: 3, tags: ['informes'] },
  { id: 'plugins', stage: 'idea', title: 'Sistema de plugins', why: 'Añadir menús propios con un fichero Python en ~/.linuxadmin/plugins.', effort: 4, impact: 3, tags: ['arquitectura'] },
]
export const stages = {
  next: { label: 'Siguiente', blurb: 'Lo más probable a corto plazo' },
  study: { label: 'En estudio', blurb: 'Valorando alcance y riesgos' },
  idea: { label: 'Idea', blurb: 'Ambiciosas, sin compromiso' },
}
export const changelog = [
  { v: '1.0.0', when: '2026-12-10', title: 'Primera versión completa', items: ['13 módulos de menú y 6 asistentes', 'Importación masiva por CSV con plantilla y validación', 'Auditoría de seguridad con puntuación (17 comprobaciones)', 'Informes HTML / MD / JSON / TXT / CSV', 'Copias automáticas antes de cada cambio y restauración', 'Laboratorio: usuarios aleatorios, escenarios y disco loopback', 'CLI completa para scripts y modo --dry-run', '163 pruebas automáticas contra un sistema real'] },
]
