import React, { useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion'
import { CopyBtn, ease } from './ui.jsx'
import { modeToSymbolic, parseMode, explainMode, riskNotes, umaskEffect } from '../lib/perms.js'
import { parseCsv, buildTemplate, CSV_COLUMNS } from '../lib/csv.js'
import { buildFind, display, explainFind, parseSize, humanSize } from '../lib/find.js'
import { userStatus, epochDays } from '../lib/status.js'
import { score } from '../lib/audit.js'

/* ============================================================ PERMISOS */
const PRESETS = [['600', 'privado'], ['644', 'público lectura'], ['755', 'programa'], ['700', 'carpeta privada'], ['2770', 'carpeta de grupo'], ['1777', 'tipo /tmp'], ['4755', 'setuid ⚠'], ['777', 'todo abierto ⚠']]

function Digit({ v }) {
  return (
    <span className="digit">
      <AnimatePresence mode="popLayout" initial={false}>
        <motion.span key={v} initial={{ y: '70%', opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: '-70%', opacity: 0 }} transition={{ duration: 0.28, ease }}>{v}</motion.span>
      </AnimatePresence>
    </span>
  )
}

export function PermLab() {
  const [mode, setMode] = useState(0o644)
  const [isDir, setIsDir] = useState(false)
  const [expr, setExpr] = useState('')
  const [err, setErr] = useState('')
  const bit = (sh, b) => !!((mode >> sh) & b)
  const flip = (mask) => setMode((m) => m ^ mask)
  const sym = modeToSymbolic(mode, isDir)
  const oct = (mode & 0o7777).toString(8).padStart(4, '0')
  const rows = [['Propietario', 6, 'u'], ['Grupo', 3, 'g'], ['Otros', 0, 'o']]
  const cmd = `chmod ${mode > 0o777 ? oct : oct.slice(1)} ${isDir ? 'carpeta/' : 'archivo'}`
  const cmd5 = `chmod ${oct.padStart(5, '0')} ${isDir ? 'carpeta/' : 'archivo'}`
  const apply = (v) => {
    setExpr(v)
    if (!v.trim()) { setErr(''); return }
    try { setMode(parseMode(v, mode, isDir)); setErr('') } catch (e) { setErr(e.message) }
  }
  const [um, setUm] = useState('022')
  const umv = /^[0-7]{3}$/.test(um) ? umaskEffect(parseInt(um, 8)) : null
  return (
    <div className="lab perm-lab">
      <div className="lab-col">
        <div className="seg" role="group" aria-label="Tipo">
          <button className={!isDir ? 'on' : ''} onClick={() => setIsDir(false)}>📄 archivo</button>
          <button className={isDir ? 'on' : ''} onClick={() => setIsDir(true)}>📁 carpeta</button>
        </div>
        <div className="bitgrid" role="group" aria-label="Rejilla de permisos">
          <div />
          {['Leer', 'Escribir', 'Ejecutar'].map((h) => <div key={h} className="bh mono">{h}</div>)}
          {rows.map(([name, sh]) => (
            <React.Fragment key={name}>
              <div className="bn">{name}</div>
              {[4, 2, 1].map((b, i) => {
                const on = bit(sh, b)
                return (
                  <button key={b} className={`sw ${on ? 'on' : ''}`} role="switch" aria-checked={on} aria-label={`${name} ${['leer', 'escribir', 'ejecutar'][i]}`} onClick={() => flip(b << sh)}>
                    <motion.i layout transition={{ type: 'spring', stiffness: 600, damping: 32 }} />
                    <span className="mono">{'rwx'[i]}</span>
                  </button>
                )
              })}
            </React.Fragment>
          ))}
        </div>
        <div className="specials" role="group" aria-label="Bits especiales">
          {[['setuid', 0o4000], ['setgid', 0o2000], ['sticky', 0o1000]].map(([n, m]) => (
            <button key={n} className={`pill ${mode & m ? 'on' : ''}`} aria-pressed={!!(mode & m)} onClick={() => flip(m)}>{n}</button>
          ))}
        </div>
        <div className="chips">
          {PRESETS.map(([o, l]) => <button key={o} className="chip-btn" onClick={() => setMode(parseInt(o, 8))}><b className="mono">{o}</b> {l}</button>)}
        </div>
        <label className="field">
          <span className="mono dim">o escribe una expresión de chmod sobre el valor actual</span>
          <input className="mono" value={expr} onChange={(e) => apply(e.target.value)} placeholder="u+x,g-w   a=r   rwxr-x---   0755" aria-label="Expresión chmod" />
          {err && <small className="err">{err}</small>}
        </label>
      </div>
      <div className="lab-col out">
        <div className="octal mono" aria-live="polite" aria-label={`Octal ${oct}`}>{[...oct].map((c, i) => <Digit key={i} v={c} />)}</div>
        <div className="symbolic mono" aria-label={`Simbólico ${sym}`}>
          {[...sym].map((c, i) => <span key={i} className={`sy ${c === '-' ? 'off' : c.toLowerCase() === 's' || c.toLowerCase() === 't' ? 'sp' : ''}`}>{c}</span>)}
        </div>
        <ul className="explain">
          {explainMode(mode, isDir).map((l) => <li key={l}>{l}</li>)}
        </ul>
        {riskNotes(mode, isDir).map((n) => <div className="risk" key={n}>⚠ {n}</div>)}
        <div className="cli-line mono"><code><span className="t-o">$</span> {cmd}</code><CopyBtn text={cmd} /></div>
        <div className="cli-line mono"><code><span className="t-o">$</span> {cmd5}</code><CopyBtn text={cmd5} /></div>
        <p className="fine">La herramienta usa 5 dígitos (<code>{oct.padStart(5, '0')}</code>) porque GNU chmod <i>conserva</i> setgid/setuid en carpetas con 3-4 dígitos; así el resultado es exacto.</p>
        <label className="field umask">
          <span className="mono dim">umask</span>
          <input className="mono" value={um} onChange={(e) => setUm(e.target.value)} maxLength={3} aria-label="umask" />
          <span className="mono">{umv ? `→ archivos nuevos ${umv[0]} · carpetas nuevas ${umv[1]}` : 'tres cifras octales'}</span>
        </label>
      </div>
    </div>
  )
}

/* ================================================================= CSV */
const SAMPLE = `# Prueba a editar: cada error se marca con su número de línea
usuario,contrasena,nombre_completo,grupo_principal,grupos_extra,sudo,cambiar_clave,expira
maria_lopez,,María López,ventas,lectores;docker,no,si,2027-12-31
juan_perez,Cambiame#2025,Juan Pérez,soporte,,si,si,
Ana Gomez,,Ana Gómez,ventas,,no,si,
luis_ruiz,,Luis Ruiz,ventas,,quizas,si,
carla_m,,Carla Marín,rrhh,,no,si,2027-13-45
maria_lopez,,Otra María,ventas,,no,si,
pedro_s,,Pedro Sanz,soporte,lectores,no,no,2028-06-30
`

export function CsvLab() {
  const [text, setText] = useState(SAMPLE)
  const [delim, setDelim] = useState(',')
  const [sim, setSim] = useState(null)
  const reduce = useReducedMotion()
  const timer = useRef(null)
  const parsed = useMemo(() => { try { return { ok: true, ...parseCsv(text) } } catch (e) { return { ok: false, msg: e.message, specs: [], errors: [] } } }, [text])
  useEffect(() => () => clearInterval(timer.current), [])
  const run = () => {
    clearInterval(timer.current)
    const total = parsed.specs.length
    if (!total) return
    let i = 0
    setSim({ i: 0, total, done: false })
    timer.current = setInterval(() => {
      i++
      setSim({ i, total, done: i >= total })
      if (i >= total) clearInterval(timer.current)
    }, reduce ? 10 : 380)
  }
  const download = () => {
    const blob = new Blob([buildTemplate(3, delim)], { type: 'text/csv;charset=utf-8' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob); a.download = 'plantilla_usuarios.csv'; a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 500)
  }
  return (
    <div className="lab csv-lab">
      <div className="lab-col">
        <div className="lab-bar">
          <span className="mono dim">usuarios.csv</span>
          <span className="spacer" />
          <button className="mini" onClick={() => setText(buildTemplate(3, delim))}>cargar plantilla</button>
          <button className="mini" onClick={() => setText(SAMPLE)}>ejemplo con errores</button>
        </div>
        <textarea className="mono csv-ta" spellCheck={false} value={text} onChange={(e) => { setText(e.target.value); setSim(null) }} aria-label="Contenido del CSV" rows={12} />
        <div className="lab-bar">
          <label className="mono dim">separador de la plantilla&nbsp;
            <select value={delim} onChange={(e) => setDelim(e.target.value)}><option value=",">coma (,)</option><option value=";">punto y coma (;)</option></select>
          </label>
          <span className="spacer" />
          <button className="mini" onClick={download}>⬇ descargar plantilla .csv</button>
        </div>
      </div>
      <div className="lab-col">
        {!parsed.ok ? <div className="risk">⛔ {parsed.msg}</div> : (
          <>
            <div className="counters">
              <div className="cnt good"><b>{parsed.specs.length}</b><span>válidos</span></div>
              <div className="cnt bad"><b>{parsed.errors.filter((e) => !e.warn).length}</b><span>con error</span></div>
              <div className="cnt"><b className="mono">{parsed.delim === '\t' ? 'TAB' : parsed.delim}</b><span>separador detectado</span></div>
            </div>
            <ul className="errs" aria-live="polite">
              <AnimatePresence initial={false}>
                {parsed.errors.map((e) => (
                  <motion.li key={e.line + e.name + e.msgs.join()} layout initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0 }} className={e.warn ? 'w' : ''}>
                    <span className="mono ln">línea {e.line}</span> <b>{e.name || '(vacío)'}</b> — {e.msgs.join(' · ')}
                  </motion.li>
                ))}
              </AnimatePresence>
            </ul>
            <div className="specs">
              {parsed.specs.map((s) => (
                <div key={s.name} className="spec"><b className="mono">{s.name}</b><span>{s.primary || s.name}</span>{s.sudo && <em>★ sudo</em>}{s.generated && <em>🔑 aleatoria</em>}{s.expire && <em>⏳ {s.expire}</em>}</div>
              ))}
            </div>
            <div className="lab-bar">
              <button className="mini solid" onClick={run} disabled={!parsed.specs.length}>▶ simular importación</button>
              {sim && <span className="mono">{sim.i}/{sim.total}</span>}
            </div>
            {sim && (
              <div className="progress" aria-live="polite">
                <motion.div className="progress-fill" animate={{ width: `${(sim.i / sim.total) * 100}%` }} transition={{ ease: 'linear', duration: 0.3 }} />
                <span className="mono">{sim.done ? `✔ ${sim.total} usuarios (simulación) · resultado con contraseñas → usuarios_resultado.csv (600)` : `creando ${parsed.specs[sim.i - 1]?.name ?? '…'}`}</span>
              </div>
            )}
          </>
        )}
        <details className="cols">
          <summary>Las 14 columnas del CSV</summary>
          <table><tbody>{CSV_COLUMNS.map(([n, req, ex, d]) => <tr key={n}><td className="mono">{n}</td><td>{req ? <b className="req">obligatoria</b> : <span className="dim">opcional</span>}</td><td>{d}</td></tr>)}</tbody></table>
        </details>
      </div>
    </div>
  )
}

/* ================================================================= FIND */
const FPRE = [
  ['Más pesados de 500M', { paths: '/var', minSize: '500M' }],
  ['Logs viejos', { paths: '/var/log', names: '*.log', olderDays: '30', type: 'f' }],
  ['Fotos grandes', { paths: '~/Imágenes', names: '*.jpg,*.png', minSize: '5M', type: 'f' }],
  ['Permisos peligrosos', { paths: '/home', perm: '-0002', type: 'f' }],
  ['Huérfanos', { paths: '/home', nouser: true }],
  ['Vacíos', { paths: '~', empty: true }],
]
export function FindLab() {
  const [f, setF] = useState({ paths: '/var', names: '*.log', type: 'f', minSize: '100M', maxSize: '', olderDays: '30', newerDays: '', user: '', perm: '', maxDepth: '', oneFs: true, empty: false, nouser: false })
  const set = (k, v) => setF((o) => ({ ...o, [k]: v }))
  const res = useMemo(() => {
    try {
      const q = {
        paths: f.paths.split(',').map((s) => s.trim()).filter(Boolean), names: f.names.split(',').map((s) => s.trim()).filter(Boolean), type: f.type || undefined,
        minSize: f.minSize ? parseSize(f.minSize) : undefined, maxSize: f.maxSize ? parseSize(f.maxSize) : undefined,
        olderDays: f.olderDays !== '' ? Number(f.olderDays) : undefined, newerDays: f.newerDays !== '' ? Number(f.newerDays) : undefined,
        user: f.user || undefined, perm: f.perm || undefined, maxDepth: f.maxDepth, oneFs: f.oneFs, empty: f.empty, nouser: f.nouser,
      }
      if ([q.olderDays, q.newerDays].some((x) => x !== undefined && (isNaN(x) || x < 0))) throw new Error('Los días deben ser un número positivo.')
      const argv = buildFind(q)
      return { argv, text: display(argv), why: explainFind(q) }
    } catch (e) { return { error: e.message } }
  }, [f])
  const tokens = res.argv ?? []
  return (
    <div className="lab find-lab">
      <div className="lab-col">
        <div className="chips">
          {FPRE.map(([l, v]) => (
            <button key={l} className="chip-btn" onClick={() => setF((o) => ({ ...o, names: '', type: '', minSize: '', maxSize: '', olderDays: '', newerDays: '', user: '', perm: '', maxDepth: '', empty: false, nouser: false, ...Object.fromEntries(Object.entries(v).map(([k, x]) => [k, typeof x === 'string' ? x : x])) }))}>{l}</button>
          ))}
        </div>
        <div className="form-grid">
          <label className="field"><span>Dónde buscar</span><input className="mono" value={f.paths} onChange={(e) => set('paths', e.target.value)} /></label>
          <label className="field"><span>Nombre (coma = varios)</span><input className="mono" value={f.names} onChange={(e) => set('names', e.target.value)} placeholder="*.log, *.bak" /></label>
          <label className="field"><span>Tipo</span><select value={f.type} onChange={(e) => set('type', e.target.value)}><option value="">cualquiera</option><option value="f">archivos</option><option value="d">carpetas</option><option value="l">enlaces</option></select></label>
          <label className="field"><span>Tamaño mínimo</span><input className="mono" value={f.minSize} onChange={(e) => set('minSize', e.target.value)} placeholder="10M" /></label>
          <label className="field"><span>Tamaño máximo</span><input className="mono" value={f.maxSize} onChange={(e) => set('maxSize', e.target.value)} placeholder="2G" /></label>
          <label className="field"><span>Sin modificar hace más de (días)</span><input className="mono" inputMode="numeric" value={f.olderDays} onChange={(e) => set('olderDays', e.target.value)} /></label>
          <label className="field"><span>Modificado hace menos de (días)</span><input className="mono" inputMode="numeric" value={f.newerDays} onChange={(e) => set('newerDays', e.target.value)} /></label>
          <label className="field"><span>Usuario propietario</span><input className="mono" value={f.user} onChange={(e) => set('user', e.target.value)} /></label>
          <label className="field"><span>Permisos</span><input className="mono" value={f.perm} onChange={(e) => set('perm', e.target.value)} placeholder="644 · -0002 · /4000" /></label>
          <label className="field"><span>Profundidad máx.</span><input className="mono" inputMode="numeric" value={f.maxDepth} onChange={(e) => set('maxDepth', e.target.value)} /></label>
        </div>
        <div className="toggles">
          <label><input type="checkbox" checked={f.oneFs} onChange={(e) => set('oneFs', e.target.checked)} /> un solo disco (-xdev)</label>
          <label><input type="checkbox" checked={f.empty} onChange={(e) => set('empty', e.target.checked)} /> vacíos</label>
          <label><input type="checkbox" checked={f.nouser} onChange={(e) => set('nouser', e.target.checked)} /> huérfanos</label>
        </div>
      </div>
      <div className="lab-col out">
        {res.error ? <div className="risk">⛔ {res.error}</div> : (
          <>
            <div className="cmdline mono" aria-label="Comando generado">
              <span className="t-o">$</span>{' '}
              {tokens.map((t, i) => (
                <motion.span key={i + t} layout className={`tok ${t.startsWith('-') && t !== '-print' ? 'flag' : t === 'find' ? 'bin' : t === '(' || t === ')' ? 'par' : ''}`} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}>{/^[A-Za-z0-9_@%+=:,./-]+$/.test(t) ? t : `'${t}'`} </motion.span>
              ))}
            </div>
            <CopyBtn text={res.text} label="copiar comando" />
            <h4 className="mono dim">en cristiano</h4>
            <ul className="explain">{res.why.map((l) => <li key={l}>{l}</li>)}</ul>
            <p className="fine">Es exactamente el comando que construye la herramienta (y la prueba técnica de la web lo ejecuta contra <code>find</code> real).</p>
          </>
        )}
      </div>
    </div>
  )
}

/* ============================================================== ESTADO */
export function StatusLab() {
  const [pw, setPw] = useState('$y$j9T$hash')
  const [exp, setExp] = useState('never')
  const [shell, setShell] = useState('/bin/bash')
  const today = epochDays()
  const expire = { never: null, past: today - 30, one: 1, future: today + 400 }[exp]
  const st = userStatus({ pw, expire, shell, todayDays: today })
  const info = {
    activa: ['ok', 'Puede iniciar sesión con contraseña (y con SSH).'],
    bloqueada: ['bad', 'No puede entrar. Se desbloquea con «users unlock».'],
    expirada: ['warn', 'La fecha de expiración ya pasó. Cambia la fecha en Modificar › caducidad.'],
    'SIN CLAVE': ['bad', '¡Peligro! Campo de contraseña vacío en /etc/shadow: es el hallazgo más grave de la auditoría.'],
    'sin login': ['mute', 'Cuenta de servicio: su shell no permite sesión interactiva.'],
    'sin clave': ['mute', 'No tiene contraseña válida: solo podría entrar con clave SSH.'],
  }[st]
  const locked = st === 'bloqueada'
  return (
    <div className="lab status-lab">
      <div className="lab-col">
        <p className="fine">Así decide la herramienta el estado de una cuenta leyendo <code>/etc/shadow</code>. Cambia los campos y míralo.</p>
        <label className="field"><span>Campo de contraseña (shadow)</span>
          <select value={pw} onChange={(e) => setPw(e.target.value)}>
            <option value="$y$j9T$hash">$y$j9T$… (hash válido)</option><option value="!$y$j9T$hash">!$y$j9T$… (hash con «!» delante)</option>
            <option value="!">! (sin contraseña asignada)</option><option value="*">* (sin acceso por contraseña)</option><option value="">(vacío)</option>
          </select></label>
        <label className="field"><span>Expiración de la cuenta</span>
          <select value={exp} onChange={(e) => setExp(e.target.value)}>
            <option value="never">nunca</option><option value="future">dentro de más de un año</option><option value="past">hace 30 días</option><option value="one">día 1 (2-ene-1970) = bloqueo total</option>
          </select></label>
        <label className="field"><span>Shell</span>
          <select value={shell} onChange={(e) => setShell(e.target.value)}><option value="/bin/bash">/bin/bash</option><option value="/usr/sbin/nologin">/usr/sbin/nologin</option></select></label>
        <div className="cli-line mono"><code><span className="t-o">$</span> usermod -L -e 1 NOMBRE</code><CopyBtn text="usermod -L -e 1 NOMBRE" /></div>
        <p className="fine">«Bloqueo total»: <code>-L</code> pone «!» al hash y <code>-e 1</code> expira la cuenta, así también se corta SSH por clave (que <code>-L</code> solo no impide).</p>
      </div>
      <div className="lab-col out center">
        <svg viewBox="0 0 120 130" className={`lock ${locked ? 'closed' : 'open'}`} aria-hidden>
          <motion.path d="M35 60 V40 a25 25 0 0 1 50 0 V60" fill="none" strokeWidth="9" strokeLinecap="round" animate={{ d: locked ? 'M35 60 V40 a25 25 0 0 1 50 0 V60' : 'M35 52 V36 a25 25 0 0 1 50 -4 V40' }} transition={{ duration: 0.5, ease }} />
          <rect x="20" y="58" width="80" height="62" rx="12" /><circle cx="60" cy="86" r="8" className="hole" /><rect x="57" y="90" width="6" height="16" rx="3" className="hole" />
        </svg>
        <motion.div key={st} className={`status-badge s-${info[0]}`} initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} transition={{ type: 'spring', stiffness: 420, damping: 18 }}>{st}</motion.div>
        <p className="status-why">{info[1]}</p>
      </div>
    </div>
  )
}

/* ================================================================ AUDIT */
const FINDS = [
  ['critico', 'Cuentas SIN contraseña'], ['critico', 'Permisos abiertos en /etc/shadow'], ['critico', 'SETUID en /tmp'], ['alto', 'Reglas sudo NOPASSWD'], ['alto', 'SSH permite root'],
  ['alto', 'Home de usuario en 777'], ['medio', 'Sin firewall activo'], ['medio', 'Muchos intentos SSH fallidos'], ['medio', 'Disco / al 92 %'], ['bajo', 'Contraseñas que nunca caducan'],
  ['bajo', 'Usuarios sin carpeta personal'], ['info', 'Administradores listados'],
]
export function AuditLab() {
  const [on, setOn] = useState(() => new Set([3, 9, 11]))
  const list = FINDS.map(([sev, t]) => ({ sev, t }))
  const sel = list.filter((_, i) => on.has(i))
  const { pts, grade } = score(sel)
  const C = 2 * Math.PI * 70
  const col = pts >= 75 ? 'var(--lime)' : pts >= 50 ? 'var(--amber)' : 'var(--red)'
  const toggle = (i) => setOn((s) => { const n = new Set(s); n.has(i) ? n.delete(i) : n.add(i); return n })
  const W = { critico: -20, alto: -10, medio: -5, bajo: -2, info: 0 }
  return (
    <div className="lab audit-lab">
      <div className="lab-col">
        <p className="fine">Marca hallazgos y mira cómo cambia la nota. Misma fórmula que el código: se parte de 100 y se resta por gravedad.</p>
        <div className="find-list">
          {list.map((f, i) => (
            <button key={f.t} className={`fnd sev-${f.sev} ${on.has(i) ? 'on' : ''}`} aria-pressed={on.has(i)} onClick={() => toggle(i)}>
              <span className="sevtag mono">{f.sev}</span><span>{f.t}</span><b className="mono">{W[f.sev]}</b>
            </button>
          ))}
        </div>
      </div>
      <div className="lab-col out center">
        <svg viewBox="0 0 180 180" className="dial" role="img" aria-label={`Puntuación ${pts} de 100, nota ${grade}`}>
          <circle cx="90" cy="90" r="70" className="dial-bg" />
          <motion.circle cx="90" cy="90" r="70" className="dial-fg" style={{ stroke: col }} strokeDasharray={C} animate={{ strokeDashoffset: C * (1 - pts / 100) }} transition={{ duration: 0.8, ease }} transform="rotate(-90 90 90)" />
          <text x="90" y="92" textAnchor="middle" className="dial-n">{pts}</text>
          <text x="90" y="116" textAnchor="middle" className="dial-s">de 100</text>
        </svg>
        <motion.div key={grade} className="grade" style={{ color: col }} initial={{ scale: 0.4, rotate: -20, opacity: 0 }} animate={{ scale: 1, rotate: 0, opacity: 1 }} transition={{ type: 'spring', stiffness: 300, damping: 14 }}>{grade}</motion.div>
        <p className="fine">A ≥ 90 · B ≥ 75 · C ≥ 60 · D ≥ 40 · E</p>
      </div>
    </div>
  )
}

/* ================================================================== DISCO */
export function DiskLab() {
  const [mounts, setMounts] = useState([{ m: '/', total: 100, pct: 72 }, { m: '/home', total: 500, pct: 88 }, { m: '/var', total: 50, pct: 94 }])
  const [freed, setFreed] = useState({})
  const CAND = [['journal', 'Registros del sistema (journal)', 4], ['apt', 'Caché de paquetes', 3], ['tmp', 'Temporales antiguos', 1.5], ['logs', 'Logs rotados', 0.8]]
  const pctOf = (x) => Math.max(0, x.pct - Object.values(freed).reduce((a, g) => a + (g / x.total) * 100 * (x.m === '/var' ? 1 : 0.15), 0))
  const color = (p) => (p >= 90 ? 'var(--red)' : p >= 75 ? 'var(--amber)' : 'var(--lime)')
  return (
    <div className="lab disk-lab">
      <div className="lab-col">
        <p className="fine">Mueve los deslizadores: las barras y los avisos usan los mismos umbrales (75 % amarillo, 90 % rojo) que la herramienta.</p>
        {mounts.map((x, i) => {
          const p = pctOf(x)
          return (
            <div className="dk" key={x.m}>
              <div className="dk-top mono"><b>{x.m}</b><span>{(x.total * p / 100).toFixed(0)} / {x.total} GiB</span></div>
              <div className="dk-bar"><motion.i animate={{ width: `${p}%`, background: color(p) }} transition={{ duration: 0.5, ease }} /></div>
              <input type="range" min="1" max="99" value={x.pct} aria-label={`Uso de ${x.m}`} onChange={(e) => setMounts((ms) => ms.map((y, j) => (j === i ? { ...y, pct: +e.target.value } : y)))} />
              {p >= 90 && <div className="risk">▲ ¡{x.m} casi lleno! Usa «Limpieza» o «Qué ocupa el espacio».</div>}
            </div>
          )
        })}
      </div>
      <div className="lab-col">
        <h4 className="mono dim">limpieza segura (ejemplo)</h4>
        <ul className="clean">
          {CAND.map(([k, t, g]) => (
            <li key={k}>
              <span>{t}</span><b className="mono">{g} GiB</b>
              <button className={`mini ${freed[k] ? 'done' : ''}`} onClick={() => setFreed((f) => (f[k] ? Object.fromEntries(Object.entries(f).filter(([a]) => a !== k)) : { ...f, [k]: g }))}>{freed[k] ? '✔ aplicada' : 'limpiar'}</button>
            </li>
          ))}
        </ul>
        <p className="fine">En la herramienta cada limpieza aplica un comando concreto (<code>journalctl --vacuum-size=200M</code>, <code>apt-get clean</code>, <code>find /tmp -atime +7 -delete</code>…) y calcula el espacio que de verdad se recupera.</p>
        <div className="cli-line mono"><code><span className="t-o">$</span> linuxadmin disk cleanup</code><CopyBtn text="linuxadmin disk cleanup" /></div>
      </div>
    </div>
  )
}
