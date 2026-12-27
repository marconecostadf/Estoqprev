import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { MidiaProtegida } from '../componentes/Midia'
import { enviarAoSindico } from '../componentes/enviarSindico'
import ResultadoWhatsApp from '../componentes/ResultadoWhatsApp'
import Telefone, { IconesTelefone } from '../componentes/Telefone'
import { dataHora } from '../formatos'

const FILTROS = [['aguardando', 'Aguardando resposta'], ['respondido', 'Respondidos'], ['todos', 'Todos']]

const telefoneBR = (t) => {
  const d = (t || '').replace(/^55/, '')
  if (d.length < 10) return t || ''
  return `(${d.slice(0, 2)}) ${d.slice(2, -4)}-${d.slice(-4)}`
}

function esperando(dias) {
  if (dias === 0) return 'enviado hoje'
  return `esperando há ${dias} dia${dias === 1 ? '' : 's'}`
}

export function FormBaixa({ e, aoSalvar, aoCancelar, rotulo = 'Confirmar baixa' }) {
  const [resultado, setResultado] = useState('identificado')
  const [f, setF] = useState({ nome: e.pessoa_nome || '', apartamento: e.pessoa_apartamento || '', telefone: e.pessoa_telefone ? telefoneBR(e.pessoa_telefone) : '', observacao: '' })
  const [erro, setErro] = useState('')
  const campo = (k) => (ev) => setF({ ...f, [k]: ev.target.value })
  async function salvar(ev) {
    ev.preventDefault(); setErro('')
    if (resultado === 'identificado' && !f.nome.trim()) { setErro('Informe o nome que o síndico passou.'); return }
    try {
      const corpo = resultado === 'identificado' ? { resultado, ...f } : { resultado, observacao: f.observacao }
      aoSalvar(await api(`/sindicos/envios/${e.id}/baixa`, { metodo: 'POST', corpo }))
    } catch (err) { setErro(err.message) }
  }
  return (
    <form className="formulario baixa" onSubmit={salvar} aria-label="Dar baixa">
      <h4>O que o síndico respondeu?</h4>
      <label className="linha"><input type="radio" name={`res-${e.id}`} checked={resultado === 'identificado'} onChange={() => setResultado('identificado')} /> Identificou a pessoa</label>
      <label className="linha"><input type="radio" name={`res-${e.id}`} checked={resultado === 'nao_reconheceu'} onChange={() => setResultado('nao_reconheceu')} /> Não reconheceu</label>
      {resultado === 'identificado' && (
        <>
          <label>Nome<input value={f.nome} onChange={campo('nome')} autoFocus /></label>
          <div className="linha-campos">
            <label>Apartamento (opcional)<input value={f.apartamento} onChange={campo('apartamento')} placeholder="ex.: Bloco B 302" /></label>
            <label>Telefone (opcional)<input value={f.telefone} onChange={campo('telefone')} inputMode="tel" placeholder="(61) 99999-9999" /></label>
          </div>
          <p className="sutil">O nome vai para a pessoa, para as ocorrências e para a cobrança dela.</p>
        </>
      )}
      <label>Observação (opcional)<input value={f.observacao} onChange={campo('observacao')} /></label>
      <Aviso erro={erro} />
      <div className="acoes">
        <button type="submit">{rotulo}</button>
        <button type="button" className="secundario" onClick={aoCancelar}>Cancelar</button>
      </div>
    </form>
  )
}

function CartaoEnvio({ e, recarregar, setOk, setErro }) {
  const [baixa, setBaixa] = useState(false)
  const [res, setRes] = useState(null)
  const [historico, setHistorico] = useState(false)
  const [excluir, setExcluir] = useState(false)
  async function confirmarExclusao() {
    setErro(''); setOk('')
    try { await api(`/sindicos/envios/${e.id}`, { metodo: 'DELETE' }); setOk(`Registro de envio de ${e.pessoa_rotulo} excluído.`); recarregar() } catch (err) { setErro(err.message) }
  }
  async function reenviar() {
    setErro(''); setOk(''); setRes(null)
    try {
      setRes(await enviarAoSindico({
        caminhoFoto: `/sindicos/envios/${e.id}/foto`,
        nomeArquivo: `foto-${e.mercadinho_nome || 'pessoa'}.jpg`,
        registrar: (canal) => api(`/sindicos/envios/${e.id}/reenviar`, { metodo: 'POST', corpo: { canal } }),
      }))
      recarregar()
    } catch (err) { setErro(err.message) }
  }
  async function reabrir() {
    setErro(''); setOk('')
    try { await api(`/sindicos/envios/${e.id}/reabrir`, { metodo: 'POST' }); setOk('Baixa desfeita. O envio voltou para "Aguardando resposta".'); recarregar() } catch (err) { setErro(err.message) }
  }
  const aguardando = e.situacao === 'aguardando'
  return (
    <li className="cartao pendencia" data-testid="envio">
      <div className="pendencia-topo">
        {e.tem_foto ? <MidiaProtegida caminho={`/sindicos/envios/${e.id}/foto`} className="mini-foto" alt={`Foto de ${e.pessoa_rotulo}`} /> : <div className="midia-vazia mini-foto">Sem foto</div>}
        <div className="pendencia-info">
          <strong>{e.pessoa_existe ? <Link to={`/pessoas?id=${e.pessoa_id}`}>{e.pessoa_rotulo}</Link> : e.pessoa_rotulo}</strong>
          <span className="sutil">{e.mercadinho_nome}{e.ocorrencia_numero ? ` · Ocorrência #${e.ocorrencia_numero}` : ''}</span>
          <span>Enviado em <strong>{dataHora(e.data)}</strong> por {e.funcionario_nome}</span>
          <span className="sutil">Para {e.sindico_nome || 'o síndico'}{e.sindico_telefone && <> · <Telefone numero={e.sindico_telefone} de={e.sindico_nome || 'síndico'} /></>}</span>
          {e.reenvios?.length > 0 && (
            <button type="button" className="link" aria-expanded={historico} onClick={() => setHistorico(!historico)}>
              Enviado {e.reenvios.length + 1} vezes · último em {dataHora(e.reenvios[e.reenvios.length - 1].data)}
            </button>
          )}
          {historico && (
            <ol className="mini historico-envios" aria-label="Histórico de envios">
              <li>{dataHora(e.data)} · {e.funcionario_nome} · 1º envio{e.ocorrencia_numero ? ` (ocorrência #${e.ocorrencia_numero})` : ''}</li>
              {e.reenvios.map((x, i) => (
                <li key={i}>{dataHora(x.data)} · {x.funcionario_nome} · reenvio {i + 1}{x.ocorrencia_numero ? ` (ocorrência #${x.ocorrencia_numero})` : ''}</li>
              ))}
            </ol>
          )}
        </div>
        <div className="pendencia-valor">
          {aguardando
            ? <span className={`etiqueta ${e.dias_aguardando >= 3 ? 'vermelho' : 'amarelo'}`}>{esperando(e.dias_aguardando)}</span>
            : <span className={`etiqueta ${e.resultado === 'identificado' ? 'verde' : 'cinza'}`}>{e.resultado === 'identificado' ? 'Identificou' : 'Não reconheceu'}</span>}
        </div>
      </div>
      {!aguardando && (
        <p className="sutil resposta">
          Baixa em {dataHora(e.respondido_em)} por {e.baixa_por_nome}
          {e.identificado ? `: ${[e.identificado.nome, e.identificado.apartamento].filter(Boolean).join(' · ')}` : ''}
          {e.identificado?.telefone && <> · <Telefone numero={e.identificado.telefone} de={e.identificado.nome} /></>}
          {e.observacao_resposta ? ` · ${e.observacao_resposta}` : ''}
        </p>
      )}
      {aguardando && !baixa && (
        <div className="acoes">
          <button type="button" onClick={() => { setOk(''); setErro(''); setBaixa(true) }}>Dar baixa</button>
          <button type="button" className="secundario" onClick={reenviar} disabled={!e.tem_foto}>Reenviar pelo WhatsApp</button>
        </div>
      )}
      <ResultadoWhatsApp r={res} />
      {aguardando && baixa && (
        <FormBaixa e={e} aoCancelar={() => setBaixa(false)} aoSalvar={(r) => {
          setBaixa(false)
          setOk(r.envio.resultado === 'identificado'
            ? `Baixa registrada. ${r.envio.identificado.nome} já aparece na ocorrência e na cobrança.${r.outros_envios_baixados ? ` Outros ${r.outros_envios_baixados} envio(s) da mesma pessoa também receberam baixa.` : ''}`
            : 'Baixa registrada: o síndico não reconheceu.')
          recarregar()
        }} />
      )}
      {!baixa && (
        <div className="acoes">
          {!aguardando && <button type="button" className="link" onClick={reabrir}>Desfazer baixa</button>}
          {!excluir
            ? <button type="button" className="link" onClick={() => setExcluir(true)}>Excluir registro</button>
            : (
              <>
                <span>Excluir este registro de envio? A ocorrência e a pessoa continuam.</span>
                <button type="button" onClick={confirmarExclusao}>Sim, excluir</button>
                <button type="button" className="secundario" onClick={() => setExcluir(false)}>Não</button>
              </>
            )}
        </div>
      )}
    </li>
  )
}

export function Acompanhamento({ mercadinhos, inicial = 'aguardando' }) {
  const [filtro, setFiltro] = useState(inicial)
  const [merc, setMerc] = useState('')
  const [d, setD] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const carregar = useCallback(() => {
    const q = new URLSearchParams({ situacao: filtro, ...(merc ? { mercadinho_id: merc } : {}) })
    api(`/sindicos/envios?${q}`).then(setD).catch((e) => setErro(e.message))
  }, [filtro, merc])
  useEffect(() => { carregar() }, [carregar])
  return (
    <>
      <div className="abas" role="tablist">
        {FILTROS.map(([k, t]) => (
          <button key={k} role="tab" aria-selected={filtro === k} className={filtro === k ? 'aba ativa' : 'aba'} onClick={() => setFiltro(k)}>
            {t}{k !== 'todos' && d ? ` (${d.contagem[k]})` : ''}
          </button>
        ))}
      </div>
      {mercadinhos.length > 1 && (
        <label className="filtro">Mercadinho
          <select value={merc} onChange={(e) => setMerc(e.target.value)}>
            <option value="">Todos</option>
            {mercadinhos.map((m) => <option key={m.mercadinho_id} value={m.mercadinho_id}>{m.mercadinho_nome}</option>)}
          </select>
        </label>
      )}
      <Aviso erro={erro} ok={ok} />
      {d && d.envios.length === 0 && (
        <p className="sutil">{filtro === 'aguardando' ? 'Nenhum envio esperando resposta.' : 'Nenhum envio aqui.'} Para enviar, abra a pessoa ou a ocorrência e toque em "Enviar foto ao síndico".</p>
      )}
      <ul className="lista">
        {d?.envios.map((e) => <CartaoEnvio key={e.id} e={e} recarregar={carregar} setOk={setOk} setErro={setErro} />)}
      </ul>
    </>
  )
}

function LinhaSindico({ s, aoSalvar }) {
  const [f, setF] = useState({ nome: s.nome, telefone: telefoneBR(s.telefone) })
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const mudou = f.nome !== s.nome || f.telefone !== telefoneBR(s.telefone)
  async function salvar(ev) {
    ev.preventDefault(); setErro(''); setOk('')
    try {
      const r = await api(`/sindicos/${s.mercadinho_id}`, { metodo: 'PUT', corpo: f })
      setF({ nome: r.nome, telefone: telefoneBR(r.telefone) }); setOk('Salvo.'); aoSalvar(r)
    } catch (err) { setErro(err.message) }
  }
  return (
    <li className="cartao">
      <form className="formulario" onSubmit={salvar} aria-label={`Síndico de ${s.mercadinho_nome}`}>
        <h3>{s.mercadinho_nome}{s.aguardando ? <span className="etiqueta amarelo"> {s.aguardando} aguardando</span> : null}</h3>
        <div className="linha-campos">
          <label>Nome do síndico<input value={f.nome} onChange={(e) => setF({ ...f, nome: e.target.value })} /></label>
          <label>Telefone (WhatsApp)<input value={f.telefone} onChange={(e) => setF({ ...f, telefone: e.target.value })} inputMode="tel" placeholder="(61) 99999-9999" /></label>
        </div>
        <Aviso erro={erro} ok={ok} />
        <div className="acoes">
          <button type="submit" disabled={!mudou}>Salvar</button>
          {/* o telefone salvo; com o campo alterado, só depois de Salvar */}
          {!mudou && <IconesTelefone numero={s.telefone} de={s.nome || 'síndico'} />}
        </div>
      </form>
    </li>
  )
}

export default function Sindicos() {
  const [aba, setAba] = useState('acompanhamento')
  const [sindicos, setSindicos] = useState([])
  const [erro, setErro] = useState('')
  const carregar = useCallback(() => { api('/sindicos').then(setSindicos).catch((e) => setErro(e.message)) }, [])
  useEffect(() => { carregar() }, [carregar])
  const semTelefone = sindicos.filter((s) => !s.telefone).length
  return (
    <section>
      <div className="cabecalho"><h2>Síndicos</h2></div>
      <div className="abas" role="tablist">
        <button role="tab" aria-selected={aba === 'acompanhamento'} className={aba === 'acompanhamento' ? 'aba ativa' : 'aba'} onClick={() => setAba('acompanhamento')}>Acompanhamento</button>
        <button role="tab" aria-selected={aba === 'cadastro'} className={aba === 'cadastro' ? 'aba ativa' : 'aba'} onClick={() => setAba('cadastro')}>Cadastro{semTelefone ? ` (${semTelefone} sem telefone)` : ''}</button>
      </div>
      <Aviso erro={erro} />
      {aba === 'acompanhamento' && <Acompanhamento mercadinhos={sindicos} />}
      {aba === 'cadastro' && (
        <>
          <p className="sutil">Um síndico por mercadinho, só nome e telefone. É para ele que vai a foto pelo WhatsApp, com o nome dele na mensagem.</p>
          <ul className="lista">
            {sindicos.map((s) => <LinhaSindico key={s.mercadinho_id} s={s} aoSalvar={carregar} />)}
          </ul>
        </>
      )}
    </section>
  )
}
