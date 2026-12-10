import { chromium } from 'playwright'
import { spawn } from 'node:child_process'
import { mkdirSync } from 'node:fs'

const OUT = process.env.SHOTS || 'shots'
mkdirSync(OUT, { recursive: true })
const srv = spawn('npx', ['vite', 'preview', '--port', '4173', '--strictPort'], { stdio: 'ignore' })
await new Promise((r) => setTimeout(r, 2500))
const URL = 'http://localhost:4173/?nosplash'
const problems = []
const browser = await chromium.launch()
async function run(name, viewport) {
  const ctx = await browser.newContext({ viewport })
  const page = await ctx.newPage()
  page.on('console', (m) => m.type() === 'error' && problems.push(`[${name}] console: ${m.text()}`))
  page.on('pageerror', (e) => problems.push(`[${name}] pageerror: ${e.message}`))
  await page.goto(URL, { waitUntil: 'networkidle' })
  await page.waitForTimeout(2200)
  await page.screenshot({ path: `${OUT}/${name}-hero.png` })
  const h = await page.evaluate(() => document.documentElement.scrollHeight)
  for (let y = 0; y < h; y += viewport.height) { await page.evaluate((v) => window.scrollTo(0, v), y); await page.waitForTimeout(250) }
  const over = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  if (over > 1) problems.push(`[${name}] desbordamiento horizontal: ${over}px`)
  for (const id of ['porque', 'inicio-rapido', 'explorador', 'demos', 'interior', 'seguridad', 'cli', 'distros', 'pruebas', 'roadmap', 'faq']) {
    await page.evaluate((i) => document.getElementById(i).scrollIntoView(), id)
    await page.waitForTimeout(1300)
    await page.screenshot({ path: `${OUT}/${name}-${id}.png` })
  }
  if (name === 'desktop') {
    // demos interactivas
    await page.evaluate(() => document.getElementById('demos').scrollIntoView())
    await page.getByRole('switch', { name: 'Otros ejecutar' }).click()
    const oct = await page.locator('.octal').getAttribute('aria-label')
    if (oct !== 'Octal 0645') problems.push(`PermLab octal inesperado: ${oct}`)
    await page.getByRole('tab', { name: 'CSV masivo' }).click()
    await page.waitForTimeout(600)
    if (!(await page.locator('.errs li').count())) problems.push('CsvLab no muestra errores')
    await page.getByRole('tab', { name: 'Buscador' }).click()
    await page.waitForTimeout(600)
    const cmd = await page.locator('.cmdline').innerText()
    if (!cmd.includes('find')) problems.push('FindLab sin comando')
    await page.getByRole('tab', { name: 'Auditoría' }).click(); await page.waitForTimeout(900)
    await page.screenshot({ path: `${OUT}/desktop-audit.png` })
    // búsqueda en explorador
    await page.evaluate(() => document.getElementById('explorador').scrollIntoView())
    await page.fill('.exp-search input', 'bloquear'); await page.waitForTimeout(500)
    if (!(await page.locator('.res-wrap').count())) problems.push('Búsqueda del explorador sin resultados')
  }
  await ctx.close()
}
await run('desktop', { width: 1440, height: 900 })
await run('mobile', { width: 390, height: 844 })
await browser.close(); srv.kill()
if (problems.length) { console.error('PROBLEMAS:\n' + problems.join('\n')); process.exit(1) }
console.log('visual OK')
