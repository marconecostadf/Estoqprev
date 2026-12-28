import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import Aviso from '../componentes/Aviso'
import { MarcaContato, registrarContato, urlDoGrupo } from '../componentes/ContatoCobranca'
import EnviarConferencia from '../componentes/EnviarConferencia'
import { Miniatura } from '../componentes/Midia'
import ObservacaoCobranca from '../componentes/ObservacaoCobranca'
import { dataHora, mascaraTelefone, numeroBR, real } from '../formatos'
import { baixarRelatorioCobranca } from '../relatorioCobranca'
import { FORMAS, PixBloco, SIT_LINK } from './Cobranca'

// Cobrança de uma pessoa, modelo novo (27/12/2026): um total só, um Pix só com todas as ocorrências, os pagamentos e um
// histórico único. Quem cobra também envia a conferência; só o administrador desiste da cobrança.
const HISTORICO = {
  whatsapp: 'Contato pelo WhatsApp', telefone: 'Ligação', conferencia: 'Conferência enviada', pagamento: 'Recebido',
  link: 'Link de pagamento', pix: 'Pix gerado', desistencia: 'Cobrança desistida', retomada: 'Desistência desfeita',
}

function detalheHistorico(h) {
  return [h.valor != null && real(h.valor), h.forma && (h.forma === 'asaas' ? 'Asaas' : FORMAS[h.forma] || h.forma), h.tipo === 'link' && SIT_LINK[h.situacao],
    h.ocorrencia_numero && `ocorrência #${h.ocorrencia_numero}`, h.observacao, h.por_nome].filter(Boolean).join(' · ')
}

function FormPagamento({ total, aoConfirmar, aoCancelar }) {
  const [f, setF] = useState({ valor: '', forma: 'pix', observacao: '' })
  const [enviando, setEnviando] = useState(false)
  async function enviar(e) {
    e.preventDefault(); setEnviando(true)
    await aoConfirmar({ valor: numeroBR(f.valor), forma: f.forma, observacao: f.observacao || null })
    setEnviando(false)
  }
  return (
    <form className="cartao formulario largo" onSubmit={enviar} aria-label="Registrar pagamento">
      <h3>Registrar pagamento</h3>
      <div className="linha-campos">
        <label>Valor recebido<input inputMode="decimal" value={f.valor} placeholder={`até ${real(total)}`} onChange={(e) => setF({ ...f, valor: e.target.value })} required /></label>
        <label>Forma
          <select value={f.forma} onChange={(e) => setF({ ...f, forma: e.target.value })}>
            {Object.entries(FORMAS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
          </select></label>
        <label>Observação (opcional)<input value={f.observacao} onChange={(e) => setF({ ...f, observacao: e.target.value })} /></label>
      </div>
      <p className="sutil">Pagou só uma parte? O valor abate primeiro da ocorrência mais antiga.</p>
      <div className="acoes">
        <button type="submit" disabled={enviando}>Confirmar pagamento</button>
        <button type="button" className="secundario" onClick={() => setF({ ...f, valor: total.toFixed(2).replace('.', ',') })}>Pagou tudo ({real(total)})</button>
        <button type="button" className="secundario" onClick={aoCancelar}>Cancelar</button>
      </div>
    </form>
  )
}

function FormDesistir({ nome, total, aoConfirmar, aoCancelar }) {
  const [motivo, setMotivo] = useState('')
  return (
    <form className="cartao formulario largo" onSubmit={(e) => { e.preventDefault(); aoConfirmar(motivo) }} aria-label="Desistir da cobrança">
      <h3>Desistir de cobrar {real(total)} de {nome}?</h3>
      <p>O valor vira perda definitiva e {nome} passa para Encerrados. O que já foi pago continua registrado. Você pode desfazer depois.</p>
      <label>Motivo (opcional)<input value={motivo} onChange={(e) => setMotivo(e.target.value)} placeholder="ex.: mudou do prédio" /></label>
      <div className="acoes">
        <button type="submit" className="perigo">Sim, desistir da cobrança</button>
        <button type="button" className="secundario" onClick={aoCancelar}>Não</button>
      </div>
    </form>
  )
}

function OcorrenciaCobrada({ o, pessoa, varias, carregar, setErro, setOk }) {
  const [conferir, setConferir] = useState(false)
  const [valorLink, setValorLink] = useState('')
  const oc = o.ocorrencia
  const enviada = oc?.conferencias?.[0]
  async function gerarLink() {
    setErro(''); setOk('')
    try { await api(`/cobranca/orcamentos/${o.id}/link`, { metodo: 'POST', corpo: valorLink ? { valor: numeroBR(valorLink) } : {} }); setValorLink(''); setOk('Link de pagamento gerado.'); carregar() } catch (e) { setErro(e.message) }
  }
  return (
    <li className="cartao pendencia" data-testid="ocorrencia-cobrada">
      <div className="item">
        <span><strong>{oc ? `Ocorrência #${oc.numero}` : 'Dívida antiga, sem ocorrência'}</strong> · {dataHora(o.evento_em || o.fechado_em)}<div className="sutil">{o.mercadinho_nome}</div></span>
        <span className="pendencia-valor"><strong>{real(o.saldo)}</strong>{o.pago > 0 && <span className="sutil">pago {real(o.pago)} de {real(o.total)}</span>}</span>
      </div>
      <ul className="mini">
        {o.itens.map((i, k) => <li key={k}>{i.quantidade}x {i.produto_nome}{i.tipo === 'pago' ? ' (pagou no caixa)' : ''}{i.quantidade_paga ? ` (${i.quantidade_paga} pago)` : ''}</li>)}
      </ul>
      {o.link_ativo && <div className="link-ativo">Link ativo: <a href={o.link_ativo.url} target="_blank" rel="noreferrer">{real(o.link_ativo.valor)}</a> · vence {dataHora(o.link_ativo.vence_em)}</div>}
      {oc && (
        <div className="acoes">
          <button type="button" className="secundario" aria-expanded={conferir} onClick={() => setConferir(!conferir)}>Enviar conferência</button>
          <Link to={`/ocorrencias?id=${oc.id}`} state={{ voltar: true, rotulo: 'Voltar para a cobrança' }}>Ver ou alterar a ocorrência</Link>
          {enviada && !conferir && <span className="etiqueta verde">✓ Conferência enviada em {dataHora(enviada.data)}</span>}
        </div>
      )}
      {conferir && <EnviarConferencia ocorrencia={oc} pessoa={pessoa} itens={o.itens} total={o.total} pago={o.pago} aoMudarConferencias={carregar} />}
      <details>
        <summary>Observação e link de pagamento{o.observacao_cobranca ? ' · tem observação' : ''}</summary>
        <ObservacaoCobranca o={o} aoMudar={carregar} />
        <div className="acoes">
          <input aria-label="Valor do link" className="valor-link" inputMode="decimal" placeholder={`valor (${real(o.saldo)})`} value={valorLink} onChange={(e) => setValorLink(e.target.value)} />
          <button type="button" className="secundario" onClick={gerarLink}>{o.link_ativo ? 'Gerar novo link' : 'Gerar link de pagamento'}</button>
          {varias && <span className="sutil">O link é só desta ocorrência.</span>}
        </div>
      </details>
    </li>
  )
}

export default function CobrancaPessoa({ id, voltar }) {
  const { usuario } = useAuth()
  const [d, setD] = useState(null)
  const [aberto, setAberto] = useState(null) // pagamento | desistir
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const admin = usuario.perfil_id === 'administrador'
  const url = `/cobranca/pessoas/${id}`
  const carregar = useCallback(() => api(`/cobranca/pessoas/${id}`).then(setD).catch((e) => setErro(e.message)), [id])
  useEffect(() => { carregar() }, [carregar])

  async function fazer(acao) {
    setErro(''); setOk(''); setOcupado(true)
    try { await acao() } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  const p = d?.pessoa
  const topo = <div className="cabecalho"><h2>Cobrança{p ? ` de ${p.rotulo}` : ''}</h2><button type="button" className="secundario" onClick={voltar}>← Voltar</button></div>
  if (!d) return <section>{topo}<Aviso erro={erro} /></section>

  const itens = d.pendencias
  const ids = itens.map((o) => o.id)
  const primeira = itens[0]
  const comPix = itens.find((o) => o.pix && !o.pix.desatualizado)
  const noPix = comPix?.pix.orcamento_ids || (comPix ? [comPix.id] : [])
  const vencido = !comPix && itens.some((o) => o.pix)
  const fone = p.responsavel_telefone || p.telefone
  // com o Pix de tudo, a mensagem do servidor leva o código; senão, a lista do que falta pagar
  const whatsapp = primeira && (itens.length === 1 ? primeira.whatsapp_url : urlDoGrupo(itens))
  const contatar = (canal) => registrarContato(ids, canal).then(carregar).catch((e) => setErro(`O contato não foi marcado: ${e.message}`))
  const gerarPix = () => fazer(async () => {
    const r = await api('/cobranca/pix-lote', { metodo: 'POST', corpo: { orcamento_ids: ids, agrupar: true } })
    if (r.erros.length) throw new Error(r.erros.map((e) => e.erro).join(' '))
    setOk('Pix gerado com o total. Toque em "Cobrar pelo WhatsApp" para enviar.')
    baixarRelatorioCobranca(r).catch(() => setErro('O Pix foi gerado, mas não deu para montar o relatório em PDF.'))
    await carregar()
  })
  const baixaPix = () => fazer(async () => {
    const r = await api('/cobranca/baixa-pix', { metodo: 'POST', corpo: { orcamento_ids: [comPix.id] } })
    if (r.erros.length) throw new Error(r.erros[0].erro)
    setOk(`Baixa do Pix feita: ${real(r.valor)} recebidos.`)
    await carregar()
  })
  const pagar = (corpo) => fazer(async () => {
    const r = await api(`${url}/pagamentos`, { metodo: 'POST', corpo })
    setD(r); setAberto(null)
    setOk(r.total > 0 ? `Pagamento registrado. Ainda falta ${real(r.total)}.` : 'Pagamento registrado. Dívida quitada.')
  })
  const desistir = (motivo) => fazer(async () => {
    setD(await api(`${url}/desistir`, { metodo: 'POST', corpo: { motivo } })); setAberto(null)
    setOk('Cobrança encerrada como perda definitiva.')
  })
  const retomar = () => fazer(async () => { setD(await api(`${url}/retomar`, { metodo: 'POST' })); setOk('A cobrança voltou a ficar em aberto.') })

  return (
    <section>
      {topo}
      <Aviso erro={erro} ok={ok} />
      <div className="cartao pendencia">
        <div className="pendencia-topo">
          {p.tem_foto ? <Miniatura caminho={`/pessoas/${id}/midia/foto`} v={p.foto_v} /> : <div className="midia-vazia mini-foto">Sem foto</div>}
          <div className="pendencia-info">
            <Link to={`/pessoas?id=${id}`} state={{ daLista: true }}><strong>{p.rotulo}</strong></Link>
            <span className="sutil">{p.mercadinho_nome}{p.apartamento ? ` · apto ${p.apartamento}` : ''}</span>
            {p.responsavel_nome && <span><span className="etiqueta amarelo">Responsável</span> {p.responsavel_nome}{p.responsavel_parentesco ? ` (${p.responsavel_parentesco})` : ''}</span>}
            <span className="sutil">{fone ? mascaraTelefone(fone) : 'Sem telefone. Toque no nome e em Editar para cadastrar.'}</span>
            {p.reincidente && <span><span className="etiqueta amarelo">Reincidente · {p.ocorrencias} ocorrências</span></span>}
          </div>
          <div className="pendencia-valor"><span className="sutil">{itens.length ? 'falta' : 'nada a cobrar'}</span><strong data-testid="total-pessoa">{real(d.total)}</strong></div>
        </div>
        {itens.length > 0 && (
          <>
            <MarcaContato contatos={d.contatos} aoMudar={carregar} aoErro={setErro} />
            {comPix && (
              <PixBloco px={comPix.pix} titulo={itens.length > 1 ? `Pix de ${noPix.length === 1 ? '1 ocorrência' : `${noPix.length} ocorrências`}` : 'Pix copia e cola'} aoDarBaixa={baixaPix} />
            )}
            {comPix && noPix.length < itens.length && <p className="sutil">Este Pix não tem todas as ocorrências. Gere outro para cobrar o total.</p>}
            {vencido && <p className="sutil">O valor mudou depois do último Pix: ele não vale mais. Gere um Pix novo.</p>}
            <div className="acoes">
              {fone && <a className="botao whatsapp" href={whatsapp} target="_blank" rel="noreferrer" onClick={() => contatar('whatsapp')}>Cobrar pelo WhatsApp</a>}
              {fone && <a className="botao secundario" href={`tel:+${fone}`} onClick={() => contatar('telefone')}>Ligar</a>}
              <button type="button" className={comPix ? 'secundario' : ''} disabled={ocupado} onClick={gerarPix}>{comPix ? 'Gerar Pix de novo' : `Gerar Pix (${real(d.total)})`}</button>
              <button type="button" className="secundario" onClick={() => setAberto(aberto === 'pagamento' ? null : 'pagamento')}>Registrar pagamento</button>
              {admin && <button type="button" className="link" onClick={() => setAberto(aberto === 'desistir' ? null : 'desistir')}>Desistir da cobrança</button>}
            </div>
          </>
        )}
      </div>
      {aberto === 'pagamento' && itens.length > 0 && <FormPagamento total={d.total} aoConfirmar={pagar} aoCancelar={() => setAberto(null)} />}
      {aberto === 'desistir' && itens.length > 0 && <FormDesistir nome={p.rotulo} total={d.total} aoConfirmar={desistir} aoCancelar={() => setAberto(null)} />}
      {itens.length > 0 && (
        <>
          <h3 className="secao">O que está sendo cobrado</h3>
          <ul className="lista">
            {itens.map((o) => <OcorrenciaCobrada key={o.id} o={o} pessoa={p} varias={itens.length > 1} carregar={carregar} setErro={setErro} setOk={setOk} />)}
          </ul>
        </>
      )}
      {d.encerradas.length > 0 && (
        <div className="cartao">
          <h3>Já encerradas</h3>
          <ul className="mini">
            {d.encerradas.map((o) => (
              <li key={o.id} data-testid="encerrada">
                {o.ocorrencia ? <Link to={`/ocorrencias?id=${o.ocorrencia.id}`} state={{ voltar: true, rotulo: 'Voltar para a cobrança' }}>Ocorrência #{o.ocorrencia.numero}</Link> : 'Dívida sem ocorrência'}{' '}
                <span className={`etiqueta ${o.situacao === 'pago' ? 'verde' : 'cinza'}`}>{o.situacao === 'pago' ? `Pago ${real(o.pago)}` : `Desistida ${real(o.saldo)}`}</span>
                <span className="sutil"> {dataHora(o.em)}{o.motivo && o.situacao === 'cancelado' ? ` · ${o.motivo}` : ''}</span>
              </li>
            ))}
          </ul>
          {admin && d.encerradas.some((o) => o.desistida) && <button type="button" className="secundario" disabled={ocupado} onClick={retomar}>Desfazer a desistência</button>}
        </div>
      )}
      {d.historico.length > 0 && (
        <div className="cartao">
          <h3>Histórico</h3>
          <ul className="mini">
            {d.historico.map((h, k) => <li key={k} data-testid="historico"><span className="sutil">{dataHora(h.data)}</span> · <strong>{HISTORICO[h.tipo] || h.tipo}</strong>{detalheHistorico(h) ? ` · ${detalheHistorico(h)}` : ''}</li>)}
          </ul>
        </div>
      )}
    </section>
  )
}
