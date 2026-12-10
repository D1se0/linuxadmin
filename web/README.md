# Web de LinuxAdmin

Vite + React + framer-motion. Contenido en `src/data/`, lógica de las demos en `src/lib/`.

    npm ci
    npm run dev            # desarrollo
    npm test               # pruebas técnicas (vitest; compara con chmod/find reales)
    npm run build && npm run test:visual   # capturas + comprobaciones en Playwright (SHOTS=dir)

Despliegue: `.github/workflows/pages.yml` (GitHub Pages por Actions; usa `BASE_PATH=/<repo>/`).
Para ver qué se implementa, actualiza `src/data/roadmap.js` (propuestas y changelog).
