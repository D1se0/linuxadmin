import React, { useMemo, useState } from 'react'
import { AnimatePresence, LayoutGroup, motion } from 'framer-motion'
import { modules } from '../data/modules.js'
import { CopyBtn, Reveal, ease } from './ui.jsx'

function Option({ o, open, onToggle, hue, highlight }) {
  return (
    <motion.li layout className={`opt ${open ? 'open' : ''}`} style={{ '--hue': hue }} transition={{ layout: { duration: 0.4, ease } }}>
      <button className="opt-head" onClick={onToggle} aria-expanded={open}>
        <span className="opt-plus mono" aria-hidden>{open ? '−' : '+'}</span>
        <span className="opt-name">{highlight ? <Hl text={o.name} q={highlight} /> : o.name}</span>
        {o.warn && <span className="chip warn" title="Tiene salvaguardas importantes">⚠</span>}
        {o.cli && <span className="chip mono">CLI</span>}
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div className="opt-body" initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }} transition={{ duration: 0.4, ease }}>
            <div className="opt-inner">
              <p className="opt-what">{o.what}</p>
              {o.how && <p className="opt-how"><b>Cómo funciona · </b>{o.how}</p>}
              {o.params && <div className="params"><span className="mono dim">parámetros</span>{o.params.map((p) => <span className="param mono" key={p}>{p}</span>)}</div>}
              {o.warn && <p className="opt-warn">⚠ {o.warn}</p>}
              {o.cli && <div className="cli-line mono"><code><span className="t-o">$</span> linuxadmin {o.cli}</code><CopyBtn text={`linuxadmin ${o.cli}`} /></div>}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </motion.li>
  )
}

function Hl({ text, q }) {
  const i = text.toLowerCase().indexOf(q.toLowerCase())
  if (i < 0 || !q) return text
  return <>{text.slice(0, i)}<mark>{text.slice(i, i + q.length)}</mark>{text.slice(i + q.length)}</>
}

export function Explorer() {
  const [sel, setSel] = useState('usuarios')
  const [q, setQ] = useState('')
  const [openKey, setOpenKey] = useState('usuarios:0')
  const mod = modules.find((m) => m.id === sel)
  const results = useMemo(() => {
    const t = q.trim().toLowerCase()
    if (t.length < 2) return null
    const out = []
    for (const m of modules) m.options.forEach((o, i) => {
      const hay = [o.name, o.what, o.how || '', (o.params || []).join(' '), o.cli || ''].join(' ').toLowerCase()
      if (hay.includes(t)) out.push({ m, o, i })
    })
    return out
  }, [q])

  return (
    <div className="explorer">
      <div className="exp-search">
        <span className="mono dim" aria-hidden>grep -ri</span>
        <input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="busca una opción: bloquear, fstab, csv, sudo, ACL…" aria-label="Buscar en la documentación" />
        {q && <button className="mono" onClick={() => setQ('')}>✕</button>}
      </div>
      {results ? (
        <div className="exp-results">
          <p className="mono dim">{results.length} coincidencias para «{q}»</p>
          <ul className="opts">
            {results.slice(0, 40).map(({ m, o, i }) => (
              <div key={m.id + i} className="res-wrap">
                <span className="res-from mono" style={{ color: m.hue }}>{m.path}</span>
                <Option o={o} hue={m.hue} highlight={q.trim()} open={openKey === `${m.id}:${i}:r`} onToggle={() => setOpenKey(openKey === `${m.id}:${i}:r` ? '' : `${m.id}:${i}:r`)} />
              </div>
            ))}
          </ul>
          {!results.length && <p className="empty">Nada por aquí. Prueba con «usuario», «disco» o «permisos».</p>}
        </div>
      ) : (
        <div className="exp-grid">
          <LayoutGroup>
            <nav className="tree" aria-label="Módulos">
              <div className="mono dim tree-head">~/linuxadmin/</div>
              {modules.map((m) => (
                <button key={m.id} className={`tree-item ${sel === m.id ? 'on' : ''}`} onClick={() => { setSel(m.id); setOpenKey(`${m.id}:0`) }} style={{ '--hue': m.hue }}>
                  {sel === m.id && <motion.span layoutId="tree-hl" className="tree-hl" transition={{ type: 'spring', stiffness: 380, damping: 32 }} />}
                  <span className="tree-glyph" aria-hidden>{m.glyph}</span>
                  <span className="tree-n mono">{String(m.n).padStart(2, '0')}</span>
                  <span className="tree-t">{m.title}</span>
                  <span className="tree-c mono dim">{m.options.length}</span>
                </button>
              ))}
            </nav>
          </LayoutGroup>
          <AnimatePresence mode="wait">
            <motion.div key={mod.id} className="mod" style={{ '--hue': mod.hue }} initial={{ opacity: 0, x: 30 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }} transition={{ duration: 0.35, ease }}>
              <div className="mod-top">
                <span className="mod-glyph" aria-hidden>{mod.glyph}</span>
                <div>
                  <div className="mono dim">Menú principal › opción {mod.n} · {mod.path}</div>
                  <h3>{mod.title}</h3>
                  <p className="mod-tag">{mod.tagline}</p>
                </div>
              </div>
              <p className="mod-intro">{mod.intro}</p>
              <ul className="opts">
                {mod.options.map((o, i) => (
                  <Option key={o.name} o={o} hue={mod.hue} open={openKey === `${mod.id}:${i}`} onToggle={() => setOpenKey(openKey === `${mod.id}:${i}` ? '' : `${mod.id}:${i}`)} />
                ))}
              </ul>
              {mod.tips && <div className="tips">{mod.tips.map((t) => <p key={t}><span aria-hidden>✦</span> {t}</p>)}</div>}
            </motion.div>
          </AnimatePresence>
        </div>
      )}
    </div>
  )
}
