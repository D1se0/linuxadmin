import React, { useMemo, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { CopyBtn, CountUp, Marquee, Reveal, Tilt, ease } from './ui.jsx'
import { Terminal } from './Terminal.jsx'
import { cliCommands, globalFlags } from '../data/cli.js'
import { distros } from '../data/distros.js'
import { roadmap, stages, changelog } from '../data/roadmap.js'
import { suites, bugs } from '../data/testing.js'
import { faq } from '../data/faq.js'

/* ----------------------------------------------------------- Inicio rápido */
const installScript = [
  { cmd: 'git clone <repositorio> && cd toolAdministrateSystem', out: ["{d:Cloning into 'toolAdministrateSystem'…}"], pause: 700 },
  { cmd: 'python3 --version', out: ['Python 3.12.3  {d:(vale cualquier 3.8+; sin pip install)}'], pause: 700 },
  { cmd: 'python3 linuxadmin.py --dry-run distros', out: ['{g:✔} Detectado: Ubuntu 24.04.3 LTS → familia {b:debian}', '  Gestor de paquetes   apt-get', '  Grupo de administradores   sudo'], pause: 1400 },
  { cmd: 'sudo python3 linuxadmin.py', out: ['╭─ Compatibilidad ───────────────╮', '│ Sistema detectado: {b:Ubuntu 24.04} → {g:SOPORTADO ✔} │', '╰────────────────────────────────╯', '{c:  1) ✦ Asistentes    2) 👤 Usuarios   3) 👥 Grupos …}'], pause: 2200 },
]
const STEPS = [
  ['Descarga', 'Clona el repositorio o copia la carpeta. No hay que instalar nada: solo usa la librería estándar de Python y los comandos de tu sistema.', 'git clone <repositorio>'],
  ['Prueba sin riesgo', 'Con --dry-run todo se simula: ves qué haría y queda registrado como [SIMULADO], pero no cambia nada.', 'python3 linuxadmin.py --dry-run'],
  ['Ábrelo con sudo', 'Para modificar el sistema y leer /etc/shadow hacen falta permisos. Si lo lanzas sin ellos, te ofrece reiniciar con sudo.', 'sudo python3 linuxadmin.py'],
  ['Elige con números', 'Escribe el número de la opción y Enter. 0 vuelve, q sale, ? ayuda y «<» cancela cualquier pregunta sin cambiar nada.', ''],
  ['Empieza por un asistente', 'El menú 1 resuelve las tareas más habituales de principio a fin: nuevo empleado, baja, «no puedo entrar», disco lleno.', ''],
]
export function QuickStart() {
  return (
    <div className="qs">
      <ol className="steps">
        {STEPS.map(([t, d, c], i) => (
          <Reveal as="li" key={t} delay={i * 0.07} className="step">
            <span className="step-n mono">{i + 1}</span>
            <div><h4>{t}</h4><p>{d}</p>{c && <div className="cli-line mono"><code><span className="t-o">$</span> {c}</code><CopyBtn text={c} /></div>}</div>
          </Reveal>
        ))}
      </ol>
      <Reveal delay={0.1}><Terminal script={installScript} title="primer arranque" height="19rem" /></Reveal>
    </div>
  )
}

export function MenuMock() {
  const items = [['✦', 'Asistentes', 'tareas guiadas: nuevo empleado, disco lleno…'], ['👤', 'Usuarios', 'crear, bloquear, eliminar, contraseñas, sudo, SSH'], ['👥', 'Grupos', ''], ['📦', 'Importación masiva (CSV)', 'crea cientos de usuarios de golpe'], ['🔒', 'Permisos y propietarios', 'editor visual, ACL, plantillas'], ['💽', 'Discos y almacenamiento', 'espacio, montajes, SMART, limpieza'], ['🔎', 'Buscador de archivos', 'tamaño, fecha, tipo, dueño, duplicados…'], ['🛡', 'Auditoría de seguridad', 'puntuación y correcciones'], ['⚙', 'Sistema', 'procesos, servicios, red, paquetes'], ['📊', 'Informes', 'HTML, Markdown, JSON, CSV'], ['🧪', 'Laboratorio de pruebas', 'usuarios aleatorios, escenarios'], ['↩', 'Copias de seguridad / Deshacer', ''], ['❓', 'Ayuda y distribuciones soportadas', '']]
  return (
    <Tilt className="menumock mono" max={5}>
      <div className="mm-panel"><b>blue-team</b> · Ubuntu 24.04.3 LTS · kernel 6.8 · up 2 h<br />Usuarios: <b>3</b> normales (0 bloqueados) · Memoria <span className="t-g">████████</span><span className="dim">░░░░░░</span> · Carga 0.12<br />/ <span className="t-y">██████████████</span><span className="dim">░░░░░░</span> 4.2 GiB libres</div>
      <div className="mm-title">▌▌ MENÚ PRINCIPAL</div>
      {items.map(([ic, t, d], i) => (
        <motion.div key={t} className="mm-row" initial={{ opacity: 0, x: -14 }} whileInView={{ opacity: 1, x: 0 }} viewport={{ once: true }} transition={{ delay: i * 0.04, ease }}>
          <b className="t-c">{String(i + 1).padStart(2)}</b>) <b>{ic} {t}</b> {d && <span className="dim"> – {d}</span>}
        </motion.div>
      ))}
      <div className="mm-foot"><b className="t-y"> 0</b>) Salir <span className="dim">     ?) ayuda   q) salir</span></div>
    </Tilt>
  )
}

/* ------------------------------------------------------------ Seguridad */
const SHIELDS = [
  ['◐', 'Modo simulación', '--dry-run muestra y registra cada comando como [SIMULADO] sin ejecutarlo.'],
  ['↺', 'Copia antes de cada cambio', 'Snapshot tar.gz (600) de cuentas y config; restaurable con validación y otra copia previa.'],
  ['⌨', 'Confirmaciones escritas', 'Eliminar exige escribir ELIMINAR, borrar BORRAR y formatear el nombre del dispositivo. --yes nunca las salta.'],
  ['⛨', 'Protecciones fijas', 'No toca root, ni tu cuenta, ni cuentas de sistema (sin --force), ni el disco del sistema y todos sus hijos, ni swap.'],
  ['⛓', 'Recursión acotada', 'chmod/chown/plantillas recursivos están bloqueados sobre /, /etc, /usr, /bin, /boot, /var, /home…'],
  ['✎', 'sudoers validado', 'Cada regla se escribe en un temporal y se valida con visudo -cf antes de instalarla (0440).'],
  ['⌀', 'Sin shell', 'Los comandos se ejecutan con listas de argumentos (no cadenas de shell): nombres con ; $() o espacios no inyectan nada.'],
  ['☰', 'Registro de auditoría', 'Cada acción queda en /var/log/linuxadmin.log con fecha y usuario real (incluso bajo sudo); las contraseñas nunca se escriben.'],
]
export function Safety() {
  return (
    <div className="shields">
      {SHIELDS.map(([g, t, d], i) => (
        <Reveal key={t} delay={(i % 4) * 0.07}>
          <Tilt className="shield"><span className="shield-g" aria-hidden>{g}</span><h4>{t}</h4><p>{d}</p></Tilt>
        </Reveal>
      ))}
    </div>
  )
}

/* ------------------------------------------------------------------ CLI */
const GROUPS = [['todos', 'todos'], ['general', 'general'], ['usuarios', 'usuarios'], ['masiva', 'masiva'], ['archivos', 'archivos'], ['discos', 'discos'], ['seguridad', 'seguridad'], ['lab', 'laboratorio'], ['copias', 'copias']]
export function CliRef() {
  const [g, setG] = useState('todos')
  const [q, setQ] = useState('')
  const rows = useMemo(() => cliCommands.filter((c) => (g === 'todos' || c.group === g) && (!q || `${c.cmd} ${c.args} ${c.does}`.toLowerCase().includes(q.toLowerCase()))), [g, q])
  return (
    <div className="cliref">
      <div className="cli-tools">
        <div className="chips">{GROUPS.map(([k, l]) => <button key={k} className={`chip-btn ${g === k ? 'on' : ''}`} onClick={() => setG(k)}>{l}</button>)}</div>
        <input type="search" className="mono" placeholder="filtrar comandos…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filtrar comandos" />
      </div>
      <div className="cli-rows">
        <AnimatePresence initial={false}>
          {rows.map((c) => (
            <motion.div layout key={c.cmd} className="cli-row" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.97 }} transition={{ duration: 0.3, ease }}>
              <code className="mono"><span className="t-o">$</span> {c.root && <span className="t-y">sudo </span>}linuxadmin {c.cmd} <span className="dim">{c.args}</span></code>
              <p>{c.does}</p>
              <CopyBtn text={`${c.root ? 'sudo ' : ''}linuxadmin ${c.cmd} ${c.args}`.trim()} />
            </motion.div>
          ))}
        </AnimatePresence>
        {!rows.length && <p className="empty">Sin coincidencias.</p>}
      </div>
      <h4 className="mono dim gf-h">flags globales · valen en cualquier posición</h4>
      <div className="gflags">{globalFlags.map(([f, d]) => <div key={f}><code className="mono">{f}</code><span>{d}</span></div>)}</div>
    </div>
  )
}

/* -------------------------------------------------------------- Distros */
const BADGE = { tested: ['PROBADO', 'b-ok'], supported: ['SOPORTADO · sin probar en vivo', 'b-sup'], basic: ['BÁSICO', 'b-basic'], partial: ['PARCIAL', 'b-part'] }
export function Distros() {
  return (
    <div className="distros">
      <div className="legend fine"><b>Honestidad ante todo:</b> la suite de 163 pruebas se ha ejecutado solo en Ubuntu 24.04. En el resto de familias la herramienta usa los mismos comandos estándar (<code>useradd</code>, <code>chage</code>, <code>find</code>…) y la detección está verificada con 23 ficheros <code>os-release</code>, pero no se ha probado en vivo. La hoja de ruta incluye una matriz de contenedores para cambiar eso.</div>
      <div className="dgrid">
        {distros.map((d, i) => (
          <Reveal key={d.fam} delay={(i % 4) * 0.06}>
            <Tilt className={`dcard ${d.status}`}>
              <span className={`badge ${BADGE[d.status][1]}`}>{BADGE[d.status][0]}</span>
              <h4>{d.name}</h4>
              <dl className="mono"><div><dt>paquetes</dt><dd>{d.pm}</dd></div><div><dt>admin</dt><dd>{d.admin}</dd></div></dl>
              <p>{d.note}</p>
            </Tilt>
          </Reveal>
        ))}
      </div>
      <p className="fine">¿Distro no listada? Se usan los comandos estándar y la herramienta avisa: «familia no reconocida: modo genérico». La detección lee <code>ID</code> e <code>ID_LIKE</code> de <code>/etc/os-release</code>.</p>
    </div>
  )
}

/* ---------------------------------------------------------------- Tests */
export function Testing() {
  const total = suites.reduce((a, s) => a + s.count, 0)
  return (
    <div className="testing">
      <div className="t-hero">
        <div className="t-big"><CountUp to={total} /><span>pruebas</span></div>
        <div className="t-ok mono"><i /> 163 passed · 0 failed</div>
      </div>
      <div className="suites">
        {suites.map((s, i) => (
          <Reveal key={s.name} delay={i * 0.1} className="suite">
            <div className="suite-top"><h4>{s.name}</h4><b className="mono"><CountUp to={s.count} /></b></div>
            <div className="suite-bar"><motion.i initial={{ width: 0 }} whileInView={{ width: `${(s.count / 94) * 100}%` }} viewport={{ once: true }} transition={{ duration: 1.1, ease, delay: 0.2 }} /></div>
            <p>{s.desc}</p>
          </Reveal>
        ))}
      </div>
      <h3 className="sub-h">Bugs reales que cazaron las pruebas</h3>
      <p className="fine">No es marketing: estos fallos existieron en versiones intermedias y solo salieron al ejecutar la herramienta contra un sistema de verdad.</p>
      <div className="bugs">
        {bugs.map((b, i) => (
          <Reveal key={b.what} delay={(i % 3) * 0.06} className="bug">
            <span className="bug-n mono">#{String(i + 1).padStart(2, '0')}</span>
            <h5>{b.what}</h5>
            <p><b>Causa:</b> {b.why}</p>
            <p className="fix"><b>Arreglo:</b> {b.fix}</p>
          </Reveal>
        ))}
      </div>
      <div className="cli-line mono"><code><span className="t-o">$</span> sudo python3 -m unittest discover -s tests -t .</code><CopyBtn text="sudo python3 -m unittest discover -s tests -t ." /></div>
      <p className="fine">Todo lo que crean las pruebas lleva prefijo <code>lat_</code> y se elimina al empezar y al terminar (incluidos discos loop, montajes y reglas de sudoers).</p>
    </div>
  )
}

/* -------------------------------------------------------------- Roadmap */
export function Roadmap() {
  const tags = useMemo(() => ['todas', ...new Set(roadmap.flatMap((r) => r.tags))], [])
  const [tag, setTag] = useState('todas')
  const [open, setOpen] = useState(null)
  const dots = (n) => Array.from({ length: 5 }, (_, i) => <i key={i} className={i < n ? 'on' : ''} />)
  return (
    <div className="roadmap">
      <div className="road-note fine"><b>Importante:</b> nada de esta sección está implementado todavía. Son propuestas ordenadas por probabilidad; «esfuerzo» e «impacto» son estimaciones mías, no compromisos.</div>
      <div className="chips">{tags.map((t) => <button key={t} className={`chip-btn ${tag === t ? 'on' : ''}`} onClick={() => setTag(t)}>{t}</button>)}</div>
      <div className="cols3">
        {Object.entries(stages).map(([k, st]) => (
          <div className="rcol" key={k}>
            <div className="rcol-h"><h4>{st.label}</h4><span className="mono dim">{st.blurb}</span></div>
            <AnimatePresence initial={false}>
              {roadmap.filter((r) => r.stage === k && (tag === 'todas' || r.tags.includes(tag))).map((r) => (
                <motion.article layout key={r.id} className={`rcard ${open === r.id ? 'open' : ''}`} initial={{ opacity: 0, scale: 0.94 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.94 }} transition={{ duration: 0.35, ease }}>
                  <button onClick={() => setOpen(open === r.id ? null : r.id)} aria-expanded={open === r.id}>
                    <h5>{r.title}</h5>
                    <div className="rmeta mono"><span>esfuerzo <span className="dots e">{dots(r.effort)}</span></span><span>impacto <span className="dots">{dots(r.impact)}</span></span></div>
                  </button>
                  <AnimatePresence initial={false}>
                    {open === r.id && (
                      <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="rbody">
                        <p>{r.why}</p><div className="chips">{r.tags.map((t) => <span className="tag" key={t}>{t}</span>)}</div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                </motion.article>
              ))}
            </AnimatePresence>
          </div>
        ))}
      </div>
      <h3 className="sub-h">Historial de versiones</h3>
      <div className="timeline">
        {changelog.map((c) => (
          <Reveal key={c.v} className="tl-item">
            <div className="tl-dot" /><div><div className="mono"><b>v{c.v}</b> <span className="dim">· {c.when}</span></div><h5>{c.title}</h5><ul>{c.items.map((x) => <li key={x}>{x}</li>)}</ul></div>
          </Reveal>
        ))}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ FAQ */
export function Faq() {
  const [open, setOpen] = useState(0)
  return (
    <div className="faq">
      {faq.map(([q, a], i) => (
        <div key={q} className={`faq-i ${open === i ? 'open' : ''}`}>
          <button onClick={() => setOpen(open === i ? -1 : i)} aria-expanded={open === i}><span className="mono">{String(i + 1).padStart(2, '0')}</span>{q}<i aria-hidden>{open === i ? '−' : '+'}</i></button>
          <AnimatePresence initial={false}>
            {open === i && <motion.p initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.35, ease }}>{a}</motion.p>}
          </AnimatePresence>
        </div>
      ))}
    </div>
  )
}

export function Footer() {
  const repo = import.meta.env.VITE_REPO_URL
  return (
    <footer className="footer">
      <Marquee speed={38} items={['exit 0', 'sudo make me a sandwich', 'rm -rf miedo/', 'chmod +x valentía', 'ssh futuro@mejor', 'echo "gracias"']} />
      <div className="wrap foot-in">
        <button className="exit mono" onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}>exit 0 <span aria-hidden>↑</span></button>
        <p className="mono dim">LinuxAdmin 1.0.0 · hecho con Python, React y mucho café · las salidas de ejemplo de la web son ilustrativas{repo && <> · <a href={repo}>repositorio</a></>}</p>
      </div>
    </footer>
  )
}
