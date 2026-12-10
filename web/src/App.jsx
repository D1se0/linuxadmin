import React, { useEffect, useMemo, useState } from 'react'
import { LayoutGroup, motion, useReducedMotion } from 'framer-motion'
import { Boot, BlockCursor, DepthRail, Grain } from './components/Chrome.jsx'
import { Hero, IndexMenu } from './components/Hero.jsx'
import { Marquee, Reveal, Section, Tilt, ease } from './components/ui.jsx'
import { Explorer } from './components/Explorer.jsx'
import { AuditLab, CsvLab, DiskLab, FindLab, PermLab, StatusLab } from './components/Labs.jsx'
import { CliRef, Distros, Faq, Footer, MenuMock, QuickStart, Roadmap, Safety, Testing } from './components/Info.jsx'

export const SECTIONS = [
  { id: 'porque', label: 'por-que', path: '/por-que', perm: 'drwxr-xr-x', desc: 'el problema y la idea' },
  { id: 'inicio-rapido', label: 'inicio-rapido', path: '/inicio-rapido', perm: 'drwxr-xr-x', desc: 'instalar y primer arranque' },
  { id: 'explorador', label: 'modulos', path: '/modulos', perm: 'drwxr-xr-x', desc: 'los 13 módulos, opción por opción' },
  { id: 'demos', label: 'demos', path: '/demos', perm: 'drwxrwxr-x', desc: 'laboratorio interactivo' },
  { id: 'interior', label: 'arquitectura', path: '/arquitectura', perm: 'drwxr-x---', desc: 'cómo funciona por dentro' },
  { id: 'seguridad', label: 'seguridad', path: '/seguridad', perm: 'drwx------', desc: 'las 8 salvaguardas' },
  { id: 'cli', label: 'cli', path: '/cli', perm: 'drwxr-xr-x', desc: 'referencia de comandos' },
  { id: 'distros', label: 'distros', path: '/distros', perm: 'drwxr-xr-x', desc: 'compatibilidad, sin maquillaje' },
  { id: 'pruebas', label: 'pruebas', path: '/pruebas', perm: 'drwxr-xr-x', desc: '163 tests y los bugs que cazaron' },
  { id: 'roadmap', label: 'roadmap', path: '/roadmap', perm: 'drwxrwxr-x', desc: 'próximas mejoras y versiones' },
  { id: 'faq', label: 'faq', path: '/faq', perm: 'drwxr-xr-x', desc: 'preguntas frecuentes' },
]

const CONTRAST = [
  ['Crear 100 usuarios', 'Un bucle de bash, sin validar nada, sin saber cuáles fallaron.', 'Un CSV con plantilla. Valida fila a fila, crea y te devuelve un informe con contraseñas.'],
  ['Bloquear a alguien', 'passwd -l … y descubrir luego que sigue entrando por SSH con su clave.', 'Bloqueo total: contraseña + expiración. Corta también SSH.'],
  ['Entender un 2750', 'Buscar en un foro qué significa cada dígito.', 'Rejilla de casillas, explicación en español y avisos de riesgo.'],
  ['Disco lleno', 'du, sort, head… y borrar a ciegas.', 'Carpetas, archivos grandes y limpieza segura en tres pasos.'],
  ['Equivocarse', 'Rezar. O restaurar un backup que no hiciste.', 'Copia automática antes de cada cambio y botón de deshacer.'],
]

function Why() {
  return (
    <>
      <div className="manifesto">
        {['Administrar Linux no debería exigir memorizar 400 flags.', 'Pero tampoco esconder lo que pasa: cada acción enseña el comando real.', 'Tú decides si quieres menús… o scripts.'].map((t, i) => (
          <Reveal key={t} delay={i * 0.12} as="p" className="mf-line">{t}</Reveal>
        ))}
      </div>
      <div className="contrast">
        <div className="ct-h mono dim"><span>situación</span><span>a mano</span><span>con LinuxAdmin</span></div>
        {CONTRAST.map(([a, b, c], i) => (
          <Reveal key={a} delay={i * 0.06} className="ct-row">
            <b>{a}</b><span className="old">{b}</span><span className="new">{c}</span>
          </Reveal>
        ))}
      </div>
    </>
  )
}

const TABS = [
  ['perm', 'Permisos', 'Casillas, octal, simbólico y umask: la misma lógica que la herramienta.', PermLab],
  ['csv', 'CSV masivo', 'Edita el CSV y mira cómo se valida cada fila. Descarga la plantilla real.', CsvLab],
  ['find', 'Buscador', 'Construye el comando find que ejecutaría la herramienta.', FindLab],
  ['status', 'Estado de cuentas', 'Cómo se decide «bloqueada», «expirada» o «SIN CLAVE».', StatusLab],
  ['audit', 'Auditoría', 'Juega con hallazgos y mira cómo se calcula la nota.', AuditLab],
  ['disk', 'Discos', 'Umbrales de color y limpieza segura.', DiskLab],
]
function Demos() {
  const [t, setT] = useState('perm')
  const cur = TABS.find((x) => x[0] === t)
  const Lab = cur[3]
  return (
    <LayoutGroup id="demos">
      <div className="tabs" role="tablist" aria-label="Demos interactivas">
        {TABS.map(([k, l]) => (
          <button key={k} role="tab" aria-selected={t === k} className={`tab ${t === k ? 'on' : ''}`} onClick={() => setT(k)}>
            {t === k && <motion.span layoutId="tab-hl" className="tab-hl" transition={{ type: 'spring', stiffness: 400, damping: 32 }} />}
            <span>{l}</span>
          </button>
        ))}
      </div>
      <p className="tab-desc mono">{cur[2]}</p>
      <motion.div key={t} role="tabpanel" initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease }}>
        <Lab />
      </motion.div>
    </LayoutGroup>
  )
}

const LAYERS = [
  ['Interfaz', 'tui_main · tui_users · tui_files · tui_disk · tui_system · cli', 'Menús numerados, asistentes, tablas y barras; y la CLI con argparse. No contiene lógica de administración.', '#ff6a2b'],
  ['Lógica', 'users · perms · disk · search · security · system · lab · reports · backup', 'Cada módulo valida, protege y orquesta. Lanza AdminError con mensajes legibles; nunca deja una operación a medias sin avisar.', '#c6ff3d'],
  ['Núcleo', 'core.run()', 'Único punto que ejecuta comandos: sin shell, con sudo cuando hace falta, modo --dry-run, tiempo máximo y registro de auditoría.', '#4d5bff'],
  ['Sistema', 'useradd · usermod · chage · chpasswd · find · du · lsblk · mount · setfacl · visudo · systemctl…', 'Las herramientas que ya trae tu distribución. Cero dependencias de Python.', '#ff3d8b'],
]
function Inside() {
  return (
    <div className="inside">
      <div className="layers">
        {LAYERS.map(([t, m, d, c], i) => (
          <Reveal key={t} delay={i * 0.12} className="layer" style={{ '--c': c }}>
            <span className="layer-n mono">{i + 1}</span>
            <div><h4>{t}</h4><code className="mono">{m}</code><p>{d}</p></div>
            {i < LAYERS.length - 1 && <span className="packet" aria-hidden />}
          </Reveal>
        ))}
      </div>
      <div className="facts">
        {[['22', 'ficheros Python'], ['≈6.600', 'líneas de código'], ['0', 'dependencias externas'], ['8', 'familias de distro']].map(([n, l]) => (
          <Reveal key={l} className="fact"><b>{n}</b><span>{l}</span></Reveal>
        ))}
      </div>
    </div>
  )
}

export default function App() {
  const reduce = useReducedMotion()
  const skip = useMemo(() => {
    try { return new URLSearchParams(location.search).has('nosplash') || sessionStorage.getItem('la-booted') === '1' } catch { return false }
  }, [])
  const [booted, setBooted] = useState(skip || reduce)
  useEffect(() => { document.documentElement.dataset.ready = booted ? '1' : '0' }, [booted])
  return (
    <>
      <Grain />
      <BlockCursor />
      {!booted && <Boot onDone={() => setBooted(true)} />}
      <a className="skip-link" href="#explorador">Saltar al contenido</a>
      <IndexMenu sections={SECTIONS} />
      <DepthRail sections={[{ id: 'inicio' }, ...SECTIONS]} />
      <main>
        <Hero />
        <Section id="porque" n={1} path="/por-que" title="El problema, y la idea" kicker="manifiesto" tone="paper"
          lead="LinuxAdmin es una herramienta en Python que pone una interfaz clara, segura y enseñable sobre los comandos que ya existen en tu sistema.">
          <Why />
        </Section>
        <Section id="inicio-rapido" n={2} path="/inicio-rapido" title="Funcionando en 30 segundos" kicker="empezar" tone="ink"
          lead="Sin instalar paquetes, sin configurar nada. Y con una red de seguridad: pruébalo primero en modo simulación.">
          <QuickStart />
          <div className="menu-wrap"><Reveal className="menu-copy"><h3>Así se ve el menú</h3><p>Todo se maneja escribiendo el número de la opción. Cada pantalla tiene una descripción, y cada pregunta un valor por defecto. Reconstrucción fiel del menú principal.</p></Reveal><MenuMock /></div>
        </Section>
        <Section id="explorador" n={3} path="/modulos" title="Todo lo que hace, opción por opción" kicker="documentación" tone="paper"
          lead="Los 13 módulos del menú principal con sus parámetros, comportamientos y el comando equivalente de cada uno. Usa la búsqueda: encuentra cualquier opción en un segundo.">
          <Explorer />
        </Section>
        <Section id="demos" n={4} path="/demos" title="Pruébalo aquí mismo" kicker="demos interactivas" tone="ink"
          lead="No son capturas: son las reglas reales de la herramienta portadas a JavaScript y verificadas contra el chmod y el find de un Linux de verdad.">
          <Demos />
        </Section>
        <Section id="interior" n={5} path="/arquitectura" title="Por dentro" kicker="arquitectura" tone="paper"
          lead="Cuatro capas. Una sola puerta de salida hacia el sistema, y por eso es fácil de auditar.">
          <Inside />
        </Section>
        <Section id="seguridad" n={6} path="/seguridad" title="Pensada para no romper nada" kicker="salvaguardas" tone="ink"
          lead="Una herramienta que toca cuentas y discos tiene que desconfiar de sí misma. Estas son sus ocho defensas.">
          <Safety />
        </Section>
        <Section id="cli" n={7} path="/cli" title="Para scripts y gente con prisa" kicker="referencia" tone="paper"
          lead="Todo lo del menú que tiene sentido sin interacción, como subcomandos. Filtra, copia y pega.">
          <CliRef />
        </Section>
        <Section id="distros" n={8} path="/distros" title="¿Funciona en mi distro?" kicker="compatibilidad" tone="ink"
          lead="Reconoce ocho familias. Te decimos con claridad en cuáles está probada y en cuáles no.">
          <Distros />
        </Section>
        <Section id="pruebas" n={9} path="/pruebas" title="163 pruebas, sistema real" kicker="calidad" tone="paper"
          lead="Las pruebas crean usuarios, montan discos, cambian permisos y restauran copias de verdad. Por eso encuentran bugs de verdad.">
          <Testing />
        </Section>
        <Section id="roadmap" n={10} path="/roadmap" title="Lo que viene" kicker="hoja de ruta" tone="ink"
          lead="Mejoras propuestas, ordenadas por probabilidad. Filtra por tema y abre cada tarjeta.">
          <Roadmap />
        </Section>
        <Section id="faq" n={11} path="/faq" title="Preguntas frecuentes" kicker="faq" tone="paper">
          <Faq />
        </Section>
      </main>
      <Footer />
    </>
  )
}
