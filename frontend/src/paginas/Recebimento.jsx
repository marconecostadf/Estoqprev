import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import Validade from '../componentes/Validade'
import { dataHora } from '../formatos'

function Linha({ s, aoReceber }) {
  const [qtd, setQtd] = useState(String(s.quantidade))
  const [obs, setObs] = useState('')
  const n = parseInt(qtd, 10)
  const diverg = Number.isNaN(n) ? 0 : n - s.quantidade
  return (
    <li className={`sep ${s.situacao_validade || ''}`} data-testid="item-recebimento">
      <div className="item">
        <span><strong>{s.produto_nome}</strong> <span className="sutil">· {s.produto_codigo}{s.codigo_barras ? ` · ${s.codigo_barras}` : ''}</span></span>
        <strong>Enviado: {s.quantidade} un</strong>
      </div>
      <Validade s={s} />
      <div className="sutil">
        {s.origem === 'compra' ? 'Compra no mercado' : 'Estoque central'} · enviado por {s.enviado_por_nome} em {dataHora(s.enviado_em)}
      </div>
      <form className="form-recebimento nao-imprimir" onSubmit={(e) => { e.preventDefault(); aoReceber(s, n, obs) }}>
        <div className="campo">
          <label htmlFor={`rec-${s.id}`}>Quantidade que chegou</label>
          <input id={`rec-${s.id}`} type="number" min="0" value={qtd} onChange={(e) => setQtd(e.target.value)} required />
        </div>
        {diverg !== 0 && (
          <div className="campo">
            <label htmlFor={`obs-${s.id}`}>Observação</label>
            <input id={`obs-${s.id}`} value={obs} onChange={(e) => setObs(e.target.value)} />
          </div>
        )}
        <button type="submit">Confirmar recebimento</button>
        {diverg !== 0 && (
          <p className="aviso erro divergencia" data-testid="divergencia">
            Divergência: {diverg > 0 ? `${diverg} a mais` : `${-diverg} a menos`} (fica registrada)
          </p>
        )}
      </form>
    </li>
  )
}

export default function Recebimento() {
  const [dados, setDados] = useState(null)
  const [mercadinho, setMercadinho] = useState('')
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  const carregar = useCallback(() => api('/separacao?situacao=enviada').then(setDados).catch((e) => setErro(e.message)), [])
  useEffect(() => { carregar() }, [carregar])

  const grupos = (dados?.mercadinhos || []).filter((g) => !mercadinho || g.mercadinho_id === mercadinho)

  async function receber(s, quantidade, observacao) {
    setErro(''); setOk('')
    try {
      const r = await api(`/separacao/${s.id}/receber`, { metodo: 'POST', corpo: { quantidade_recebida: quantidade, observacao: observacao || undefined } })
      setOk(r.divergencia === 0 ? `${s.produto_nome}: recebido.`
        : `${s.produto_nome}: recebido com divergência de ${r.divergencia > 0 ? '+' : ''}${r.divergencia} un (registrada).`)
      await carregar()
    } catch (e) { setErro(e.message) }
  }

  async function receberTudo(g) {
    setErro(''); setOk('')
    try {
      const r = await api('/separacao/receber-tudo', { metodo: 'POST', corpo: { ids: g.itens.map((i) => i.id) } })
      setOk(`${r.feitos.length} item(ns) de ${g.mercadinho_nome} recebidos sem divergência.`)
      if (r.erros.length) setErro(r.erros.map((e) => e.erro).join(' '))
      await carregar()
    } catch (e) { setErro(e.message) }
  }

  return (
    <section>
      <div className="cabecalho">
        <h2>Recebimento no mercadinho</h2>
        <button className="secundario nao-imprimir" onClick={() => window.print()}>Imprimir</button>
      </div>
      <div className="filtros nao-imprimir">
        <div>
          <label htmlFor="rec-merc">Mercadinho</label>
          <select id="rec-merc" value={mercadinho} onChange={(e) => setMercadinho(e.target.value)}>
            <option value="">Todos</option>
            {(dados?.mercadinhos || []).map((g) => <option key={g.mercadinho_id} value={g.mercadinho_id}>{g.mercadinho_nome}</option>)}
          </select>
        </div>
      </div>
      <Aviso erro={erro} ok={ok} />
      {dados && grupos.length === 0 && <p className="cartao">Nada a receber agora.</p>}
      {grupos.map((g) => (
        <div key={g.mercadinho_id} className="cartao grupo-sep" data-testid="grupo-recebimento">
          <div className="cabecalho">
            <h3>{g.mercadinho_nome}</h3>
            <button className="secundario nao-imprimir" onClick={() => receberTudo(g)}>Chegou tudo certo</button>
          </div>
          <ul className="lista">
            {g.itens.map((s) => <Linha key={s.id} s={s} aoReceber={receber} />)}
          </ul>
        </div>
      ))}
    </section>
  )
}
