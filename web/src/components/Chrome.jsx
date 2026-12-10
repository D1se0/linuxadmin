import React, { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion, useScroll, useSpring, useTransform } from 'framer-motion'

/** Cursor de bloque (█) que sigue al puntero y crece sobre elementos interactivos. */
export function BlockCursor() {
  const ref = useRef(null)
  const reduce = useReducedMotion()
  useEffect(() => {
    if (reduce || !window.matchMedia('(pointer: fine)').matches) return
    const el = ref.current
    let x = -100, y = -100, cx = -100, cy = -100, raf
    const move = (e) => {
      x = e.clientX; y = e.clientY
      const t = e.target
      const hot = t.closest && t.closest('a,button,input,textarea,select,summary,[role=button],.hot,label')
      el.classList.toggle('hot', !!hot)
      el.classList.toggle('text', !!(t.closest && t.closest('input,textarea')))
    }
    const loop = () => {
      cx += (x - cx) * 0.22; cy += (y - cy) * 0.22
      el.style.transform = `translate(${cx}px, ${cy}px)`
      raf = requestAnimationFrame(loop)
    }
    window.addEventListener('pointermove', move, { passive: true })
    document.documentElement.classList.add('has-cursor')
    raf = requestAnimationFrame(loop)
    return () => { cancelAnimationFrame(raf); window.removeEventListener('pointermove', move); document.documentElement.classList.remove('has-cursor') }
  }, [reduce])
  return <div ref={ref} className="bcursor" aria-hidden />
}

const BOOT = [
  ['ok', 'linuxadmin 1.0.0 — arrancando'],
  ['ok', 'detectando distribución … Ubuntu 24.04 (familia debian)'],
  ['ok', 'cargando 13 módulos de menú'],
  ['ok', 'montando copias de seguridad en /var/backups/linuxadmin'],
  ['ok', 'verificando sudoers con visudo -c'],
  ['ok', '163 pruebas en verde'],
  ['go', 'bienvenido.  pulsa cualquier tecla'],
]

/** Pantalla de arranque tipo kernel; se salta con cualquier tecla/clic y solo sale una vez por sesión. */
export function Boot({ onDone }) {
  const [lines, setLines] = useState(0)
  const [show, setShow] = useState(true)
  const done = useRef(false)
  const finish = () => {
    if (done.current) return
    done.current = true
    try { sessionStorage.setItem('la-booted', '1') } catch { /* modo privado */ }
    setShow(false)
    setTimeout(onDone, 650)
  }
  useEffect(() => {
    const t = setInterval(() => setLines((l) => Math.min(l + 1, BOOT.length)), 170)
    const end = setTimeout(finish, 2300)
    const key = () => finish()
    window.addEventListener('keydown', key)
    window.addEventListener('pointerdown', key)
    return () => { clearInterval(t); clearTimeout(end); window.removeEventListener('keydown', key); window.removeEventListener('pointerdown', key) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])
  return (
    <AnimatePresence>
      {show && (
        <motion.div className="boot" exit={{ y: '-100%' }} transition={{ duration: 0.65, ease: [0.76, 0, 0.24, 1] }} role="status" aria-label="Cargando">
          <div className="boot-in mono">
            {BOOT.slice(0, lines).map(([k, t], i) => (
              <div key={i} className={`boot-line ${k}`}><span>{k === 'ok' ? '[  OK  ]' : '[ >>>> ]'}</span> {t}</div>
            ))}
            <span className="caret" />
          </div>
          <div className="boot-skip mono">saltar ⏎</div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

/** Carril lateral de «profundidad»: regla que se llena y ruta (pwd) viva según la sección visible. */
export function DepthRail({ sections }) {
  const { scrollYProgress } = useScroll()
  const fill = useSpring(scrollYProgress, { stiffness: 120, damping: 28, mass: 0.4 })
  const height = useTransform(fill, (v) => `${v * 100}%`)
  const [path, setPath] = useState('/')
  const [pct, setPct] = useState(0)
  useEffect(() => {
    const els = sections.map((s) => document.getElementById(s.id)).filter(Boolean)
    const onScroll = () => {
      const mid = window.innerHeight * 0.4
      let cur = '/'
      for (const el of els) if (el.getBoundingClientRect().top < mid) cur = el.dataset.path || '/'
      setPath(cur)
      const max = document.documentElement.scrollHeight - window.innerHeight
      setPct(Math.round((window.scrollY / Math.max(1, max)) * 100))
    }
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [sections])
  const ticks = Array.from({ length: 41 })
  return (
    <>
      <aside className="rail" aria-hidden>
        <div className="rail-ruler">
          {ticks.map((_, i) => <i key={i} className={i % 5 === 0 ? 'major' : ''} />)}
          <motion.div className="rail-fill" style={{ height }} />
        </div>
        <div className="rail-label mono">{path === '/' ? '~' : path}</div>
      </aside>
      <div className="pwd mono" aria-live="off">
        <span className="dim">pwd</span> <b key={path} className="pwd-path">{path}</b> <span className="dim">{pct}%</span>
      </div>
      <motion.div className="topbar" style={{ scaleX: fill }} aria-hidden />
    </>
  )
}

export function Grain() {
  return <div className="grain" aria-hidden />
}
