// Port fiel de linuxadmin/perms.py (mismas reglas que la herramienta y que GNU chmod)
export function modeToSymbolic(mode, isDir = false) {
  let s = isDir ? 'd' : '-'
  const trip = [[0o400, 0o200, 0o100], [0o040, 0o020, 0o010], [0o004, 0o002, 0o001]]
  trip.forEach(([r, w, x], who) => {
    s += mode & r ? 'r' : '-'
    s += mode & w ? 'w' : '-'
    let xc = mode & x ? 'x' : '-'
    if (who === 0 && mode & 0o4000) xc = mode & x ? 's' : 'S'
    else if (who === 1 && mode & 0o2000) xc = mode & x ? 's' : 'S'
    else if (who === 2 && mode & 0o1000) xc = mode & x ? 't' : 'T'
    s += xc
  })
  return s
}

export function symbolicToMode(sym) {
  let s = sym.trim()
  if (s.length === 10) s = s.slice(1)
  if (!/^[r-][w-][xsS-][r-][w-][xsS-][r-][w-][xtT-]$/.test(s)) throw new Error(`Permisos simbólicos no válidos: '${sym}'`)
  const bits = [0o400, 0o200, 0o100, 0o040, 0o020, 0o010, 0o004, 0o002, 0o001]
  let mode = 0
  ;[...s].forEach((ch, i) => { if ('rwxst'.includes(ch)) mode |= bits[i] })
  if ('sS'.includes(s[2])) mode |= 0o4000
  if ('sS'.includes(s[5])) mode |= 0o2000
  if ('tT'.includes(s[8])) mode |= 0o1000
  return mode
}

export function parseMode(text, current = 0o644, isDir = false) {
  const t = text.trim()
  if (/^[0-7]{3,4}$/.test(t)) return parseInt(t, 8)
  if (/^-?[dl-]?[r-][w-][xsS-][r-][w-][xsS-][r-][w-][xtT-]$/.test(t) && t.replace(/^-/, '').length >= 9) return symbolicToMode(t)
  let mode = current & 0o7777
  for (const clause of t.split(',')) {
    const m = /^([ugoa]*)([+\-=])([rwxXst]*)$/.exec(clause.trim())
    if (!m) throw new Error(`Modo no válido: '${text}'. Ejemplos: 755 · rwxr-xr-x · u+x,g-w · a=r`)
    let [, who, op, perms] = m
    const explicit = !!who
    if (!who || who.includes('a')) who = 'ugo'
    let mask = 0
    let affected = 0
    for (const w of who) {
      const sh = { u: 6, g: 3, o: 0 }[w]
      affected |= 0o7 << sh
      affected |= { u: 0o4000, g: 0o2000, o: 0o1000 }[w]
      for (const p of perms) {
        if (p === 'r') mask |= 4 << sh
        else if (p === 'w') mask |= 2 << sh
        else if (p === 'x') mask |= 1 << sh
        else if (p === 'X' && (isDir || current & 0o111)) mask |= 1 << sh
        else if (p === 's') mask |= w === 'u' ? 0o4000 : w === 'g' ? 0o2000 : 0
        else if (p === 't') mask |= 0o1000
      }
    }
    if (!explicit && perms.includes('t')) mask |= 0o1000
    if (op === '+') mode |= mask
    else if (op === '-') mode &= ~mask
    else {
      let keep = 0
      if (isDir && !perms.includes('s')) keep = affected & 0o6000 & mode
      mode = (mode & ~affected) | mask | keep
    }
  }
  return mode & 0o7777
}

export function explainMode(mode, isDir = false) {
  const out = []
  const noun = isDir ? 'la carpeta' : 'el archivo'
  ;[['el PROPIETARIO', 6], ['el GRUPO', 3], ['TODOS LOS DEMÁS', 0]].forEach(([who, sh]) => {
    const b = (mode >> sh) & 7
    const acts = []
    if (b & 4) acts.push(isDir ? 'listar contenido' : 'leer')
    if (b & 2) acts.push(isDir ? 'crear/borrar dentro' : 'modificar')
    if (b & 1) acts.push(isDir ? 'entrar en ella' : 'ejecutar')
    out.push(`${who}: ${acts.length ? acts.join(', ') : 'NO tiene ningún acceso'} (${noun})`)
  })
  if (mode & 0o4000) out.push(isDir ? 'SETUID en carpeta (sin efecto en Linux).' : 'SETUID: el programa se ejecuta con los privilegios de su propietario (¡cuidado!).')
  if (mode & 0o2000) out.push('SETGID: ' + (isDir ? 'los archivos nuevos heredan el grupo de la carpeta.' : 'se ejecuta con el grupo del archivo.'))
  if (mode & 0o1000) out.push('STICKY: ' + (isDir ? 'solo el dueño del archivo (o root) puede borrarlo dentro de la carpeta.' : 'bit sticky (sin efecto relevante en ficheros).'))
  return out
}

export function riskNotes(mode, isDir = false) {
  const n = []
  if (mode & 0o002 && !(isDir && mode & 0o1000)) n.push('Cualquier usuario puede modificarlo (world-writable).')
  if (mode & 0o4000) n.push('Tiene bit SETUID.')
  if (mode & 0o2000 && !isDir) n.push('Tiene bit SETGID.')
  if ((mode & 0o007) === 0o007 && !(isDir && mode & 0o1000)) n.push("Acceso total para 'otros' (777-like).")
  return n
}

export const umaskEffect = (um) => [(0o666 & ~um).toString(8).padStart(3, '0'), (0o777 & ~um).toString(8).padStart(3, '0')]
export const octal = (m) => m.toString(8).padStart(m > 0o777 ? 4 : 3, '0')
