import { useEffect, useState } from 'react'
import { api } from '../api'

// Cartão "Ativar notificações" no Início, só para administradores (05/12/2026).
// Recebe os avisos do app no celular/computador, mesmo com o app fechado: toda segunda, abastecer o estoque central.
const suportado = () => typeof window !== 'undefined' && 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window

function paraBytes(base64) {
  const b = (base64 + '='.repeat((4 - (base64.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/')
  return Uint8Array.from(atob(b), (c) => c.charCodeAt(0))
}

export default function AtivarNotificacoes({ usuario }) {
  const [chave, setChave] = useState(null)
  const [estado, setEstado] = useState('')
  const [erro, setErro] = useState('')
  const admin = usuario?.perfil_id === 'administrador'

  useEffect(() => {
    if (!admin || !suportado()) return
    api('/push/chave').then((r) => setChave(r.configurado ? r.chave_publica : null)).catch(() => {})
    navigator.serviceWorker.ready.then((reg) => reg.pushManager.getSubscription())
      .then((s) => setEstado(s ? 'ativo' : 'inativo')).catch(() => setEstado('inativo'))
  }, [admin])

  if (!admin || !suportado() || !chave || estado === '') return null

  async function ativar() {
    setErro('')
    try {
      if (await Notification.requestPermission() !== 'granted') { setErro('As notificações foram bloqueadas no navegador. Libere nas configurações do site.'); return }
      const reg = await navigator.serviceWorker.ready
      const s = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: paraBytes(chave) })
      await api('/push/inscricao', { metodo: 'POST', corpo: s.toJSON() })
      setEstado('ativo')
    } catch (e) { setErro(e.message || 'Não foi possível ativar as notificações.') }
  }

  async function desativar() {
    const reg = await navigator.serviceWorker.ready
    const s = await reg.pushManager.getSubscription()
    if (s) {
      await api('/push/inscricao', { metodo: 'DELETE', corpo: { endpoint: s.endpoint } }).catch(() => {})
      await s.unsubscribe()
    }
    setEstado('inativo')
  }

  return (
    <div className="cartao notificacoes nao-imprimir" data-testid="ativar-notificacoes">
      {estado === 'ativo'
        ? <p>Notificações ativas neste aparelho. <button className="link" onClick={desativar}>Desativar</button></p>
        : (
          <>
            <p><strong>Receba os avisos neste aparelho</strong>, como o de toda segunda para abastecer o estoque central.</p>
            <button onClick={ativar}>Ativar notificações</button>
          </>
        )}
      {erro && <p className="aviso erro">{erro}</p>}
    </div>
  )
}
