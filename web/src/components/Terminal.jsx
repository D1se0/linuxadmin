import React, { useEffect, useRef, useState } from 'react'
import { useInView, useReducedMotion } from 'framer-motion'

// Mini-marcado: {g:texto} verde, {r:} rojo, {y:} amarillo, {c:} cian, {d:} tenue, {b:} negrita
function Rich({ text }) {
  const parts = []
  const re = /\{([grycdbo]):([^}]*)\}/g
  let last = 0, m, k = 0
  while ((m = re.exec(text))) {
    if (m.index > last) parts.push(text.slice(last, m.index))
    parts.push(<span key={k++} className={`t-${m[1]}`}>{m[2]}</span>)
    last = re.lastIndex
  }
  if (last < text.length) parts.push(text.slice(last))
  return <>{parts}</>
}

/** Terminal que «teclea» una secuencia de comandos con su salida. */
export function Terminal({ script, title = 'linuxadmin', loop = true, speed = 22, className = '', height }) {
  const ref = useRef(null)
  const inView = useInView(ref, { margin: '0px' })
  const reduce = useReducedMotion()
  const [rows, setRows] = useState([])
  const [typing, setTyping] = useState('')
  const alive = useRef(true)

  useEffect(() => {
    alive.current = true
    return () => { alive.current = false }
  }, [])

  useEffect(() => {
    if (!inView) return
    if (reduce) {
      setRows(script.flatMap((s) => [{ k: 'cmd', t: s.cmd }, ...s.out.map((o) => ({ k: 'out', t: o }))]))
      return
    }
    let cancelled = false
    const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
    ;(async () => {
      do {
        setRows([])
        for (const step of script) {
          if (cancelled || !alive.current) return
          setTyping('')
          for (let i = 1; i <= step.cmd.length; i++) {
            if (cancelled) return
            setTyping(step.cmd.slice(0, i))
            await sleep(speed + Math.random() * 30)
          }
          await sleep(260)
          setTyping('')
          setRows((r) => [...r, { k: 'cmd', t: step.cmd }])
          for (const o of step.out) {
            if (cancelled) return
            await sleep(90)
            setRows((r) => [...r, { k: 'out', t: o }])
          }
          await sleep(step.pause ?? 1200)
        }
        await sleep(1800)
      } while (loop && !cancelled)
    })()
    return () => { cancelled = true }
  }, [inView, script, loop, speed, reduce])

  useEffect(() => {
    const el = ref.current?.querySelector('.term-body')
    if (el) el.scrollTop = el.scrollHeight
  }, [rows, typing])

  return (
    <div ref={ref} className={`term ${className}`} role="img" aria-label={`Demostración animada de terminal: ${script.map((s) => s.cmd).join('; ')}`}>
      <div className="term-bar"><i /><i /><i /><span className="mono">{title}</span></div>
      <div className="term-body mono" style={height ? { height } : undefined}>
        {rows.map((r, i) => (
          <div key={i} className={`tl ${r.k}`}>{r.k === 'cmd' ? <><span className="t-o">$</span> <Rich text={r.t} /></> : <Rich text={r.t} />}</div>
        ))}
        <div className="tl cmd"><span className="t-o">$</span> {typing}<span className="caret" /></div>
      </div>
    </div>
  )
}
