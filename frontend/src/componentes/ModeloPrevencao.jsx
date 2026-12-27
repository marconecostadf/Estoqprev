import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import Aviso from './Aviso'

// Ponto de restauração (pedido do Marcone, 27/12/2026): troca as telas da prevenção de perdas entre o modelo novo e o
// anterior. Os dados são os mesmos nos dois; nada é apagado. Só o administrador vê.
export default function ModeloPrevencao() {
  const { usuario, novo, trocarModelo } = useAuth()
  const [confirmar, setConfirmar] = useState(false)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  if (usuario.perfil_id !== 'administrador') return null
  const destino = novo ? 'anterior' : 'novo'
  async function trocar() {
    setErro(''); setOk('')
    try {
      const r = await api('/parametros', { metodo: 'PUT', corpo: { modelo_prevencao: destino } })
      trocarModelo(r.modelo_prevencao); setConfirmar(false)
      setOk(r.modelo_prevencao === 'novo' ? 'O modelo novo está em uso.' : 'O modelo anterior voltou. Tudo o que foi registrado continua lá.')
    } catch (e) { setErro(e.message) }
  }
  return (
    <div className="cartao formulario" data-testid="modelo-prevencao">
      <h3>Telas da prevenção de perdas</h3>
      <p>Em uso: <strong>{novo ? 'modelo novo' : 'modelo anterior'}</strong> <span className="sutil">({novo ? 'Câmeras, Pessoas e cobrança, Resultados' : 'Ocorrências, Pessoas, Síndicos, Cobrança, Base de perdas'})</span></p>
      <p className="sutil">Trocar muda só o menu e as telas, para todos os usuários. Ocorrências, cobranças e pagamentos ficam iguais nos dois modelos, e dá para trocar de novo quando quiser.</p>
      <Aviso erro={erro} ok={ok} />
      {!confirmar
        ? <button type="button" className="secundario" onClick={() => { setOk(''); setConfirmar(true) }}>{novo ? 'Voltar ao modelo anterior' : 'Usar o modelo novo'}</button>
        : (
          <div className="acoes">
            <span>Trocar para o modelo {destino}? Os outros usuários veem a mudança ao abrir o app de novo.</span>
            <button type="button" onClick={trocar}>Sim, trocar</button>
            <button type="button" className="secundario" onClick={() => setConfirmar(false)}>Não</button>
          </div>
        )}
    </div>
  )
}
