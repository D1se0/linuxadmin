import React, { useEffect, useRef, useState } from 'react'
import { motion, useInView, useReducedMotion, animate } from 'framer-motion'

export const ease = [0.22, 1, 0.36, 1]

/** Aparece al entrar en pantalla (sube + desenfoque). */
export function Reveal({ children, delay = 0, y = 28, as = 'div', className = '', once = true, ...rest }) {
  const reduce = useReducedMotion()
  const M = motion[as] || motion.div
  return (
    <M
      className={className}
      initial={reduce ? false : { opacity: 0, y, filter: 'blur(8px)' }}
      whileInView={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
      viewport={{ once, margin: '-8% 0px' }}
      transition={{ duration: 0.8, delay, ease }}
      {...rest}
    >
      {children}
    </M>
  )
}

/** Título cuyas letras suben desde una máscara, una a una. */
export function SplitText({ text, className = '', delay = 0, stagger = 0.035, as = 'span' }) {
  const reduce = useReducedMotion()
  const ref = useRef(null)
  const inView = useInView(ref, { once: true, margin: '-10% 0px' })
  const Tag = as
  const words = text.split(' ')
  let k = 0
  return (
    <Tag ref={ref} className={`split ${className}`} aria-label={text}>
      {words.map((w, wi) => (
        <span className="split-word" key={wi} aria-hidden>
          {[...w].map((ch) => {
            const i = k++
            return (
              <span className="split-mask" key={i}>
                <motion.span
                  className="split-ch"
                  initial={reduce ? false : { y: '110%', rotate: 6 }}
                  animate={inView || reduce ? { y: '0%', rotate: 0 } : {}}
                  transition={{ duration: 0.7, delay: delay + i * stagger, ease }}
                >
                  {ch}
                </motion.span>
              </span>
            )
          })}
          {wi < words.length - 1 ? ' ' : ''}
        </span>
      ))}
    </Tag>
  )
}

/** Número que sube hasta su valor al verse. */
export function CountUp({ to, duration = 1.6, suffix = '', className = '' }) {
  const ref = useRef(null)
  const inView = useInView(ref, { once: true })
  const reduce = useReducedMotion()
  const [v, setV] = useState(reduce ? to : 0)
  useEffect(() => {
    if (!inView || reduce) { if (reduce) setV(to); return }
    const c = animate(0, to, { duration, ease, onUpdate: (x) => setV(Math.round(x)) })
    return () => c.stop()
  }, [inView, to, duration, reduce])
  return <span ref={ref} className={className}>{v}{suffix}</span>
}

/** Botón/enlace «magnético»: se acerca al cursor. */
export function Magnetic({ children, strength = 0.35, className = '', as = 'a', ...rest }) {
  const ref = useRef(null)
  const reduce = useReducedMotion()
  const onMove = (e) => {
    if (reduce || !ref.current) return
    const r = ref.current.getBoundingClientRect()
    const x = (e.clientX - (r.left + r.width / 2)) * strength
    const y = (e.clientY - (r.top + r.height / 2)) * strength
    ref.current.style.transform = `translate(${x}px, ${y}px)`
  }
  const onLeave = () => { if (ref.current) ref.current.style.transform = '' }
  const Tag = as
  return <Tag ref={ref} className={`magnetic ${className}`} onPointerMove={onMove} onPointerLeave={onLeave} {...rest}>{children}</Tag>
}

export function CopyBtn({ text, label = 'copiar' }) {
  const [ok, setOk] = useState(false)
  return (
    <button
      type="button"
      className={`copy ${ok ? 'ok' : ''}`}
      aria-label={`Copiar: ${text}`}
      onClick={async () => {
        try { await navigator.clipboard.writeText(text) } catch { /* sin permisos de portapapeles */ }
        setOk(true); setTimeout(() => setOk(false), 1400)
      }}
    >
      {ok ? '✔ copiado' : label}
    </button>
  )
}

export function Marquee({ items, speed = 40, reverse = false, className = '' }) {
  const row = items.map((t, i) => <span key={i} className="mq-item">{t}<i aria-hidden>◆</i></span>)
  return (
    <div className={`marquee ${className}`} aria-hidden>
      <div className="mq-track" style={{ animationDuration: `${speed}s`, animationDirection: reverse ? 'reverse' : 'normal' }}>
        <div className="mq-row">{row}</div>
        <div className="mq-row">{row}</div>
      </div>
    </div>
  )
}

/** Sección con «borde dentado» superior y cabecera estándar. */
export function Section({ id, path, n, title, kicker, tone = 'ink', children, lead }) {
  return (
    <section id={id} data-path={path} className={`sec tone-${tone}`}>
      <div className="edge" aria-hidden />
      <div className="wrap">
        <header className="sec-head">
          <Reveal className="sec-kicker"><span className="mono">{String(n).padStart(2, '0')}</span><span className="mono dim">{path}</span>{kicker && <span className="tag">{kicker}</span>}</Reveal>
          <h2 className="sec-title"><SplitText text={title} /></h2>
          {lead && <Reveal delay={0.15} className="lead">{lead}</Reveal>}
        </header>
        {children}
      </div>
    </section>
  )
}

/** Tarjeta con inclinación 3D según el puntero. */
export function Tilt({ children, className = '', max = 8 }) {
  const ref = useRef(null)
  const reduce = useReducedMotion()
  const move = (e) => {
    if (reduce || !ref.current) return
    const r = ref.current.getBoundingClientRect()
    const px = (e.clientX - r.left) / r.width - 0.5
    const py = (e.clientY - r.top) / r.height - 0.5
    ref.current.style.transform = `perspective(900px) rotateX(${-py * max}deg) rotateY(${px * max}deg) translateZ(0)`
    ref.current.style.setProperty('--gx', `${(px + 0.5) * 100}%`)
    ref.current.style.setProperty('--gy', `${(py + 0.5) * 100}%`)
  }
  const leave = () => { if (ref.current) ref.current.style.transform = '' }
  return <div ref={ref} className={`tilt ${className}`} onPointerMove={move} onPointerLeave={leave}>{children}</div>
}
