export const distros = [
  { fam: 'debian', name: 'Debian · Ubuntu · Mint · Kali · Pop!_OS · Raspberry Pi OS', pm: 'apt', admin: 'sudo', status: 'tested', note: 'Probado a fondo en Ubuntu 24.04 LTS.' },
  { fam: 'rhel', name: 'RHEL · Rocky · AlmaLinux · CentOS · Fedora · Oracle · Amazon Linux', pm: 'dnf / yum', admin: 'wheel', status: 'supported', note: 'Mismos comandos estándar; detección verificada con os-release. Sin probar en vivo.' },
  { fam: 'arch', name: 'Arch · Manjaro · EndeavourOS · Garuda · Artix', pm: 'pacman', admin: 'wheel', status: 'supported', note: 'Sin probar en vivo.' },
  { fam: 'suse', name: 'openSUSE Leap / Tumbleweed · SLES', pm: 'zypper', admin: 'wheel', status: 'supported', note: 'Sin probar en vivo.' },
  { fam: 'alpine', name: 'Alpine Linux (BusyBox)', pm: 'apk', admin: 'wheel', status: 'basic', note: 'Usa adduser/addgroup de BusyBox cuando no hay useradd. Soporte básico.' },
  { fam: 'gentoo', name: 'Gentoo · Funtoo', pm: 'emerge', admin: 'wheel', status: 'supported', note: 'Sin probar en vivo.' },
  { fam: 'void', name: 'Void Linux', pm: 'xbps', admin: 'wheel', status: 'supported', note: 'Sin systemd: la sección de servicios no estará disponible.' },
  { fam: 'nix', name: 'NixOS', pm: 'nix', admin: 'wheel', status: 'partial', note: 'Los usuarios se declaran en configuration.nix; parcial.' },
]
