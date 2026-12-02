// Guarda o pedido de instalação do navegador (Android/Chrome/Edge), que chega antes da tela montar.
let pedido = null
const ouvintes = new Set()
const avisar = () => ouvintes.forEach((f) => f())

if (typeof window !== 'undefined') {
  window.addEventListener('beforeinstallprompt', (e) => { e.preventDefault(); pedido = e; avisar() })
  window.addEventListener('appinstalled', () => { pedido = null; try { localStorage.setItem('estoqprev_instalado', '1') } catch { /* ignora */ } avisar() })
}

export const pedidoInstalacao = () => pedido
export const limparPedido = () => { pedido = null; avisar() }
export function aoMudar(f) { ouvintes.add(f); return () => ouvintes.delete(f) }

export function jaInstalado() {
  try {
    if (window.matchMedia?.('(display-mode: standalone)').matches) return true
    if (window.navigator.standalone) return true // iPhone aberto pela tela de início
    return localStorage.getItem('estoqprev_instalado') === '1' && !pedido
  } catch { return false }
}

export function ehIPhone() {
  const ua = window.navigator.userAgent || ''
  return /iphone|ipad|ipod/i.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)
}
