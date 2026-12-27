import { useState } from 'react'
import { api } from '../api'
import { dataHora } from '../formatos'

// Anotação livre de cada ocorrência na Cobrança (27/12/2026). Uso interno: não vai na mensagem nem no relatório.
export default function ObservacaoCobranca({ o, aoMudar }) {
  const salva = o.observacao_cobranca
  const [rascunho, setRascunho] = useState(null) // null = sem alteração: mostra o que está salvo
  const [salvando, setSalvando] = useState(false)
  const [msg, setMsg] = useState('')
  const [erro, setErro] = useState('')
  const mudou = rascunho !== null && rascunho.trim() !== (salva?.texto || '')

  async function salvar() {
    setErro(''); setMsg(''); setSalvando(true)
    try {
      const novo = await api(`/cobranca/orcamentos/${o.id}/observacao`, { metodo: 'PUT', corpo: { texto: rascunho.trim() } })
      aoMudar(novo); setRascunho(null); setMsg(novo.observacao_cobranca ? 'Observação salva.' : 'Observação apagada.')
    } catch (e) { setErro(`A observação não foi salva: ${e.message}`) } finally { setSalvando(false) }
  }

  return (
    <div className="observacao-cobranca" data-testid="observacao-cobranca">
      <label htmlFor={`obs-${o.id}`}>Observação da ocorrência</label>
      <textarea id={`obs-${o.id}`} rows={2} maxLength={1000} disabled={salvando} placeholder="Anotação livre (só a equipe vê)"
        value={rascunho ?? (salva?.texto || '')} onChange={(e) => { setRascunho(e.target.value); setMsg(''); setErro('') }} />
      {mudou && (
        <div className="acoes">
          <button type="button" onClick={salvar} disabled={salvando}>{salvando ? 'Salvando...' : 'Salvar observação'}</button>
          <button type="button" className="secundario" onClick={() => { setRascunho(null); setErro('') }} disabled={salvando}>Cancelar</button>
        </div>
      )}
      {erro && <div role="alert" className="aviso erro">{erro}</div>}
      {!mudou && (msg || salva) && (
        <span className="sutil" role="status">{msg}{msg && salva ? ' ' : ''}{salva ? `${salva.por_nome} · ${dataHora(salva.em)}` : ''}</span>
      )}
    </div>
  )
}
