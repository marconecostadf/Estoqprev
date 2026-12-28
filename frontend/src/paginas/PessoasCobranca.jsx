import { useCallback, useEffect, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import Aviso from '../componentes/Aviso'
import Carregando from '../componentes/Carregando'
import CampoBusca from '../componentes/CampoBusca'
import { meioDoContato, registrarContato } from '../componentes/ContatoCobranca'
import { Miniatura } from '../componentes/Midia'
import { dataHora, real } from '../formatos'
import { baixarRelatorioCobranca } from '../relatorioCobranca'
import { ResultadoLote } from './Cobranca'
import CobrancaPessoa from './CobrancaPessoa'
import FichaPessoa from './FichaPessoa'

// Pessoas e cobrança, modelo novo (27/12/2026). Só pessoas já identificadas: quem falta pagar e quem já encerrou.
// O endereço guarda onde se está: ?id= abre a ficha, ?cobrar= abre a cobrança da pessoa.
function Linha({ p, cobrando, marcada, aoMarcar }) {
  const { pode } = useAuth()
  const lote = cobrando && pode('cobranca')
  return (
    <li className={`cartao linha-pessoa ${lote ? 'com-marca' : ''}`} data-testid="pessoa">
      {lote && <input type="checkbox" checked={marcada} onChange={aoMarcar} aria-label={`Marcar ${p.rotulo}`} />}
      {p.tem_foto ? <Miniatura caminho={`/pessoas/${p.id}/midia/foto`} v={p.foto_v} /> : <div className="midia-vazia mini-foto">Sem foto</div>}
      <div className="pendencia-info">
        <strong>{p.rotulo}</strong>
        <span className="sutil">{p.mercadinho_nome}{p.apartamento ? ` · apto ${p.apartamento}` : ''} · {p.ocorrencias} {p.ocorrencias === 1 ? 'ocorrência' : 'ocorrências'}</span>
        <span className="linha-etiquetas">
          {p.reincidente && <span className="etiqueta amarelo">Reincidente</span>}
          {cobrando && p.aguarda_baixa && <span className="etiqueta amarelo">Pix enviado, aguardando baixa</span>}
          {cobrando && (p.contato
            ? <span className="etiqueta verde">Contato em {dataHora(p.contato.data)} · {meioDoContato(p.contato.canal, p.contato.origem)}</span>
            : <span className="etiqueta cinza">Ainda sem contato</span>)}
          {!cobrando && p.pago > 0 && <span className="etiqueta verde">Pagou {real(p.pago)}</span>}
          {!cobrando && p.desistido > 0 && <span className="etiqueta cinza">Cobrança desistida {real(p.desistido)}</span>}
          {!cobrando && !p.pago && !p.desistido && <span className="etiqueta cinza">Sem dívida</span>}
        </span>
      </div>
      <div className="linha-pessoa-fim">
        {cobrando && <strong className="vermelho-texto valor">{real(p.deve)}</strong>}
        <span className="acoes">
          <Link className="botao secundario" to={`/pessoas?id=${p.id}`} state={{ daLista: true }}>Ver ficha</Link>
          {pode('cobranca') && (cobrando || p.pago > 0 || p.desistido > 0) && <Link className={`botao ${cobrando ? '' : 'secundario'}`} to={`/pessoas?cobrar=${p.id}`} state={{ daLista: true }}>{cobrando ? 'Cobrar' : 'Ver cobrança'}</Link>}
        </span>
      </div>
    </li>
  )
}

function Lista() {
  const { pode } = useAuth()
  const [params, setParams] = useSearchParams()
  const aba = params.get('aba') === 'encerrados' ? 'encerrados' : 'cobrar'
  const [f, setF] = useState({ mercadinho_id: '', busca: '' })
  const [d, setD] = useState(null)
  const [marcadas, setMarcadas] = useState(() => new Set())
  const [lote, setLote] = useState(null)
  const [gerando, setGerando] = useState(false)
  const [erro, setErro] = useState('')

  const carregar = useCallback(() => {
    const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v.trim())).toString()
    api(`/prevencao/pessoas${q ? `?${q}` : ''}`).then(setD).catch((e) => setErro(e.message))
  }, [f])
  useEffect(() => { carregar() }, [carregar])

  const lista = d?.[aba] || []
  const escolhidas = (d?.cobrar || []).filter((p) => marcadas.has(p.id))
  const todas = lista.length > 0 && lista.every((p) => marcadas.has(p.id))
  const marcar = (id) => setMarcadas((m) => { const n = new Set(m); if (n.has(id)) n.delete(id); else n.add(id); return n })
  const baixarPdf = (r) => baixarRelatorioCobranca(r).catch(() => setErro('Não deu para montar o relatório em PDF. Tente o botão Baixar relatório.'))
  async function gerar() {
    setErro(''); setLote(null); setGerando(true)
    try {
      const r = await api('/cobranca/pix-lote', { metodo: 'POST', corpo: { orcamento_ids: escolhidas.flatMap((p) => p.orcamento_ids), agrupar: true } })
      setLote(r); setMarcadas(new Set())
      if (r.pendencias.length) baixarPdf(r)
      carregar()
    } catch (e) { setErro(e.message) } finally { setGerando(false) }
  }
  async function contatar(o) {
    try { await registrarContato(o.pix?.orcamento_ids || [o.id], 'whatsapp'); carregar() } catch (e) { setErro(`O contato não foi marcado: ${e.message}`) }
  }
  const abrirAba = (k) => setParams(k === 'encerrados' ? { aba: k } : {}, { replace: true })
  return (
    <section>
      <div className="cabecalho"><h2>Pessoas e cobrança</h2></div>
      <div className="abas" role="tablist">
        <button type="button" role="tab" aria-selected={aba === 'cobrar'} className={aba === 'cobrar' ? 'aba ativa' : 'aba'} onClick={() => abrirAba('cobrar')}>Cobrar{d ? ` (${d.cobrar.length}) · ${real(d.total)}` : ''}</button>
        <button type="button" role="tab" aria-selected={aba === 'encerrados'} className={aba === 'encerrados' ? 'aba ativa' : 'aba'} onClick={() => abrirAba('encerrados')}>Encerrados{d ? ` (${d.encerrados.length})` : ''}</button>
      </div>
      <div className="filtros">
        <div><label htmlFor="pc-busca">Buscar (nome, apartamento, telefone ou nº)</label><CampoBusca id="pc-busca" value={f.busca} onChange={(e) => setF({ ...f, busca: e.target.value })} /></div>
        <div><label htmlFor="pc-merc">Mercadinho</label>
          <select id="pc-merc" value={f.mercadinho_id} onChange={(e) => setF({ ...f, mercadinho_id: e.target.value })}>
            <option value="">Todos</option>
            {(d?.mercadinhos || []).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
          </select></div>
      </div>
      <Aviso erro={erro} />
      {!d && !erro && <Carregando />}
      {d?.sem_identificar > 0 && aba === 'cobrar' && (
        <p className="sutil">{d.sem_identificar === 1 ? '1 pessoa ainda sem nome só entra na cobrança depois de identificada' : `${d.sem_identificar} pessoas ainda sem nome só entram na cobrança depois de identificadas`}{pode(['ocorrencias', 'sindicos']) ? <> em <Link to="/ocorrencias?aba=identificar">Câmeras, Identificar</Link></> : ''}.</p>
      )}
      {aba === 'cobrar' && pode('cobranca') && lista.length > 0 && (
        <div className="acoes barra-marcadas">
          <button type="button" className="secundario" onClick={() => setMarcadas(todas ? new Set() : new Set(lista.map((p) => p.id)))}>{todas ? 'Desmarcar todas' : 'Marcar todas'}</button>
          {escolhidas.length > 0 && <button type="button" disabled={gerando} onClick={gerar}>{gerando ? 'Gerando…' : `Gerar Pix das marcadas (${escolhidas.length} · ${real(escolhidas.reduce((t, p) => t + p.deve, 0))})`}</button>}
        </div>
      )}
      {lote && <ResultadoLote lote={lote} aoContatar={contatar} aoBaixar={() => baixarPdf(lote)} aoFechar={() => setLote(null)} />}
      {d && lista.length === 0 && <p className="cartao">{f.busca || f.mercadinho_id ? 'Ninguém encontrado neste filtro.' : aba === 'cobrar' ? 'Ninguém para cobrar.' : 'Ninguém encerrado ainda.'}</p>}
      <ul className="lista">
        {lista.map((p) => <Linha key={p.id} p={p} cobrando={aba === 'cobrar'} marcada={marcadas.has(p.id)} aoMarcar={() => marcar(p.id)} />)}
      </ul>
    </section>
  )
}

export default function PessoasCobranca() {
  const { pode } = useAuth()
  const [params, setParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  const daCobranca = pode(['pessoas', 'cobranca'])
  const id = params.get('id')
  const cobrar = params.get('cobrar')
  // quem vê as câmeras abre a ficha pela aba Identificar e volta para lá
  const voltar = () => (location.state?.daLista ? navigate(-1) : navigate(daCobranca ? '/pessoas' : '/ocorrencias?aba=identificar', { replace: true }))
  if (cobrar && pode('cobranca')) return <CobrancaPessoa key={cobrar} id={cobrar} voltar={voltar} />
  if (id) return <FichaPessoa key={id} id={id} voltar={voltar} abrirOutra={(pid, state) => setParams({ id: pid }, { replace: true, state })} />
  if (!daCobranca) return <Navigate to="/ocorrencias" replace />
  return <Lista />
}
