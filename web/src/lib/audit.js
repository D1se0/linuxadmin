// Mismos pesos y notas que security.py::score
export const SEV_WEIGHT = { critico: 20, alto: 10, medio: 5, bajo: 2, info: 0 }
export function score(findings) {
  const pts = Math.max(0, 100 - findings.reduce((a, f) => a + (SEV_WEIGHT[f.sev] || 0), 0))
  const grade = pts >= 90 ? 'A' : pts >= 75 ? 'B' : pts >= 60 ? 'C' : pts >= 40 ? 'D' : 'E'
  return { pts, grade }
}
