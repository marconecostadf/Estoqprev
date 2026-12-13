import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import CampoData from '../componentes/CampoData'
import { dataHora, real } from '../formatos'

// Recebimento estoque central: o que foi comprado para o central (quantidade a mais do Peguei, item direto para o
// central e Abastecimento do estoque central) só entra no saldo depois de conferido aqui, com a validade.
function Linha({ r, aoConfirmar, aoDesconsiderar }) {
  const [perguntando, setPerguntando] = useState(false)
  const [qtd, setQtd] = useState(String(r.quantidade))
  const [validade, setValidade] = useState('')
  const [semValidade, setSemValidade] = useState(false)
  const [obs, setObs] = useState('')
  const n = qtd === '' ? NaN : parseInt(qtd, 10)
  const diverg = Number.isNaN(n) ? 0 : n - r.quantidade
  return (
    <li className="cartao" data-testid="item-recebimento-central">
      <div className="item">
        <span><strong>{r.produto_nome}</strong>{r.codigo_barras && <span className="sutil"> · {r.codigo_barras}</span>}</span>
        <strong>Comprado: {r.quantidade} un</strong>
      </div>
      <div className="sutil">{r.origem_nome} · comprado por {r.comprado_por_nome} em {dataHora(r.criado_em)} · {real(r.custo_unitario)} por unidade</div>
      <form className="form-recebimento" onSubmit={(e) => { e.preventDefault(); aoConfirmar(r, { n, validade, semValidade, obs }) }}>
        <div className="linha-campos">
          <div>
            <label htmlFor={`rc-qtd-${r.id}`}>Quantidade que chegou</label>
            <input id={`rc-qtd-${r.id}`} type="text" inputMode="numeric" value={qtd} onFocus={(e) => e.target.select()}
              onChange={(e) => setQtd(e.target.value.replace(/\D/g, ''))} required />
          </div>
          <div>
            <label htmlFor={`rc-val-${r.id}`}>Validade</label>
            <CampoData id={`rc-val-${r.id}`} value={validade} onChange={setValidade} disabled={semValidade} />
            <label className="caixa"><input type="checkbox" checked={semValidade} onChange={(e) => setSemValidade(e.target.checked)} /> Produto sem validade</label>
          </div>
        </div>
        {diverg !== 0 && (
          <>
            <p className="aviso erro divergencia" data-testid="divergencia">
              Divergência: {diverg > 0 ? `${diverg} a mais` : `${-diverg} a menos`} (fica registrada)
            </p>
            <label htmlFor={`rc-obs-${r.id}`}>Observação</label>
            <input id={`rc-obs-${r.id}`} value={obs} onChange={(e) => setObs(e.target.value)} />
          </>
        )}
        <div className="acoes">
          <button type="submit">Confirmar recebimento</button>
          {!perguntando && <button type="button" className="secundario" onClick={() => setPerguntando(true)}>Desconsiderar</button>}
        </div>
        {perguntando && (
          <div className="aviso" data-testid="confirmar-desconsiderar">
            <p>Desconsiderar este registro? Ele sai da lista e nenhuma quantidade é alterada.</p>
            <button type="button" className="perigo" onClick={() => aoDesconsiderar(r)}>Sim, desconsiderar</button>{' '}
            <button type="button" className="secundario" onClick={() => setPerguntando(false)}>Não</button>
          </div>
        )}
      </form>
    </li>
  )
}

export default function RecebimentoCentral() {
  const [itens, setItens] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  const carregar = useCallback(() => api('/recebimento-central').then(setItens).catch((e) => setErro(e.message)), [])
  useEffect(() => { carregar() }, [carregar])

  async function confirmar(r, { n, validade, semValidade, obs }) {
    setErro(''); setOk('')
    if (n > 0 && !validade && !semValidade) { setErro(`${r.produto_nome}: informe a validade ou marque "Produto sem validade".`); return }
    try {
      const res = await api(`/recebimento-central/${r.id}/confirmar`, { metodo: 'POST', corpo: {
        quantidade_recebida: n, validade: semValidade ? null : validade || null, sem_validade: semValidade, observacao: obs || undefined } })
      setOk(res.divergencia ? `${r.produto_nome}: recebido com divergência de ${res.divergencia > 0 ? '+' : ''}${res.divergencia} un (registrada).`
        : `${r.produto_nome}: ${n} un entraram no estoque central.`)
      await carregar()
    } catch (e) { setErro(e.message); if (e.status === 409) carregar() }
  }

  async function desconsiderar(r) {
    setErro(''); setOk('')
    try {
      await api(`/recebimento-central/${r.id}/desconsiderar`, { metodo: 'POST' })
      setOk(`${r.produto_nome}: registro desconsiderado (nenhuma quantidade foi alterada).`)
      await carregar()
    } catch (e) { setErro(e.message); if (e.status === 409) carregar() }
  }

  return (
    <section>
      <div className="cabecalho">
        <h2>Recebimento estoque central</h2>
        <button className="secundario nao-imprimir" onClick={() => window.print()}>Imprimir</button>
      </div>
      <p className="sutil">Compras para o estoque central. Confira a quantidade e digite a validade: só então o produto entra no saldo.</p>
      <Aviso erro={erro} ok={ok} />
      {itens && itens.length === 0 && <p className="cartao">Nada a receber agora.</p>}
      <ul className="lista">
        {(itens || []).map((r) => <Linha key={r.id} r={r} aoConfirmar={confirmar} aoDesconsiderar={desconsiderar} />)}
      </ul>
    </section>
  )
}
