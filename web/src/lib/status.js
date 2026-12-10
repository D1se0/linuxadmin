// Port de UserInfo.status (users.py): cómo decide la herramienta el estado de una cuenta
export const LOCK_EXPIRE_DAY = 1
const NOLOGIN = ['', '/usr/sbin/nologin', '/sbin/nologin', '/bin/false', '/usr/bin/false', '/usr/bin/nologin']
export function userStatus({ pw, expire, shell, todayDays }) {
  const hasShell = !NOLOGIN.includes(shell)
  const hasPw = !!pw && !'!*'.includes(pw[0])
  const expired = expire != null && expire >= 0 && expire !== LOCK_EXPIRE_DAY && expire < todayDays
  if (expire === LOCK_EXPIRE_DAY) return 'bloqueada'
  if (expired) return 'expirada'
  if (pw === '' && hasShell) return 'SIN CLAVE'
  if (pw.startsWith('!') && pw.length > 1 && pw !== '!!' && pw !== '!*') return 'bloqueada'
  if (!hasShell) return 'sin login'
  if (!hasPw) return 'sin clave'
  return 'activa'
}
export const epochDays = (d = new Date()) => Math.floor(d.getTime() / 86400000)
