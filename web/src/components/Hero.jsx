import React, { useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion'
import { CountUp, Magnetic, Marquee, ease } from './ui.jsx'
import { Terminal } from './Terminal.jsx'

const heroScript = [
  { cmd: 'sudo linuxadmin users create ana --generate --sudo', out: ["{g:✔} Usuario 'ana' creado (UID 1002)", '  contraseña: {y:73xsZUN-U&m&arA#}  {d:(se muestra una sola vez)}'], pause: 1400 },
  { cmd: 'linuxadmin find /var --min-size 500M --show-command', out: ['{d:find /var -xdev -size +524287999c -print}', '{c:4} resultados · {b:3.2 GiB} en total'], pause: 1300 },
  { cmd: 'sudo linuxadmin bulk import alumnos.csv', out: ['{g:✔} 121/121 creados', '  resultado con contraseñas → {y:alumnos_resultado.csv} {d:(600)}'], pause: 1400 },
  { cmd: 'sudo linuxadmin audit --quick', out: ['{b:Puntuación de seguridad:} {g:83/100}  Nota {g:B}', '{r:ALTO} Reglas sudo sin contraseña (NOPASSWD)'], pause: 1500 },
]

const SECRET = ['drwxr-xr-x', '-rw-------', 'drwxrws---', '-rwsr-xr-x', 'lrwxrwxrwx', '-rw-r-----', 'drwxrwxrwt', '-rwxr-xr-x']
const NAMES = ['shadow', 'sudoers.d', '.ssh', 'authorized_keys', 'passwd', 'gshadow', 'fstab', 'crontab', 'id_ed25519', 'home', 'srv', 'var', 'tmp', 'boot', 'root', 'cron.d']

function SecretLayer() {
  const text = useMemo(() => {
    const rows = []
    for (let i = 0; i < 26; i++) {
      let line = ''
      for (let j = 0; j < 4; j++) line += `${SECRET[(i * 3 + j * 5) % SECRET.length]} ${(i * 7 + j) % 9 + 1} root ${NAMES[(i * 5 + j * 3) % NAMES.length].padEnd(16)}`
      rows.push(line)
    }
    return rows.join('\n')
  }, [])
  return <pre className="secret mono" aria-hidden>{text}</pre>
}

function BigTitle() {
  const reduce = useReducedMotion()
  const box = useRef(null)
  const letters = useRef([])
  const ptr = useRef({ x: -9999, y: -9999, active: false })
  useEffect(() => {
    const el = box.current
    if (!el) return
    let raf, t0 = performance.now()
    const set = (n, w, s) => { n.style.fontWeight = w; n.style.fontStretch = `${s}%` }
    const onMove = (e) => { ptr.current = { x: e.clientX, y: e.clientY, active: true } }
    const onLeave = () => { ptr.current.active = false }
    window.addEventListener('pointermove', onMove, { passive: true })
    window.addEventListener('pointerleave', onLeave)
    const loop = (now) => {
      const t = (now - t0) / 1000
      letters.current.forEach((n, i) => {
        if (!n) return
        let w = 480 + Math.sin(t * 1.3 + i * 0.7) * 120
        let s = 88 + Math.sin(t * 1.1 + i * 0.5) * 8
        if (ptr.current.active) {
          const r = n.getBoundingClientRect()
          const d = Math.hypot(ptr.current.x - (r.left + r.width / 2), ptr.current.y - (r.top + r.height / 2))
          const k = Math.max(0, 1 - d / 320)
          w = w + (800 - w) * k
          s = s + (100 - s) * k
        }
        set(n, w.toFixed(0), s.toFixed(1))
      })
      raf = requestAnimationFrame(loop)
    }
    if (!reduce) raf = requestAnimationFrame(loop)
    else letters.current.forEach((n) => n && set(n, 700, 100))
    return () => { cancelAnimationFrame(raf); window.removeEventListener('pointermove', onMove); window.removeEventListener('pointerleave', onLeave) }
  }, [reduce])
  let idx = 0
  const word = (w, cls) => (
    <div className={`hero-word ${cls}`}>
      {[...w].map((ch) => {
        const i = idx++
        return (
          <span className="hl-mask" key={i}>
            <motion.span
              className="hl"
              ref={(n) => (letters.current[i] = n)}
              initial={reduce ? false : { y: '105%' }}
              animate={{ y: '0%' }}
              transition={{ duration: 0.9, delay: 0.15 + i * 0.06, ease }}
            >
              {ch}
            </motion.span>
          </span>
        )
      })}
    </div>
  )
  return (
    <h1 className="hero-title" ref={box} aria-label="LinuxAdmin">
      {word('LINUX', 'w1')}
      {word('ADMIN', 'w2')}
    </h1>
  )
}

export function IndexMenu({ sections }) {
  const [open, setOpen] = useState(false)
  useEffect(() => {
    const k = (e) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', k)
    document.body.style.overflow = open ? 'hidden' : ''
    return () => window.removeEventListener('keydown', k)
  }, [open])
  const go = (id) => {
    setOpen(false)
    setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' }), 380)
  }
  return (
    <>
      <button className="index-btn mono" onClick={() => setOpen(true)} aria-expanded={open} aria-controls="index-overlay">
        <span aria-hidden>ls /</span><span className="sr">Abrir índice</span>
      </button>
      <AnimatePresence>
        {open && (
          <motion.nav id="index-overlay" className="index-overlay" aria-label="Índice"
            initial={{ clipPath: 'circle(0% at 40px 40px)' }} animate={{ clipPath: 'circle(150% at 40px 40px)' }} exit={{ clipPath: 'circle(0% at 40px 40px)' }}
            transition={{ duration: 0.7, ease: [0.76, 0, 0.24, 1] }}>
            <button className="index-close mono" onClick={() => setOpen(false)}>cerrar ✕ <span className="dim">esc</span></button>
            <div className="index-list mono">
              <div className="dim index-head">total {sections.length}</div>
              {sections.map((s, i) => (
                <motion.button key={s.id} className="index-row" onClick={() => go(s.id)}
                  initial={{ opacity: 0, x: -30 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.25 + i * 0.035, duration: 0.5, ease }}>
                  <span className="perm dim">{s.perm}</span>
                  <span className="num dim">{String(i + 1).padStart(2, '0')}</span>
                  <span className="name">{s.label}/</span>
                  <span className="desc dim">{s.desc}</span>
                </motion.button>
              ))}
            </div>
          </motion.nav>
        )}
      </AnimatePresence>
    </>
  )
}

export function Hero() {
  const ref = useRef(null)
  const [pos, setPos] = useState({ x: 50, y: 40 })
  const onMove = (e) => {
    const r = ref.current.getBoundingClientRect()
    ref.current.style.setProperty('--mx', `${e.clientX - r.left}px`)
    ref.current.style.setProperty('--my', `${e.clientY - r.top}px`)
  }
  return (
    <header className="hero" ref={ref} onPointerMove={onMove} id="inicio" data-path="/">
      <SecretLayer />
      <div className="hero-glow" aria-hidden />
      <div className="wrap hero-grid">
        <div className="hero-copy">
          <motion.div className="hero-eyebrow mono" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
            <span className="dot" /> v1.0.0 · Python 3 · sin dependencias · 163 pruebas en verde
          </motion.div>
          <BigTitle />
          <motion.p className="hero-sub" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.9, duration: 0.8, ease }}>
            Administra <b>usuarios</b>, <b>permisos</b>, <b>discos</b> y <b>seguridad</b> en cualquier Linux con menús visuales que
            entiende hasta quien nunca abrió una terminal… y con comandos limpios para quien vive en ella.
          </motion.p>
          <motion.div className="hero-cta" initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 1.05, duration: 0.8, ease }}>
            <Magnetic href="#inicio-rapido" className="btn primary">Empezar en 30 s <i aria-hidden>↓</i></Magnetic>
            <Magnetic href="#explorador" className="btn ghost">Ver todo lo que hace</Magnetic>
          </motion.div>
        </div>
        <motion.div className="hero-term" initial={{ opacity: 0, x: 40, rotate: 1.5 }} animate={{ opacity: 1, x: 0, rotate: 0 }} transition={{ delay: 1.1, duration: 0.9, ease }}>
          <Terminal script={heroScript} title="sesión de ejemplo" height="15.5rem" />
          <div className="hero-hint mono dim">↑ ejemplos reales de uso (salidas ilustrativas)</div>
        </motion.div>
      </div>
      <div className="hero-stats wrap">
        {[[13, 'módulos de menú'], [6, 'asistentes guiados'], [17, 'comprobaciones de seguridad'], [14, 'columnas del CSV masivo'], [163, 'pruebas automáticas']].map(([n, l], i) => (
          <motion.div className="stat" key={l} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 1.3 + i * 0.08 }}>
            <b className="stat-n"><CountUp to={n} /></b><span>{l}</span>
          </motion.div>
        ))}
      </div>
      <div className="hero-mq">
        <Marquee speed={55} items={['useradd', 'chage', 'find -size', 'setfacl', 'visudo -cf', 'lsblk', 'chmod 02770', 'usermod -L -e 1', 'findmnt --verify', 'losetup', 'chpasswd', 'journalctl --vacuum-size']} />
      </div>
      <div className="scroll-cue mono" aria-hidden>desciende ↓</div>
    </header>
  )
}
