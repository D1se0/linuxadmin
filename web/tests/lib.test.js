import { describe, it, expect } from 'vitest'
import { execFileSync } from 'node:child_process'
import { mkdtempSync, writeFileSync, mkdirSync, chmodSync, statSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { modeToSymbolic, symbolicToMode, parseMode, explainMode, riskNotes, umaskEffect } from '../src/lib/perms.js'
import { parseCsv, buildTemplate, validateUsername, COL_NAMES } from '../src/lib/csv.js'
import { buildFind, display, parseSize, humanSize, explainFind } from '../src/lib/find.js'
import { userStatus, epochDays } from '../src/lib/status.js'
import { score } from '../src/lib/audit.js'

describe('permisos', () => {
  it('valores conocidos (idénticos a la suite Python)', () => {
    expect(modeToSymbolic(0o755, true)).toBe('drwxr-xr-x')
    expect(modeToSymbolic(0o4755)).toBe('-rwsr-xr-x')
    expect(modeToSymbolic(0o4644)).toBe('-rwSr--r--')
    expect(modeToSymbolic(0o1777, true)).toBe('drwxrwxrwt')
    expect(modeToSymbolic(0o1776, true)).toBe('drwxrwxrwT')
    expect(modeToSymbolic(0o2770, true)).toBe('drwxrws---')
  })
  it('ida y vuelta para los 4096 modos', () => {
    for (let m = 0; m < 0o10000; m++) expect(symbolicToMode(modeToSymbolic(m))).toBe(m)
  })
  it('parseMode: octal, simbólico, chmod', () => {
    expect(parseMode('755')).toBe(0o755)
    expect(parseMode('rwxr-x---')).toBe(0o750)
    expect(parseMode('u+x,g-w', 0o664)).toBe(0o744)
    expect(() => parseMode('999')).toThrow()
    expect(() => parseMode('u+z')).toThrow()
  })
  it('coincide con el chmod REAL del sistema (ficheros y carpetas)', () => {
    const td = mkdtempSync(join(tmpdir(), 'lawebtest-'))
    const exprs = ['u+x', 'g-w', 'o=r', 'a+r', 'a-x', 'u=rwx,g=rx,o=', 'go-rwx', 'u+s', 'g+s', '+t', 'a=rw', 'u-r,g+w', 'ug=r', 'a+X', 'a=', 'u=r', 'ug=rx', 'a-s', 'o+t', 'g=rws']
    let n = 0
    try {
      for (const start of [0o644, 0o755, 0o600, 0o777, 0o000, 0o4755, 0o2775, 0o1777, 0o6755]) {
        for (const e of exprs) for (const isDir of [false, true]) {
          const p = join(td, 'x')
          if (isDir) mkdirSync(p); else writeFileSync(p, '')
          chmodSync(p, start)
          const cur = statSync(p).mode & 0o7777
          execFileSync('chmod', [e, p])
          const real = statSync(p).mode & 0o7777
          expect(parseMode(e, cur, isDir), `${start.toString(8)} ${e} dir=${isDir}`).toBe(real)
          rmSync(p, { recursive: true, force: true })
          n++
        }
      }
    } finally { rmSync(td, { recursive: true, force: true }) }
    expect(n).toBe(9 * 20 * 2)
  })
  it('explicaciones y riesgos', () => {
    expect(explainMode(0o700).some((l) => l.includes('NO tiene'))).toBe(true)
    expect(riskNotes(0o777).length).toBeGreaterThan(0)
    expect(riskNotes(0o1777, true)).toEqual([])
    expect(riskNotes(0o644)).toEqual([])
    expect(umaskEffect(0o022)).toEqual(['644', '755'])
  })
})

describe('csv masivo', () => {
  it('la plantilla se lee a sí misma sin errores', () => {
    const { specs, errors } = parseCsv(buildTemplate())
    expect(errors).toEqual([])
    expect(specs.map((s) => s.name)).toEqual(['maria_lopez', 'juan_perez', 'servicio_backup'])
    expect(specs[1].sudo).toBe(true)
    expect(specs[0].generated).toBe(true)
    expect(specs[0].groups).toEqual(['lectores'])
  })
  it('separador ; BOM y comentarios', () => {
    const { specs, errors } = parseCsv('﻿# c\n\nusuario;contrasena;sudo\nana_x;;si\nluis_y;Abc#1234;no\n')
    expect(specs.map((s) => s.name)).toEqual(['ana_x', 'luis_y'])
    expect(specs[0].sudo).toBe(true)
    expect(errors).toEqual([])
  })
  it('errores por línea', () => {
    const { specs, errors } = parseCsv('usuario,sudo,uid,expira,max_dias_clave\nOK_no,no,,,\nbuen_user,quizas,,,\ngood_one,no,abc,,\nthird,no,,2027-13-45,\nx y,no,,,\nbuen_dup,no,,,\nbuen_dup,no,,,\n,no,,,\nvalido_ok,no,,,x9\n')
    const bad = errors.map((e) => e.name)
    for (const n of ['OK_no', 'buen_user', 'good_one', 'third', 'x y', 'buen_dup', 'valido_ok', '']) expect(bad).toContain(n)
    expect(specs.filter((s) => s.name === 'buen_dup')).toHaveLength(1)
  })
  it('cabecera obligatoria, vacío y columnas desconocidas', () => {
    expect(() => parseCsv('nombre,sudo\nana,si\n')).toThrow(/usuario/)
    expect(() => parseCsv('# solo\n\n')).toThrow()
    const r = parseCsv('usuario,color\nana_c,rojo\n')
    expect(r.specs).toHaveLength(1)
    expect(r.errors[0].warn).toBe(true)
  })
  it('comillas y acentos en cabecera', () => {
    const { specs } = parseCsv('usuario,nombre_completo,grupos_extra\nana_q,"López, María","a;b"\n')
    expect(specs[0].fullName).toBe('López, María')
    expect(specs[0].groups).toEqual(['a', 'b'])
    expect(COL_NAMES).toHaveLength(14)
  })
  it('nombres de usuario', () => {
    for (const ok of ['maria', 'maria_lopez', '_svc', 'u'.repeat(32), 'host$']) expect(validateUsername(ok)).toBeNull()
    for (const bad of ['', 'Maria', '1user', 'a b', 'a:b', 'ñandú', 'u'.repeat(33), '../x']) expect(validateUsername(bad)).not.toBeNull()
  })
})

describe('find', () => {
  it('construye el mismo comando que la herramienta', () => {
    const c = buildFind({ paths: ['/x'], names: ['*.log'], type: 'f', minSize: 1000, maxSize: 5000, olderDays: 30, user: 'bob', perm: '-0002' })
    expect(c.slice(0, 2)).toEqual(['find', '/x'])
    expect(c).toContain('-xdev')
    expect(c).toContain('+999c')
    expect(c).toContain('-5001c')
    expect(c).toContain('+30')
    expect(c[c.indexOf('-user') + 1]).toBe('bob')
  })
  it('varios nombres + exclusión y comillas seguras', () => {
    const c = buildFind({ paths: ['/'], names: ['*.a', '*.b'], exclude: ['/proc'] })
    expect(c.filter((x) => x === '-iname')).toHaveLength(2)
    expect(c).toContain('-prune')
    expect(display(buildFind({ paths: ['/tmp'], names: ["a b;c$(x)"] }))).toContain("'a b;c$(x)'")
  })
  it('tamaños', () => {
    expect(parseSize('1.5G')).toBe(1.5 * 1024 ** 3)
    expect(parseSize('500kb')).toBe(512000)
    expect(() => parseSize('10X')).toThrow()
    expect(humanSize(1536)).toBe('1.5 KiB')
    expect(explainFind({ paths: ['/'], minSize: 1048576 }).join(' ')).toContain('1.0 MiB')
  })
  it('el comando generado produce los mismos resultados que find real', () => {
    const td = mkdtempSync(join(tmpdir(), 'lawebfind-'))
    try {
      writeFileSync(join(td, 'a.log'), 'x'.repeat(5000)); writeFileSync(join(td, 'b.log'), 'x'); writeFileSync(join(td, 'c.txt'), 'x'.repeat(9000))
      const argv = buildFind({ paths: [td], names: ['*.LOG'], type: 'f', minSize: 5000 })
      const out = execFileSync(argv[0], argv.slice(1), { encoding: 'utf8' }).trim().split('\n')
      expect(out).toEqual([join(td, 'a.log')])
    } finally { rmSync(td, { recursive: true, force: true }) }
  })
})

describe('estado de cuentas y puntuación', () => {
  const today = epochDays()
  it('estados', () => {
    const s = (o) => userStatus({ shell: '/bin/bash', todayDays: today, expire: null, ...o })
    expect(s({ pw: '$y$hash' })).toBe('activa')
    expect(s({ pw: '!$y$hash' })).toBe('bloqueada')
    expect(s({ pw: '$y$hash', expire: 1 })).toBe('bloqueada')
    expect(s({ pw: '$y$hash', expire: today - 5 })).toBe('expirada')
    expect(s({ pw: '' })).toBe('SIN CLAVE')
    expect(s({ pw: '!' })).toBe('sin clave')
    expect(s({ pw: '*', shell: '/usr/sbin/nologin' })).toBe('sin login')
    expect(s({ pw: '$y$hash', expire: today + 100 })).toBe('activa')
  })
  it('puntuación', () => {
    expect(score([])).toEqual({ pts: 100, grade: 'A' })
    expect(score([{ sev: 'critico' }]).pts).toBe(80)
    expect(score(Array(10).fill({ sev: 'critico' }))).toEqual({ pts: 0, grade: 'E' })
    expect(score(Array(50).fill({ sev: 'info' })).pts).toBe(100)
  })
})
