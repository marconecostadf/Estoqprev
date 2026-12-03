import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import Midia from '../componentes/Midia'
import { dataHora, numeroBR, real } from '../formatos'

const FORMAS = { dinheiro: 'Dinheiro', pix: 'Pix direto', cartao: 'Cartão', outro: 'Outro' }
const SIT_LINK = { ativa: 'Ativo', paga: 'Pago', cancelada: 'Cancelado', vencida: 'Vencido' }

function Pendencia({ o, aoMudar, destaque }) {
  const [valorLink, setValorLink] = useState('')
  const [pag, setPag] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  async function gerar() {
    setErro(''); setOk('')
    const corpo = valorLink ? { valor: numeroBR(valorLink) } : {}
    try { aoMudar(await api(`/cobranca/orcamentos/${o.id}/link`, { metodo: 'POST', corpo })); setValorLink(''); setOk('Link de pagamento gerado. Envie pelo WhatsApp.') } catch (e) { setErro(e.message) }
  }
  async function registrar(e) {
    e.preventDefault(); setErro(''); setOk('')
    try {
      aoMudar(await api(`/cobranca/orcamentos/${o.id}/pagamentos`, { metodo: 'POST', corpo: { valor: numeroBR(pag.valor), forma: pag.forma, observacao: pag.observacao || null } }))
      setPag(null); setOk('Pagamento registrado.')
    } catch (err) { setErro(err.message) }
  }

  return (
    <li className={`cartao pendencia ${destaque ? 'destacada' : ''}`} data-testid="pendencia">
      <div className="pendencia-topo">
        {o.tem_foto ? <Midia pessoaId={o.pessoa_id} className="mini-foto" /> : <div className="midia-vazia mini-foto">Sem foto</div>}
        <div className="pendencia-info">
          <strong>{o.pessoa_nome || 'Pessoa não identificada'}</strong>
          <span className="sutil">{o.mercadinho_nome}{o.pessoa_apartamento ? ` · apto ${o.pessoa_apartamento}` : ''}{o.pessoa_telefone ? ` · ${o.pessoa_telefone}` : ' · sem telefone'}</span>
          <span className="sutil">Desde {dataHora(o.fechado_em)}</span>
        </div>
        <div className="pendencia-valor">
          <span className="sutil">falta</span>
          <strong>{real(o.saldo)}</strong>
          {o.pago > 0 && <span className="sutil">pago {real(o.pago)} de {real(o.total)}</span>}
        </div>
      </div>
      <ul className="mini">
        {o.itens.map((i, k) => <li key={k}>{i.quantidade}x {i.produto_nome}{i.tipo === 'pago' ? ' (pagou no caixa)' : ''}{i.preco_cobrado != null ? ` · ${real(i.quantidade * i.preco_cobrado)}` : ''}</li>)}
      </ul>
      {o.responsavel_nome && <div className="sutil">Responsável: {o.responsavel_nome}{o.responsavel_parentesco ? ` (${o.responsavel_parentesco})` : ''}</div>}
      <div className="sutil">{o.valor_abatido > 0 ? `Levou ${real(o.valor_retirado)} − pagou no caixa ${real(o.valor_abatido)} = ` : 'Total '}{real(o.total)} · preços já com o acréscimo de {o.percentual_acrescimo || 0}%</div>
      {o.link_ativo && (
        <div className="link-ativo">Link ativo: <a href={o.link_ativo.url} target="_blank" rel="noreferrer">{real(o.link_ativo.valor)}</a> · vence {dataHora(o.link_ativo.vence_em)}</div>
      )}
      <Aviso erro={erro} ok={ok} />
      <div className="acoes">
        <a className="botao whatsapp" href={o.whatsapp_url} target="_blank" rel="noreferrer">Enviar no WhatsApp</a>
        <input aria-label="Valor do link" className="valor-link" inputMode="decimal" placeholder={`valor (${real(o.saldo)})`} value={valorLink} onChange={(e) => setValorLink(e.target.value)} />
        <button onClick={gerar}>{o.link_ativo ? 'Gerar novo link' : 'Gerar link de pagamento'}</button>
        {!pag && <button className="secundario" onClick={() => setPag({ valor: '', forma: 'dinheiro', observacao: '' })}>Registrar pagamento</button>}
      </div>
      {pag && (
        <form className="linha-campos" onSubmit={registrar} aria-label="Registrar pagamento">
          <div><label htmlFor={`pv-${o.id}`}>Valor recebido</label><input id={`pv-${o.id}`} inputMode="decimal" value={pag.valor} onChange={(e) => setPag({ ...pag, valor: e.target.value })} required /></div>
          <div><label htmlFor={`pf-${o.id}`}>Forma</label>
            <select id={`pf-${o.id}`} value={pag.forma} onChange={(e) => setPag({ ...pag, forma: e.target.value })}>
              {Object.entries(FORMAS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
            </select></div>
          <div><label htmlFor={`po-${o.id}`}>Observação</label><input id={`po-${o.id}`} value={pag.observacao} onChange={(e) => setPag({ ...pag, observacao: e.target.value })} /></div>
          <div className="acoes"><button type="submit">Confirmar</button><button type="button" className="secundario" onClick={() => setPag(null)}>Cancelar</button></div>
        </form>
      )}
      {(o.pagamentos.length > 0 || o.links.length > 0) && (
        <details>
          <summary>Histórico de links e pagamentos</summary>
          <ul className="mini">
            {o.pagamentos.map((p) => <li key={p.id}>{dataHora(p.data)} · recebido {real(p.valor)} · {p.origem === 'asaas' ? 'Asaas' : FORMAS[p.forma] || p.forma}{p.funcionario_nome ? ` · ${p.funcionario_nome}` : ''}</li>)}
            {o.links.map((l) => <li key={l.id} className="sutil">{dataHora(l.criado_em)} · link {real(l.valor)} · {SIT_LINK[l.situacao]}</li>)}
          </ul>
        </details>
      )}
    </li>
  )
}

export default function Cobranca() {
  const [params] = useSearchParams()
  const destaque = params.get('o')
  const [f, setF] = useState({ mercadinho_id: '', de: '', ate: '' })
  const [dados, setDados] = useState(null)
  const [ind, setInd] = useState(null)
  const [erro, setErro] = useState('')

  const carregar = useCallback(() => {
    const q = new URLSearchParams()
    Object.entries(f).forEach(([k, v]) => v && q.set(k, v))
    const s = q.toString() ? `?${q}` : ''
    api(`/cobranca/pendencias${f.mercadinho_id ? `?mercadinho_id=${f.mercadinho_id}` : ''}`).then(setDados).catch((e) => setErro(e.message))
    api(`/cobranca/indicadores${s}`).then(setInd).catch(() => {})
  }, [f])
  useEffect(() => { carregar() }, [carregar])

  const campo = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const lista = dados ? [...dados.pendencias].sort((a, b) => (b.id === destaque) - (a.id === destaque)) : []
  return (
    <section>
      <div className="cabecalho"><h2>Cobrança e pagamentos pendentes</h2></div>
      <div className="filtros">
        <div><label htmlFor="cb-merc">Mercadinho</label>
          <select id="cb-merc" value={f.mercadinho_id} onChange={campo('mercadinho_id')}>
            <option value="">Todos</option>
            {(dados?.mercadinhos || []).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
          </select></div>
        <div><label htmlFor="cb-de">De</label><input id="cb-de" type="date" value={f.de} onChange={campo('de')} /></div>
        <div><label htmlFor="cb-ate">Até</label><input id="cb-ate" type="date" value={f.ate} onChange={campo('ate')} /></div>
      </div>
      <Aviso erro={erro} />
      {ind && (
        <div className="cartao" data-testid="indicadores">
          <div className="nums">
            <div className="num"><strong className="verde-texto">{real(ind.recuperado)}</strong><span>recuperado no período</span></div>
            <div className="num"><strong className="vermelho-texto">{real(ind.pendente)}</strong><span>pendente</span></div>
          </div>
          {ind.por_mercadinho.length > 0 && (
            <div className="tabela-rolagem">
              <table>
                <thead><tr><th>Mercadinho</th><th>Recuperado</th><th>Pendente</th><th>Pessoas devendo</th></tr></thead>
                <tbody>
                  {ind.por_mercadinho.map((m) => (
                    <tr key={m.mercadinho_id}><td>{m.mercadinho_nome}</td><td className="num-dir">{real(m.recuperado)}</td><td className="num-dir">{real(m.pendente)}</td><td className="num-dir">{m.pessoas_pendentes}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
      <h3 className="secao">Pendências {dados ? `(${dados.pendencias.length} · ${real(dados.total_pendente)})` : ''}</h3>
      {dados && lista.length === 0 && <p className="cartao">Nenhuma pendência.</p>}
      <ul className="lista">
        {lista.map((o) => (
          <Pendencia key={o.id} o={o} destaque={o.id === destaque}
            aoMudar={(novo) => setDados((d) => ({ ...d, pendencias: novo.situacao === 'pendente' ? d.pendencias.map((x) => (x.id === novo.id ? novo : x)) : d.pendencias.filter((x) => x.id !== novo.id) }))} />
        ))}
      </ul>
    </section>
  )
}
