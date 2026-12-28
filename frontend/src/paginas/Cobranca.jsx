import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { Miniatura } from '../componentes/Midia'
import { dataHora, numeroBR, real } from '../formatos'
import { IconesContato, MarcaContato, registrarContato, urlDoGrupo } from '../componentes/ContatoCobranca'
import ObservacaoCobranca from '../componentes/ObservacaoCobranca'
import { baixarRelatorioCobranca } from '../relatorioCobranca'

export const FORMAS = { dinheiro: 'Dinheiro', pix: 'Pix direto', cartao: 'Cartão', outro: 'Outro' }
export const SIT_LINK = { ativa: 'Ativo', paga: 'Pago', cancelada: 'Cancelado', vencida: 'Vencido' }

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

const dataCurta = (d) => (d ? new Date(d).toLocaleDateString('pt-BR') : '')

// Pix copia e cola gerado = cobrado; fica aguardando a baixa manual (15/12/2026).
export function PixBloco({ px, titulo, aoDarBaixa, extra }) {
  const [msg, setMsg] = useState('')
  const [baixando, setBaixando] = useState(false)
  async function baixar() {
    setBaixando(true)
    try { await aoDarBaixa() } finally { setBaixando(false) }
  }
  async function copiar() {
    try { await navigator.clipboard.writeText(px.codigo); setMsg('Pix copia e cola copiado.') } catch { setMsg('Não deu para copiar. Selecione o código e copie.') }
  }
  return (
    <div className={`pix-cobranca ${px.desatualizado ? 'desatualizado' : ''}`} data-testid="pix">
      <div><strong>{titulo} {real(px.valor)}</strong> · <span className="etiqueta-baixa">Cobrado em {dataCurta(px.gerado_em)} · aguardando baixa</span></div>
      {px.desatualizado
        ? <div className="sutil">O saldo mudou depois deste Pix. Gere um Pix novo antes de enviar.</div>
        : <code className="pix-codigo">{px.codigo}</code>}
      {!px.desatualizado && (
        <div className="acoes">
          {extra}
          <button type="button" className="secundario" onClick={copiar}>Copiar Pix</button>
          <button type="button" onClick={baixar} disabled={baixando}>{baixando ? 'Dando baixa...' : `Dar baixa do Pix (${real(px.valor)})`}</button>
        </div>
      )}
      {msg && <span className="sutil">{msg}</span>}
    </div>
  )
}

// Contato feito pelo nome no grupo vale para várias cobranças: a marca aparece uma vez só, no cabeçalho do grupo.
const doGrupo = (c) => c.orcamento_ids?.length > 1

function Pendencia({ o, aoMudar, destaque, marcada, aoMarcar, noGrupo, aoGerarPix, aoBaixar }) {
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
      const r = await api('/cobranca/pix-lote', { metodo: 'POST', corpo: { orcamento_ids: [o.id], agrupar: false } })
      if (r.erros.length) setErro(r.erros[0].erro)
      else { aoMudar([...r.pendencias, ...(r.afetadas || [])]); setOk('Pix copia e cola gerado. Envie pelo WhatsApp.'); aoGerarPix?.(r) }
    } catch (e) { setErro(e.message) }
  }
  async function darBaixaPix() {
    setErro(''); setOk('')
    try {
      const r = await api('/cobranca/baixa-pix', { metodo: 'POST', corpo: { orcamento_ids: [o.id] } })
      if (r.erros.length) setErro(r.erros[0].erro)
      else aoBaixar(r)
    } catch (e) { setErro(e.message) }
  }
  async function contatar(canal) {
    setErro('')
    try { aoMudar(await registrarContato([o.id], canal)) } catch (e) { setErro(`O contato não foi marcado: ${e.message}`) }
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
        {o.tem_foto ? <Miniatura caminho={`/pessoas/${o.pessoa_id}/midia/foto`} /> : <div className="midia-vazia mini-foto">Sem foto</div>}
        <div className="pendencia-info">
          <span className="nome-contato"><strong>{o.pessoa_nome || 'Pessoa não identificada'}</strong>{!noGrupo && <IconesContato o={o} aoContatar={contatar} />}</span>
          <span className="sutil">{o.mercadinho_nome}{o.pessoa_apartamento ? ` · apto ${o.pessoa_apartamento}` : ''}{o.pessoa_telefone ? ` · ${o.pessoa_telefone}` : ' · sem telefone'}</span>
          <span className="sutil">Evento{o.ocorrencia_numero ? ` #${o.ocorrencia_numero}` : ''} em {dataHora(o.evento_em || o.fechado_em)}</span>
        </div>
        <div className="pendencia-valor">
          <span className="sutil">falta</span>
          <strong>{real(o.saldo)}</strong>
          {o.pago > 0 && <span className="sutil">pago {real(o.pago)} de {real(o.total)}</span>}
        </div>
      </div>
      <MarcaContato contatos={noGrupo ? o.contatos?.filter((c) => !doGrupo(c)) : o.contatos} aoMudar={aoMudar} aoErro={setErro} />
      <ul className="mini">
        {o.itens.map((i, k) => <li key={k}>{i.quantidade}x {i.produto_nome}{i.tipo === 'pago' ? ' (pagou no caixa)' : ''}{i.quantidade_paga ? ` (${i.quantidade_paga} pago)` : ''}{i.preco_cobrado != null ? ` · ${real(i.quantidade * i.preco_cobrado)}` : ''}</li>)}
      </ul>
      {o.responsavel_nome && <div className="sutil">Responsável: {o.responsavel_nome}{o.responsavel_parentesco ? ` (${o.responsavel_parentesco})` : ''}</div>}
      <div className="sutil">{o.valor_abatido > 0 ? `Levou ${real(o.valor_retirado)} − pagou no caixa ${real(o.valor_abatido)} = ` : 'Total '}{real(o.total)}</div>
      {o.link_ativo && (
        <div className="link-ativo">Link ativo: <a href={o.link_ativo.url} target="_blank" rel="noreferrer">{real(o.link_ativo.valor)}</a> · vence {dataHora(o.link_ativo.vence_em)}</div>
      )}
      {o.pix && o.pix.grupo_id && !o.pix.desatualizado && (
        <div className="pix-cobranca" data-testid="pix-no-grupo">
          <span><span className="etiqueta-baixa">Cobrado em {dataCurta(o.pix.gerado_em)} · aguardando baixa</span> junto no Pix de {real(o.pix.valor)}{noGrupo ? ' (acima)' : ''}</span>
        </div>
      )}
      {o.pix && !(o.pix.grupo_id && !o.pix.desatualizado) && (
        <PixBloco px={o.pix} titulo="Pix copia e cola" aoDarBaixa={darBaixaPix} />
      )}
      <ObservacaoCobranca o={o} aoMudar={aoMudar} />
      <Aviso erro={erro} ok={ok} />
      <div className="acoes">
        <a className="botao whatsapp" href={o.whatsapp_url} target="_blank" rel="noreferrer" onClick={() => contatar('whatsapp')}>Enviar no WhatsApp</a>
        <button type="button" onClick={gerarPix}>{o.pix && !o.pix.desatualizado ? 'Gerar Pix só desta' : 'Gerar Pix copia e cola'}</button>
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

// Várias cobranças da mesma pessoa (15/12/2026): um grupo com o total, para cobrar tudo num Pix só ou cada uma.
function GrupoPessoa({ itens, marcadas, aoMarcarGrupo, aoMudar, aoGerarPix, aoBaixar, children }) {
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const o = itens[0]
  const total = itens.reduce((t, x) => t + x.saldo, 0)
  const todas = itens.every((x) => marcadas.has(x.id))
  const comPix = itens.find((x) => x.pix?.grupo_id && !x.pix.desatualizado)
  const nome = o.pessoa_nome || 'Pessoa não identificada'
  async function cobrarTudo() {
    setErro(''); setOk('')
    try {
      const r = await api('/cobranca/pix-lote', { metodo: 'POST', corpo: { orcamento_ids: itens.map((x) => x.id), agrupar: true } })
      if (r.erros.length) setErro(r.erros.map((e) => e.erro).join(' '))
      aoMudar([...r.pendencias, ...(r.afetadas || [])], r)
      if (r.pendencias.length) { setOk('Pix com o total gerado. Envie pelo WhatsApp.'); aoGerarPix?.(r) }
    } catch (e) { setErro(e.message) }
  }
  const contatos = [...new Map(itens.flatMap((x) => x.contatos || []).filter(doGrupo).map((c) => [c.id, c])).values()]
    .sort((a, b) => String(b.data).localeCompare(String(a.data)))
  async function contatar(canal, ids = itens.map((x) => x.id)) {
    setErro('')
    try { aoMudar(await registrarContato(ids, canal)) } catch (e) { setErro(`O contato não foi marcado: ${e.message}`) }
  }
  async function baixaTudo() {
    setErro(''); setOk('')
    try {
      const r = await api('/cobranca/baixa-pix', { metodo: 'POST', corpo: { orcamento_ids: [comPix.id] } })
      if (r.erros.length) setErro(r.erros[0].erro)
      else aoBaixar(r)
    } catch (e) { setErro(e.message) }
  }
  return (
    <li className="cartao grupo-pessoa" data-testid="grupo-pessoa">
      <div className="grupo-topo">
        <label className="marcar-lote">
          <input type="checkbox" checked={todas} onChange={() => aoMarcarGrupo(!todas)} aria-label={`Marcar todas de ${nome}`} />
        </label>
        <div className="pendencia-info">
          <span className="nome-contato"><strong>{nome}</strong><IconesContato o={o} url={o.pessoa_telefone && urlDoGrupo(itens)} aoContatar={(canal) => contatar(canal)} /></span>
          <span className="sutil">{itens.length} cobranças{o.pessoa_apartamento ? ` · apto ${o.pessoa_apartamento}` : ''}{o.pessoa_telefone ? ` · ${o.pessoa_telefone}` : ' · sem telefone'}</span>
        </div>
        <div className="pendencia-valor"><span className="sutil">total</span><strong>{real(total)}</strong></div>
      </div>
      <MarcaContato contatos={contatos} aoMudar={aoMudar} aoErro={setErro} />
      {comPix
        ? <PixBloco px={comPix.pix} titulo={`Pix de ${comPix.pix.orcamento_ids?.length || itens.length} cobranças`} aoDarBaixa={baixaTudo}
            extra={o.pessoa_telefone ? <a className="botao whatsapp" href={comPix.whatsapp_url} target="_blank" rel="noreferrer" onClick={() => contatar('whatsapp', comPix.pix.orcamento_ids)}>Enviar no WhatsApp</a> : null} />
        : null}
      <Aviso erro={erro} ok={ok} />
      <div className="acoes">
        <button type="button" onClick={cobrarTudo}>{comPix ? 'Gerar Pix do total de novo' : 'Cobrar tudo junto'} ({real(total)})</button>
        <span className="sutil">ou cobre cada uma abaixo</span>
      </div>
      <ul className="lista">{children}</ul>
    </li>
  )
}

// O que saiu do Pix em lote: o link do WhatsApp de cada um, os erros e o relatório em PDF.
export function ResultadoLote({ lote, aoContatar, aoBaixar, aoFechar }) {
  return (
    <div className="cartao" data-testid="resultado-lote">
      <strong>{lote.gerados === 1 ? '1 Pix gerado' : `${lote.gerados} Pix gerados`}, aguardando baixa manual.</strong>
      {lote.pendencias.length > 0 && <span className="sutil"> Envie pelo WhatsApp:</span>}
      <ul className="mini">
        {lote.pendencias.filter((o, k, t) => !o.pix?.grupo_id || t.findIndex((x) => x.pix?.grupo_id === o.pix.grupo_id) === k).map((o) => (
          <li key={o.id}>{o.pessoa_nome || 'Pessoa não identificada'} · {real(o.pix?.valor ?? o.saldo)}{o.pix?.grupo_id ? ` (${o.pix.orcamento_ids.length} cobranças)` : ''} · {o.pessoa_telefone
            ? <a href={o.whatsapp_url} target="_blank" rel="noreferrer" onClick={() => aoContatar(o)}>Enviar no WhatsApp</a>
            : <span className="sutil">sem telefone</span>}</li>
        ))}
      </ul>
      {lote.erros.length > 0 && (
        <div role="alert" className="aviso erro">Não deu para gerar:
          <ul className="mini">{lote.erros.map((e) => <li key={e.orcamento_id}>{e.pessoa_nome}: {e.erro}</li>)}</ul>
        </div>
      )}
      <div className="acoes">
        {lote.pendencias.length > 0 && <button type="button" onClick={aoBaixar}>Baixar relatório em PDF</button>}
        <button type="button" className="secundario" onClick={aoFechar}>Fechar</button>
      </div>
    </div>
  )
}

export default function Cobranca() {
  const [params] = useSearchParams()
  const destaque = params.get('o')
  const [f, setF] = useState({ mercadinho_id: '', de: '', ate: '' })
  const [dados, setDados] = useState(null)
  const [ind, setInd] = useState(null)
  const [erro, setErro] = useState('')
  const [baixa, setBaixa] = useState(null)
  const [busca, setBusca] = useState('')
  const [soBaixa, setSoBaixa] = useState(false)
  const [marcadas, setMarcadas] = useState(() => new Set())
  const [lote, setLote] = useState(null)
  const [gerando, setGerando] = useState(false)
  const [agrupar, setAgrupar] = useState(true)

  const carregarIndicadores = useCallback(() => {
    const q = new URLSearchParams()
    Object.entries(f).forEach(([k, v]) => v && q.set(k, v))
    api(`/cobranca/indicadores${q.toString() ? `?${q}` : ''}`).then(setInd).catch(() => {})
  }, [f])
  const carregar = useCallback(() => {
    api(`/cobranca/pendencias${f.mercadinho_id ? `?mercadinho_id=${f.mercadinho_id}` : ''}`).then(setDados).catch((e) => setErro(e.message))
    carregarIndicadores()
  }, [f, carregarIndicadores])
  useEffect(() => { carregar() }, [carregar])
  useEffect(() => {
    if (!baixa) return undefined
    const t = setTimeout(() => setBaixa(null), 8000)
    return () => clearTimeout(t)
  }, [baixa])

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
  // agrupa por pessoa mantendo a ordem da lista
  const grupos = []
  const porChave = new Map()
  for (const o of lista) {
    const k = o.pessoa_id || o.id
    if (!porChave.has(k)) { porChave.set(k, []); grupos.push(porChave.get(k)) }
    porChave.get(k).push(o)
  }
  function marcarGrupo(itens, sim) {
    setMarcadas((m) => { const n = new Set(m); itens.forEach((o) => (sim ? n.add(o.id) : n.delete(o.id))); return n })
  }
  function trocar(novos) {
    setDados((d) => {
      const por = new Map(novos.map((x) => [x.id, x]))
      return { ...d, pendencias: d.pendencias.map((x) => por.get(x.id) || x).filter((x) => x.situacao === 'pendente') }
    })
  }
  // O cartão some da lista na baixa, por isso a mensagem de sucesso fica na tela e não dentro dele (27/12/2026).
  function pixBaixado(r) {
    const { pessoa_nome: nome } = r.pendencias[0]
    setBaixa(`Baixa do Pix feita com sucesso: ${nome || 'Pessoa não identificada'} · ${real(r.valor)}${r.baixados > 1 ? ` (${r.baixados} cobranças)` : ''}.`)
    trocar(r.pendencias)
    setMarcadas((m) => { const n = new Set(m); r.pendencias.forEach((x) => n.delete(x.id)); return n })
    carregarIndicadores()
  }
  async function contatarLote(o) {
    try { trocar(await registrarContato(o.pix?.orcamento_ids || [o.id], 'whatsapp')) } catch (e) { setErro(`O contato não foi marcado: ${e.message}`) }
  }
  async function baixarPdf(r) {
    try { await baixarRelatorioCobranca(r) } catch { setErro('Não deu para montar o relatório em PDF. Tente o botão Baixar relatório.') }
  }
  async function gerarLote() {
    setErro(''); setLote(null); setGerando(true)
    try {
      const r = await api('/cobranca/pix-lote', { metodo: 'POST', corpo: { orcamento_ids: selecionadas.map((o) => o.id), agrupar } })
      trocar([...r.pendencias, ...(r.afetadas || [])])
      setLote(r)
      if (r.pendencias.length) baixarPdf(r)
      const comErro = new Set(r.erros.map((e) => e.orcamento_id))
      setMarcadas((m) => new Set([...m].filter((id) => comErro.has(id))))
    } catch (e) { setErro(e.message) } finally { setGerando(false) }
  }
  return (
    <section>
      <div className="cabecalho"><h2>Cobrança e pagamentos pendentes</h2></div>
      <div className="aviso-flutuante" role="status">{baixa && <p className="aviso ok">{baixa}</p>}</div>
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
      <h3 className="secao">Pendências {dados ? `(${dados.pendencias.length} · ${real(dados.pendencias.reduce((t, o) => t + o.saldo, 0))})` : ''}</h3>
      {dados && dados.pendencias.length > 0 && (
        <div className="cartao barra-lote" data-testid="barra-lote">
          <div><label htmlFor="cb-busca">Buscar pessoa</label>
            <input id="cb-busca" type="search" placeholder="Nome, apto ou telefone" value={busca} onChange={(e) => setBusca(e.target.value)} /></div>
          <label className="linha"><input type="checkbox" checked={soBaixa} onChange={(e) => setSoBaixa(e.target.checked)} /> Só as que aguardam baixa manual</label>
          <div><label htmlFor="cb-agrupar">Pessoa com várias cobranças marcadas</label>
            <select id="cb-agrupar" value={agrupar ? 'sim' : 'nao'} onChange={(e) => setAgrupar(e.target.value === 'sim')}>
              <option value="sim">Um Pix só com o total</option>
              <option value="nao">Um Pix para cada cobrança</option>
            </select></div>
          <div className="acoes">
            <button type="button" className="secundario" onClick={marcarVisiveis} disabled={lista.length === 0}>
              {todasVisiveis ? 'Desmarcar todas' : `Marcar todas${termo ? ' da busca' : ''} (${lista.length})`}
            </button>
            {marcadas.size > 0 && <button type="button" className="secundario" onClick={() => setMarcadas(new Set())}>Limpar marcação</button>}
            <button type="button" onClick={gerarLote} disabled={selecionadas.length === 0 || gerando}>
              {gerando ? 'Gerando...' : `Gerar cobrança das marcadas (${selecionadas.length} · ${real(totalMarcado)})`}
            </button>
          </div>
          <span className="sutil">Cada cobrança marcada recebe um Pix copia e cola do saldo em aberto e fica como cobrada, aguardando a baixa manual (o Pix não avisa quando foi pago).</span>
        </div>
      )}
      {lote && <ResultadoLote lote={lote} aoContatar={contatarLote} aoBaixar={() => baixarPdf(lote)} aoFechar={() => setLote(null)} />}
      {dados && dados.pendencias.length === 0 && <p className="cartao">Nenhuma pendência.</p>}
      {dados && dados.pendencias.length > 0 && lista.length === 0 && <p className="cartao">Nenhuma pessoa encontrada na busca.</p>}
      <ul className="lista">
        {grupos.map((itens) => {
          const cartao = (o, noGrupo) => (
            <Pendencia key={o.id} o={o} noGrupo={noGrupo} destaque={o.id === destaque} marcada={marcadas.has(o.id)} aoMarcar={() => marcar(o.id)}
              aoMudar={(novo) => trocar(Array.isArray(novo) ? novo : [novo])} aoGerarPix={baixarPdf} aoBaixar={pixBaixado} />
          )
          if (itens.length === 1) return cartao(itens[0], false)
          return (
            <GrupoPessoa key={`g-${itens[0].pessoa_id || itens[0].id}`} itens={itens} marcadas={marcadas}
              aoMarcarGrupo={(sim) => marcarGrupo(itens, sim)} aoMudar={(novos) => trocar(novos)} aoGerarPix={baixarPdf} aoBaixar={pixBaixado}>
              {itens.map((o) => cartao(o, true))}
            </GrupoPessoa>
          )
        })}
      </ul>
    </section>
  )
}
