// Port de linuxadmin/search.py::FindQuery.build — el mismo comando que ejecuta la herramienta
export function parseSize(text) {
  const t = String(text).trim().toLowerCase().replace(',', '.').replace(/\s/g, '')
  if (!t) throw new Error('tamaño vacío')
  const m = /^([\d.]+)([a-z]*)$/.exec(t)
  const mult = { '': 1, b: 1, k: 1024, kb: 1024, kib: 1024, m: 1024 ** 2, mb: 1024 ** 2, mib: 1024 ** 2, g: 1024 ** 3, gb: 1024 ** 3, gib: 1024 ** 3, t: 1024 ** 4, tb: 1024 ** 4, tib: 1024 ** 4 }
  if (!m || !(m[2] in mult) || isNaN(Number(m[1]))) throw new Error(`tamaño no válido: ${text} (ejemplos: 500K, 10M, 2G)`)
  return Math.floor(Number(m[1]) * mult[m[2]])
}

export function humanSize(n) {
  const u = ['B', 'KiB', 'MiB', 'GiB', 'TiB']
  let i = 0
  let v = Number(n)
  while (Math.abs(v) >= 1024 && i < u.length - 1) { v /= 1024; i++ }
  return i === 0 ? `${Math.trunc(v)} B` : `${v.toFixed(1)} ${u[i]}`
}

export function buildFind(q) {
  const c = ['find', ...(q.paths?.length ? q.paths : ['.'])]
  if (q.oneFs !== false) c.push('-xdev')
  if (q.maxDepth != null && q.maxDepth !== '') c.push('-maxdepth', String(q.maxDepth))
  if (q.exclude?.length) {
    c.push('(')
    q.exclude.forEach((e, i) => { if (i) c.push('-o'); c.push('-path', e) })
    c.push(')', '-prune', '-o')
  }
  if (q.type) c.push('-type', q.type)
  const names = q.names || []
  if (names.length === 1) c.push('-iname', names[0])
  else if (names.length > 1) {
    c.push('(')
    names.forEach((n, i) => { if (i) c.push('-o'); c.push('-iname', n) })
    c.push(')')
  }
  if (q.minSize != null && q.minSize > 0) c.push('-size', `+${q.minSize - 1}c`)
  if (q.maxSize != null) c.push('-size', `-${q.maxSize + 1}c`)
  if (q.olderDays != null) c.push(...(q.olderDays >= 1 ? ['-mtime', `+${Math.trunc(q.olderDays)}`] : ['-mmin', `+${Math.trunc(q.olderDays * 1440)}`]))
  if (q.newerDays != null) c.push(...(q.newerDays >= 1 ? ['-mtime', `-${Math.trunc(q.newerDays)}`] : ['-mmin', `-${Math.trunc(q.newerDays * 1440)}`]))
  if (q.user) c.push('-user', q.user)
  if (q.group) c.push('-group', q.group)
  if (q.perm) c.push('-perm', q.perm)
  if (q.empty) c.push('-empty')
  if (q.nouser) c.push('(', '-nouser', '-o', '-nogroup', ')')
  c.push('-print')
  return c
}

export function shellQuote(s) {
  return /^[A-Za-z0-9_@%+=:,./-]+$/.test(s) ? s : `'${s.replace(/'/g, `'"'"'`)}'`
}
export const display = (argv) => argv.map(shellQuote).join(' ')

export function explainFind(q) {
  const out = []
  out.push(`Empieza en ${(q.paths?.length ? q.paths : ['.']).join(', ')}${q.oneFs !== false ? ' sin saltar a otros discos (-xdev)' : ' y entra en todos los discos montados'}.`)
  if (q.maxDepth != null && q.maxDepth !== '') out.push(`Baja como máximo ${q.maxDepth} nivel(es) de carpetas.`)
  if (q.type) out.push(`Solo ${{ f: 'archivos', d: 'carpetas', l: 'enlaces simbólicos' }[q.type]}.`)
  if (q.names?.length) out.push(`El nombre coincide con ${q.names.join(' ó ')} (sin distinguir mayúsculas).`)
  if (q.minSize > 0) out.push(`Pesa al menos ${humanSize(q.minSize)} (${q.minSize} bytes).`)
  if (q.maxSize != null) out.push(`Pesa como máximo ${humanSize(q.maxSize)}.`)
  if (q.olderDays != null) out.push(`No se ha modificado en los últimos ${q.olderDays} días.`)
  if (q.newerDays != null) out.push(`Se ha modificado en los últimos ${q.newerDays} días.`)
  if (q.user) out.push(`Pertenece al usuario ${q.user}.`)
  if (q.group) out.push(`Pertenece al grupo ${q.group}.`)
  if (q.perm) out.push(`Permisos que casan con ${q.perm} (con '-' = "al menos estos bits").`)
  if (q.empty) out.push('Está vacío.')
  if (q.nouser) out.push('Su dueño o grupo ya no existe (huérfano).')
  return out
}
