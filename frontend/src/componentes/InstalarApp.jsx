import { useEffect, useState } from 'react'
import { aoMudar, ehIPhone, jaInstalado, limparPedido, pedidoInstalacao } from '../instalacao'

const CHAVE_ADIAR = 'estoqprev_instalar_adiado_ate'

function adiado() {
  try { return Number(localStorage.getItem(CHAVE_ADIAR) || 0) > Date.now() } catch { return false }
}

// Cartão "Instalar o app" no Início: só aparece para quem ainda não instalou.
export default function InstalarApp() {
  const [, atualizar] = useState(0)
  const [escondido, setEscondido] = useState(adiado())
  const [ajuda, setAjuda] = useState(false)
  useEffect(() => aoMudar(() => atualizar((n) => n + 1)), [])

  if (escondido || jaInstalado()) return null
  const pedido = pedidoInstalacao()
  const iphone = ehIPhone()

  async function instalar() {
    if (!pedido) { setAjuda(true); return }
    pedido.prompt()
    const r = await pedido.userChoice.catch(() => null)
    limparPedido()
    if (r?.outcome === 'accepted') setEscondido(true)
  }
  function agoraNao() {
    try { localStorage.setItem(CHAVE_ADIAR, String(Date.now() + 7 * 86400000)) } catch { /* ignora */ }
    setEscondido(true)
  }

  return (
    <div className="cartao instalar-app" data-testid="instalar-app">
      <img src="/icone-192.png" alt="" width="48" height="48" />
      <div className="instalar-texto">
        <strong>Instale o EstoqPrev no seu celular</strong>
        <span className="sutil">Abre direto da tela de início, em tela cheia, como um aplicativo.</span>
        {(iphone || ajuda) && (
          <ol className="passos-instalar" data-testid="passos-instalar">
            {iphone ? (
              <>
                <li>Abra este endereço no <strong>Safari</strong>.</li>
                <li>Toque em <strong>Compartilhar</strong> (o quadrado com a seta para cima).</li>
                <li>Escolha <strong>Adicionar à Tela de Início</strong> e toque em <strong>Adicionar</strong>.</li>
              </>
            ) : (
              <>
                <li>Abra o menu do navegador (os três pontinhos ⋮).</li>
                <li>Escolha <strong>Instalar app</strong> ou <strong>Adicionar à tela inicial</strong>.</li>
              </>
            )}
          </ol>
        )}
      </div>
      <div className="acoes">
        {!iphone && <button onClick={instalar}>Instalar o app</button>}
        <button className="secundario" onClick={agoraNao}>Agora não</button>
      </div>
    </div>
  )
}
