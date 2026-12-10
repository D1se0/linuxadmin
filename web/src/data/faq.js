export const faq = [
  ['¿Necesito instalar algo?', 'Solo Python 3 (probado con 3.12). La herramienta usa únicamente la librería estándar y los comandos que ya trae tu sistema.'],
  ['¿Es seguro? ¿Puedo romper mi sistema?', 'Hay varias capas: modo --dry-run, copia automática antes de cada cambio y restauración, confirmaciones escritas (ELIMINAR, BORRAR, el nombre del disco), protección de root y de tu cuenta, bloqueo de operaciones recursivas sobre /, /etc, /usr… y validación con visudo antes de tocar sudoers. Aun así modifica un sistema real: empieza con --dry-run o en una máquina de pruebas.'],
  ['¿Funciona sin ser root?', 'Sí, en modo solo lectura (consultas, búsquedas, informes parciales). Para modificar y leer /etc/shadow pide reiniciar con sudo.'],
  ['¿Dónde guarda las contraseñas que genera?', 'Se muestran una sola vez en pantalla y, en importaciones masivas, en un CSV con permisos 600 que debes repartir y borrar. Nunca se escriben en el log (los comandos con datos sensibles se registran como «datos ocultos»).'],
  ['¿Qué pasa si falla una fila del CSV?', 'Las filas con error se señalan con número de línea antes de crear nada; las demás se crean igualmente y el informe final dice cuáles fallaron.'],
  ['¿Cómo deshago un cambio?', 'Menú Copias de seguridad › Restaurar, o backup restore FICHERO. Antes de restaurar se hace otra copia del estado actual.'],
  ['¿Soporta Red Hat, Arch, SUSE…?', 'Está escrito para todas esas familias y la detección está probada con sus os-release, pero la suite real solo se ha ejecutado en Ubuntu 24.04. La web lo indica sin maquillaje en la sección de distribuciones.'],
  ['¿Puedo usarla en scripts y cron?', 'Sí: la CLI tiene subcomandos, -y y --json. audit devuelve código 2 si encuentra hallazgos críticos o altos.'],
  ['¿Cómo se prueba la herramienta?', '163 pruebas automáticas ejecutadas con sudo sobre un sistema real. Todo lo que crean lleva prefijo lat_ y se limpia al empezar y al terminar.'],
]
