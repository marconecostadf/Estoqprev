import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import Midia from '../componentes/Midia'
import { dataHora, numeroBR, real } from '../formatos'
import { baixarRelatorioCobranca } from '../relatorioCobranca'

const FORMAS = { dinheiro: 'Dinheiro', pix: 'Pix direto', cartao: 'Cartão', outro: 'Outro' }
const SIT_LINK = { ativa: 'Ativo', paga: 'Pago', cancelada: 'Cancelado', vencida: 'Vencido' }

function textoBusca(o) {
  return [o.pessoa_nome || 'Pessoa não identificada', o.pessoa_apartamento, o.pessoa_telefone, o.responsavel_nome, o.mercadinho_nome]
    .filter(Boolean).join(' ').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
}

// Ordem por pessoa (15/12/2026): nome em ordem alfabética; quem não tem nome vai para o fim; depois a mais antiga.
function porPessoa(a, b) {
  const na = a.pessoa_nome || '', nb = b.pessoa_nome || ''
  if (!na !== !nb) return na ? -1 : 1
  return na.localeCompare(nb, 'pt-BR', { sensitivity: 'base' }) || String(a.fechado_em).localeCompare(String(b.fechado_em))
}

function Pendencia({ o, aoMudar, destaque, marcada, aoMarcar }) {
  const [valorLink, setValorLink] = useState('')
  const [pag, setPag] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  async function gerar() {
    setErro(''); setOk('')
    const corpo = valorLink ? { valor: numeroBR(valorLink) } : {}
    try { aoMudar(await api(`/cobranca/orcamentos/${o.id}/link`, { metodo: 'POST', corpo })); setValorLink(''); setOk('Link de pagamento gerado. Envie pelo WhatsApp.') } catch (e) { setErro(e.message) }
  }
  async function gerarPix() {
    setErro(''); setOk('')
    try {
      const r = await api('/cobranca/pix-lote', { metodo: 'POST', corpo: { orcamento_ids: [o.id] } })
      if (r.erros.length) setErro(r.erros[0].erro)
      else { aoMudar(r.pendencias[0]); setOk('Pix copia e cola gerado. Envie pelo WhatsApp.') }
    } catch (e) { setErro(e.message) }
  }
  async function copiarPix() {
    try { await navigator.clipboard.writeText(o.pix.codigo); setOk('Pix copia e cola copiado.') } catch { setErro('Não deu para copiar. Selecione o código e copie.') }
  }
  async function darBaixaPix() {
    setErro(''); setOk('')
    try {
      aoMudar(await api(`/cobranca/orcamentos/${o.id}/pagamentos`, { metodo: 'POST', corpo: { valor: o.pix.valor, forma: 'pix', observacao: `Pix copia e cola ${o.pix.identificador}` } }))
      setOk('Baixa do Pix registrada.')
    } catch (e) { setErro(e.message) }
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
      <label className="marcar-lote">
        <input type="checkbox" checked={marcada} onChange={aoMarcar} aria-label={`Marcar ${o.pessoa_nome || 'pessoa não identificada'} para cobrança`} />
        Marcar para cobrança
      </label>
      <div className="pendencia-topo">
        {o.tem_foto ? <Midia pessoaId={o.pessoa_id} className="mini-foto" /> : <div className="midia-vazia mini-foto">Sem foto</div>}
        <div className="pendencia-info">
          <strong>{o.pessoa_nome || 'Pessoa não identificada'}</strong>
          <span className="sutil">{o.mercadinho_nome}{o.pessoa_apartamento ? ` · apto ${o.pessoa_apartamento}` : ''}{o.pessoa_telefone ? ` · ${o.pessoa_telefone}` : ' · sem telefone'}</span>
          <span className="sutil">Evento{o.ocorrencia_numero ? ` #${o.ocorrencia_numero}` : ''} em {dataHora(o.evento_em || o.fechado_em)}</span>
        </div>
        <div className="pendencia-valor">
          <span className="sutil">falta</span>
          <strong>{real(o.saldo)}</strong>
          {o.pago > 0 && <span className="sutil">pago {real(o.pago)} de {real(o.total)}</span>}
        </div>
      </div>
      <ul className="mini">
        {o.itens.map((i, k) => <li key={k}>{i.quantidade}x {i.produto_nome}{i.tipo === 'pago' ? ' (pagou no caixa)' : ''}{i.quantidade_paga ? ` (${i.quantidade_paga} pago)` : ''}{i.preco_cobrado != null ? ` · ${real(i.quantidade * i.preco_cobrado)}` : ''}</li>)}
      </ul>
      {o.responsavel_nome && <div className="sutil">Responsável: {o.responsavel_nome}{o.responsavel_parentesco ? ` (${o.responsavel_parentesco})` : ''}</div>}
      <div className="sutil">{o.valor_abatido > 0 ? `Levou ${real(o.valor_retirado)} − pagou no caixa ${real(o.valor_abatido)} = ` : 'Total '}{real(o.total)}</div>
      {o.link_ativo && (
        <div className="link-ativo">Link ativo: <a href={o.link_ativo.url} target="_blank" rel="noreferrer">{real(o.link_ativo.valor)}</a> · vence {dataHora(o.link_ativo.vence_em)}</div>
      )}
      {o.pix && (
        <div className={`pix-cobranca ${o.pix.desatualizado ? 'desatualizado' : ''}`} data-testid="pix">
          <div><strong>Pix copia e cola {real(o.pix.valor)}</strong> · gerado {dataHora(o.pix.gerado_em)} · <span className="etiqueta-baixa">Aguardando baixa manual</span></div>
          {o.pix.desatualizado
            ? <div className="sutil">O saldo mudou depois deste Pix. Gere um Pix novo antes de enviar.</div>
            : <code className="pix-codigo">{o.pix.codigo}</code>}
          {!o.pix.desatualizado && (
            <div className="acoes">
              <button type="button" className="secundario" onClick={copiarPix}>Copiar Pix</button>
              <button type="button" onClick={darBaixaPix}>Dar baixa do Pix ({real(o.pix.valor)})</button>
            </div>
          )}
        </div>
      )}
      <Aviso erro={erro} ok={ok} />
      <div className="acoes">
        <a className="botao whatsapp" href={o.whatsapp_url} target="_blank" rel="noreferrer">Enviar no WhatsApp</a>
        <button type="button" onClick={gerarPix}>{o.pix && !o.pix.desatualizado ? 'Gerar Pix de novo' : 'Gerar Pix copia e cola'}</button>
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
  const [busca, setBusca] = useState('')
  const [soBaixa, setSoBaixa] = useState(false)
  const [marcadas, setMarcadas] = useState(() => new Set())
  const [lote, setLote] = useState(null)
  const [gerando, setGerando] = useState(false)

  const carregar = useCallback(() => {
    const q = new URLSearchParams()
    Object.entries(f).forEach(([k, v]) => v && q.set(k, v))
    const s = q.toString() ? `?${q}` : ''
    api(`/cobranca/pendencias${f.mercadinho_id ? `?mercadinho_id=${f.mercadinho_id}` : ''}`).then(setDados).catch((e) => setErro(e.message))
    api(`/cobranca/indicadores${s}`).then(setInd).catch(() => {})
  }, [f])
  useEffect(() => { carregar() }, [carregar])

  const campo = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const termo = busca.trim().normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  const lista = dados
    ? dados.pendencias.filter((o) => (!termo || textoBusca(o).includes(termo)) && (!soBaixa || o.baixa_manual))
      .sort((a, b) => (b.id === destaque) - (a.id === destaque) || porPessoa(a, b))
    : []
  const selecionadas = (dados?.pendencias || []).filter((o) => marcadas.has(o.id))
  const totalMarcado = selecionadas.reduce((t, o) => t + o.saldo, 0)
  const todasVisiveis = lista.length > 0 && lista.every((o) => marcadas.has(o.id))

  function marcar(id) {
    setMarcadas((m) => { const n = new Set(m); if (n.has(id)) n.delete(id); else n.add(id); return n })
  }
  function marcarVisiveis() {
    setMarcadas((m) => { const n = new Set(m); lista.forEach((o) => (todasVisiveis ? n.delete(o.id) : n.add(o.id))); return n })
  }
  function trocar(novos) {
    setDados((d) => {
      const por = new Map(novos.map((x) => [x.id, x]))
      return { ...d, pendencias: d.pendencias.map((x) => por.get(x.id) || x).filter((x) => x.situacao === 'pendente') }
    })
  }
  async function baixarPdf(r) {
    try { await baixarRelatorioCobranca(r) } catch { setErro('Não deu para montar o relatório em PDF. Tente o botão Baixar relatório.') }
  }
  async function gerarLote() {
    setErro(''); setLote(null); setGerando(true)
    try {
      const r = await api('/cobranca/pix-lote', { metodo: 'POST', corpo: { orcamento_ids: selecionadas.map((o) => o.id) } })
      trocar(r.pendencias)
      setLote(r)
      if (r.pendencias.length) baixarPdf(r)
      const comErro = new Set(r.erros.map((e) => e.orcamento_id))
      setMarcadas((m) => new Set([...m].filter((id) => comErro.has(id))))
    } catch (e) { setErro(e.message) } finally { setGerando(false) }
  }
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
      {dados && dados.pendencias.length > 0 && (
        <div className="cartao barra-lote" data-testid="barra-lote">
          <div><label htmlFor="cb-busca">Buscar pessoa</label>
            <input id="cb-busca" type="search" placeholder="Nome, apto ou telefone" value={busca} onChange={(e) => setBusca(e.target.value)} /></div>
          <label className="linha"><input type="checkbox" checked={soBaixa} onChange={(e) => setSoBaixa(e.target.checked)} /> Só as que aguardam baixa manual</label>
          <div className="acoes">
            <button type="button" className="secundario" onClick={marcarVisiveis} disabled={lista.length === 0}>
              {todasVisiveis ? 'Desmarcar todas' : `Marcar todas${termo ? ' da busca' : ''} (${lista.length})`}
            </button>
            {marcadas.size > 0 && <button type="button" className="secundario" onClick={() => setMarcadas(new Set())}>Limpar marcação</button>}
            <button type="button" onClick={gerarLote} disabled={selecionadas.length === 0 || gerando}>
              {gerando ? 'Gerando...' : `Gerar cobrança das marcadas (${selecionadas.length} · ${real(totalMarcado)})`}
            </button>
          </div>
          <span className="sutil">Cada pessoa marcada recebe um Pix copia e cola do saldo em aberto e fica marcada para baixa manual (o Pix não avisa quando foi pago).</span>
        </div>
      )}
      {lote && (
        <div className="cartao" data-testid="resultado-lote">
          <strong>{lote.gerados === 1 ? '1 Pix gerado' : `${lote.gerados} Pix gerados`}, aguardando baixa manual.</strong>
          {lote.pendencias.length > 0 && <span className="sutil"> Envie pelo WhatsApp:</span>}
          <ul className="mini">
            {lote.pendencias.map((o) => (
              <li key={o.id}>{o.pessoa_nome || 'Pessoa não identificada'} · {real(o.saldo)} · {o.pessoa_telefone
                ? <a href={o.whatsapp_url} target="_blank" rel="noreferrer">Enviar no WhatsApp</a>
                : <span className="sutil">sem telefone</span>}</li>
            ))}
          </ul>
          {lote.erros.length > 0 && (
            <div role="alert" className="aviso erro">Não deu para gerar:
              <ul className="mini">{lote.erros.map((e) => <li key={e.orcamento_id}>{e.pessoa_nome}: {e.erro}</li>)}</ul>
            </div>
          )}
          <div className="acoes">
            {lote.pendencias.length > 0 && <button type="button" onClick={() => baixarPdf(lote)}>Baixar relatório em PDF</button>}
            <button type="button" className="secundario" onClick={() => setLote(null)}>Fechar</button>
          </div>
        </div>
      )}
      {dados && dados.pendencias.length === 0 && <p className="cartao">Nenhuma pendência.</p>}
      {dados && dados.pendencias.length > 0 && lista.length === 0 && <p className="cartao">Nenhuma pessoa encontrada na busca.</p>}
      <ul className="lista">
        {lista.map((o) => (
          <Pendencia key={o.id} o={o} destaque={o.id === destaque} marcada={marcadas.has(o.id)} aoMarcar={() => marcar(o.id)}
            aoMudar={(novo) => setDados((d) => ({ ...d, pendencias: novo.situacao === 'pendente' ? d.pendencias.map((x) => (x.id === novo.id ? novo : x)) : d.pendencias.filter((x) => x.id !== novo.id) }))} />
        ))}
      </ul>
    </section>
  )
}
