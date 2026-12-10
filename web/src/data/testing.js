export const suites = [
  { name: 'Unitarias', count: 43, desc: 'Parser de modos verificado contra el chmod real (los 4096 modos en ida y vuelta + decenas de expresiones sobre ficheros y carpetas), 23 os-release de ejemplo, contraseñas, nombres válidos, validación del CSV, construcción de find.' },
  { name: 'Integración real', count: 94, desc: 'Crean y destruyen usuarios, grupos, ACL, discos loopback ext3/ext4/xfs/btrfs, fstab, snapshots y restauraciones sobre el sistema vivo. 121 usuarios importados desde CSV.' },
  { name: 'Menú y CLI', count: 26, desc: 'Lanzan el programa de verdad con entrada simulada: recorren los 13 menús, completan asistentes, importan CSV, editan permisos y comprueban códigos de salida.' },
]
export const bugs = [
  { what: 'La limpieza del laboratorio no encontraba a sus usuarios', why: 'GECOS no admite «:», así que «LAB:» se guardaba como «LAB ».', fix: 'Marca [LAB].' },
  { what: 'chmod 755 dejaba setgid en carpetas', why: 'GNU chmod conserva esos bits con modos de 3-4 dígitos.', fix: 'Siempre 5 dígitos (00755).' },
  { what: 'Mi chmod simbólico difería del real', why: 'u=rwx no limpiaba setuid, g=… no limpiaba setgid.', fix: 'Semántica de coreutils; 360 comparaciones con chmod real.' },
  { what: 'Se podía formatear sda1', why: 'Era hija de un disco del sistema pero no estaba en la lista.', fix: 'Se comprueba el dispositivo y todos sus ancestros.' },
  { what: 'Nombres de 32 caracteres rechazados', why: 'El regex admitía 31.', fix: '{0,31}.' },
  { what: 'fstab rechazaba entradas buenas', why: 'Contaba errores previos de OTRAS líneas.', fix: 'Solo errores nuevos.' },
  { what: 'Etiqueta de disco vacía a veces', why: 'lsblk lee una caché de udev retrasada.', fix: 'udevadm settle + blkid.' },
  { what: '«/tmp» marcado como 777 peligroso', why: 'Con sticky es normal.', fix: 'Excepción para carpetas con sticky.' },
  { what: '-y solo funcionaba antes del subcomando', why: 'Limitación de argparse.', fix: 'Los flags globales se aceptan en cualquier posición.' },
  { what: 'Las pruebas dejaban una cuenta UID 0', why: 'Una ejecución interrumpida no limpió.', fix: 'Limpieza al empezar y cleanup registrado antes de crearla.' },
]
