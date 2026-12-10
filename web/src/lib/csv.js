// Port de linuxadmin/lab.py::parse_csv (mismas columnas y reglas de validación)
export const CSV_COLUMNS = [
  ['usuario', true, 'maria_lopez', 'Nombre de login: minúsculas, números, _ y -. Máx. 32.'],
  ['contrasena', false, '', 'Vacío = se genera una aleatoria segura (queda en el informe de resultados).'],
  ['nombre_completo', false, 'María López', 'Nombre real (campo GECOS).'],
  ['grupo_principal', false, 'ventas', 'Grupo principal. Si no existe se crea. Vacío = grupo propio.'],
  ['grupos_extra', false, 'docker;lectores', "Grupos secundarios separados por ';' o ','. Se crean si no existen."],
  ['shell', false, '/bin/bash', 'Vacío = shell por defecto. /usr/sbin/nologin = sin login.'],
  ['home', false, '', 'Carpeta personal. Vacío = /home/usuario.'],
  ['uid', false, '', 'UID numérico. Vacío = automático.'],
  ['expira', false, '2027-12-31', 'Fecha de caducidad de la cuenta (AAAA-MM-DD). Vacío = nunca.'],
  ['sudo', false, 'no', 'si/no: ¿es administrador?'],
  ['cambiar_clave', false, 'si', 'si/no: obligar a cambiar la clave en el primer acceso. Vacío = sí si la clave es generada.'],
  ['max_dias_clave', false, '90', 'Días máximos de validez de la contraseña.'],
  ['bloqueado', false, 'no', 'si/no: crear la cuenta ya bloqueada.'],
  ['clave_ssh', false, '', 'Clave pública SSH (ssh-ed25519 AAAA...).'],
]
export const COL_NAMES = CSV_COLUMNS.map((c) => c[0])
const TRUE = new Set(['si', 'sí', 's', 'yes', 'y', 'true', '1', 'x'])
const FALSE = new Set(['no', 'n', 'false', '0', ''])
const USER_RE = /^[a-z_][a-z0-9_-]{0,31}\$?$/
const SSH_RE = /^(ssh-(rsa|ed25519|dss)|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com)\s+[A-Za-z0-9+/=]{20,}(\s+.*)?$/

export function validateUsername(n) {
  if (!n) return 'El nombre no puede estar vacío.'
  if (n.length > 32) return 'Máximo 32 caracteres.'
  if (!USER_RE.test(n)) return "Usa solo minúsculas, números, '_' y '-', empezando por letra o '_'."
  return null
}

export function splitCsvLine(line, delim) {
  const out = []
  let cur = ''
  let q = false
  for (let i = 0; i < line.length; i++) {
    const ch = line[i]
    if (q) {
      if (ch === '"' && line[i + 1] === '"') { cur += '"'; i++ } else if (ch === '"') q = false
      else cur += ch
    } else if (ch === '"') q = true
    else if (ch === delim) { out.push(cur); cur = '' } else cur += ch
  }
  out.push(cur)
  return out
}

const count = (s, ch) => s.split(ch).length - 1
const stripAccents = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ñ/g, 'n')

function validDate(s) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s)
  if (!m) return false
  const d = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]))
  return d.getUTCFullYear() === +m[1] && d.getUTCMonth() === +m[2] - 1 && d.getUTCDate() === +m[3]
}

export function parseCsv(text, existing = new Set()) {
  const raw = text.replace(/^﻿/, '').split(/\r?\n/)
  const body = raw.map((l, i) => [i + 1, l]).filter(([, l]) => l.trim() && !l.trimStart().startsWith('#'))
  if (!body.length) throw new Error('El fichero no contiene datos (solo comentarios o está vacío).')
  const sample = body[0][1]
  const delim = count(sample, ';') > count(sample, ',') ? ';' : count(sample, '\t') > count(sample, ',') ? '\t' : ','
  const header = splitCsvLine(sample, delim).map((h) => stripAccents(h.trim().toLowerCase()))
  if (!header.includes('usuario')) throw new Error("Falta la columna obligatoria 'usuario' en la cabecera.")
  const specs = []
  const errors = []
  const unknown = header.filter((h) => !COL_NAMES.includes(h))
  if (unknown.length) errors.push({ line: body[0][0], name: '(cabecera)', msgs: [`Columnas desconocidas (se ignoran): ${unknown.join(', ')}`], warn: true })
  const seen = new Set()
  for (const [line, text] of body.slice(1)) {
    const row = splitCsvLine(text, delim)
    const d = {}
    header.forEach((h, i) => { d[h] = (row[i] ?? '').trim() })
    const name = d.usuario || ''
    if (!name) { errors.push({ line, name: '', msgs: ['Fila sin nombre de usuario'] }); continue }
    const e = []
    if (seen.has(name)) e.push('Usuario repetido en el fichero')
    seen.add(name)
    const ev = validateUsername(name)
    if (ev) e.push(ev)
    else if (existing.has(name)) e.push(`El usuario '${name}' ya existe.`)
    const bool = (k) => {
      const v = (d[k] || '').toLowerCase()
      if (TRUE.has(v)) return true
      if (FALSE.has(v)) return v ? false : null
      e.push(`'${k}' debe ser si/no (valor: '${d[k]}')`)
      return null
    }
    const sudo = bool('sudo'); const chg = bool('cambiar_clave'); const locked = bool('bloqueado')
    if (d.uid && !/^\d+$/.test(d.uid)) e.push(`uid no numérico '${d.uid}'`)
    if (d.max_dias_clave && !/^\d+$/.test(d.max_dias_clave)) e.push('max_dias_clave no numérico')
    if (d.expira && !validDate(d.expira)) e.push(`Fecha de expiración no válida '${d.expira}' (usa AAAA-MM-DD).`)
    if (d.home && !d.home.startsWith('/')) e.push('El directorio personal debe ser una ruta absoluta (empieza por /).')
    if (d.clave_ssh && !SSH_RE.test(d.clave_ssh)) e.push('La clave SSH pública no tiene un formato válido.')
    const generated = !d.contrasena
    const spec = {
      name, generated, fullName: d.nombre_completo || '', primary: d.grupo_principal || '', groups: (d.grupos_extra || '').split(/[;,|]/).map((g) => g.trim()).filter(Boolean),
      shell: d.shell || '', sudo: !!sudo, forceChange: chg ?? generated, locked: !!locked, expire: d.expira || '', maxDays: d.max_dias_clave || '',
    }
    if (e.length) errors.push({ line, name, msgs: e })
    else specs.push(spec)
  }
  return { specs, errors, delim }
}

export function buildTemplate(examples = 3, delim = ',') {
  const lines = ['# PLANTILLA DE IMPORTACIÓN MASIVA DE USUARIOS - LinuxAdmin', '# Las líneas que empiezan por # se ignoran.', '#']
  CSV_COLUMNS.forEach(([n, req, , expl]) => lines.push(`#   ${n.padEnd(16)} ${req ? 'OBLIGATORIO' : 'opcional   '}  ${expl}`))
  lines.push('#')
  lines.push(COL_NAMES.join(delim))
  const rows = [
    ['maria_lopez', '', 'María López', 'ventas', 'lectores', '/bin/bash', '', '', '2027-12-31', 'no', 'si', '90', 'no', ''],
    ['juan_perez', 'Cambiame#2025', 'Juan Pérez', 'soporte', '', '/bin/bash', '', '', '', 'si', 'si', '', 'no', ''],
    ['servicio_backup', '', 'Cuenta de servicio', '', '', '/usr/sbin/nologin', '/srv/backup', '', '', 'no', 'no', '', 'no', ''],
  ]
  rows.slice(0, examples).forEach((r) => lines.push(r.join(delim)))
  return lines.join('\n') + '\n'
}
