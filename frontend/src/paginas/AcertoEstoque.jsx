import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { dataHora } from '../formatos'

const sinal = (n) => (n > 0 ? `+${n}` : String(n))

function Inicio({ abrir, setErro }) {
  const [dados, setDados] = useState(null)
  useEffect(() => { api('/acertos').then(setDados).catch((e) => setErro(e.message)) }, [setErro])

  async function novo() {
    setErro('')
    try { abrir((await api('/acertos', { metodo: 'POST' })).acerto.id) } catch (err) { setErro(err.message) }
  }

  if (!dados) return <p>Carregando…</p>
  return (
    <>
      <div className="cartao">
        <h3>Acerto do estoque central</h3>
        {dados.aberto ? (
          <div className="item" data-testid="acerto-aberto">
            <span><strong>Acerto nº {dados.aberto.numero}</strong> <span className="sutil">· aberto em {dataHora(dados.aberto.criado_em)} · {dados.aberto.criado_por_nome}</span></span>
            <button onClick={() => abrir(dados.aberto.id)}>Continuar</button>
          </div>
        ) : (
          <>
            <button onClick={novo}>Novo acerto</button>
            <p className="sutil">Abre a lista de produtos do estoque central. O saldo só muda quando você fechar o acerto.</p>
          </>
        )}
      </div>
      {dados.fechados.length > 0 && (
        <div className="cartao">
          <h3>Fechados</h3>
          <ul className="lista">
            {dados.fechados.map((a) => (
              <li key={a.id} className="item">
                <span>Acerto nº {a.numero} <span className="sutil">· {dataHora(a.fechado_em)} · {a.fechado_por_nome} · +{a.unidades_para_mais || 0} / −{a.unidades_para_menos || 0} un</span></span>
                <button className="secundario" onClick={() => abrir(a.id)}>Ver</button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  )
}

function Linha({ p, inicial, salvar, voltar, conferido }) {
  const [qtd, setQtd] = useState(String(inicial))
  const n = qtd === '' ? null : parseInt(qtd, 10)
  const base = conferido ? conferido.saldo_ao_salvar : p.saldo
  const mudar = (d) => setQtd(String(Math.max(0, (n ?? 0) + d)))
  const nome = p.produto_nome || p.produto_codigo
  return (
    <li className="cartao" data-testid={conferido ? 'item-conferido' : 'item-a-conferir'}>
      <div className="item">
        <span><strong>{nome}</strong> <span className="sutil">· {p.produto_codigo}{p.codigo_barras && p.codigo_barras !== p.produto_codigo ? ` · ${p.codigo_barras}` : ''}</span></span>
        <span className="sutil" style={{ whiteSpace: 'nowrap' }}>Saldo: {base} un</span>
      </div>
      {conferido && (
        <p className="sutil">Salvo: {conferido.quantidade} un ({sinal(conferido.diferenca)}) por {conferido.conferido_por_nome}</p>
      )}
      <div className="acoes">
        <button type="button" className="secundario" aria-label={`Diminuir ${nome}`} onClick={() => mudar(-1)} disabled={n === 0}>−</button>
        <label className="sr" htmlFor={`q-${p.produto_codigo}`}>Quantidade de {nome}</label>
        <input id={`q-${p.produto_codigo}`} type="number" min="0" inputMode="numeric" style={{ maxWidth: '6rem', textAlign: 'center' }}
          value={qtd} onChange={(e) => setQtd(e.target.value.replace(/\D/g, ''))} />
        <button type="button" className="secundario" aria-label={`Aumentar ${nome}`} onClick={() => mudar(1)}>+</button>
        {n !== null && n !== base && <span className={n > base ? 'etiqueta verde' : 'etiqueta vermelho'}>{sinal(n - base)}</span>}
        <button type="button" onClick={() => salvar(p, n)} disabled={n === null}>Salvar</button>
        {conferido && <button type="button" className="secundario" onClick={() => voltar(p)}>Voltar para A conferir</button>}
      </div>
    </li>
  )
}

function Acerto({ id, sair, setErro, setOk }) {
  const [dados, setDados] = useState(null)
  const [aba, setAba] = useState('a_conferir')
  const [filtro, setFiltro] = useState('')
  const [cadastro, setCadastro] = useState(null)
  const [confirmar, setConfirmar] = useState(null)

  const carregar = useCallback(() => {
    api(`/acertos/${id}`).then(setDados).catch((e) => setErro(e.message))
  }, [id, setErro])
  useEffect(() => { carregar() }, [carregar])

  if (!dados) return <p>Carregando…</p>
  const a = dados.acerto
  const aberto = a.situacao === 'aberto'
  const termo = filtro.trim().toLowerCase()
  const bate = (p) => !termo || [p.produto_nome, p.produto_codigo, p.codigo_barras].some((v) => (v || '').toLowerCase().includes(termo))

  async function salvar(p, quantidade) {
    setErro(''); setOk('')
    try {
      setDados(await api(`/acertos/${id}/itens`, { metodo: 'PUT', corpo: { produto_codigo: p.produto_codigo, quantidade } }))
      setCadastro(null)
      setOk(`${p.produto_nome || p.produto_codigo}: ${quantidade} un. Foi para Conferido.`)
    } catch (err) { setErro(err.message) }
  }

  async function voltar(p) {
    setErro(''); setOk('')
    try {
      setDados(await api(`/acertos/${id}/itens/${encodeURIComponent(p.produto_codigo)}`, { metodo: 'DELETE' }))
      setOk(`${p.produto_nome || p.produto_codigo} voltou para A conferir.`)
    } catch (err) { setErro(err.message) }
  }

  async function buscarCadastro() {
    setErro('')
    try { setCadastro(await api(`/acertos/${id}/buscar?busca=${encodeURIComponent(filtro.trim())}`)) } catch (err) { setErro(err.message) }
  }

  async function concluir(acao) {
    setErro(''); setOk('')
    try {
      if (acao === 'fechar') {
        const r = await api(`/acertos/${id}/fechar`, { metodo: 'POST' })
        setDados(r); setConfirmar(null)
        setOk(`Acerto fechado. Saldo do central ajustado em ${r.acerto.ajustes} produto(s).`)
      } else {
        await api(`/acertos/${id}/cancelar`, { metodo: 'POST' })
        setOk('Acerto cancelado. O saldo não foi alterado.')
        sair()
      }
    } catch (err) { setErro(err.message); setConfirmar(null) }
  }

  const listaAConferir = dados.a_conferir.filter(bate)
  const listaConferidos = dados.conferidos.filter(bate)
  const naLista = new Set([...dados.a_conferir, ...dados.conferidos].map((p) => p.produto_codigo))
  const r = dados.resumo

  return (
    <>
      <div className="cartao">
        <div className="item">
          <h3>Acerto nº {a.numero}</h3>
          <button className="secundario" onClick={sair}>Voltar</button>
        </div>
        <p className="sutil">
          {aberto ? `Aberto em ${dataHora(a.criado_em)} por ${a.criado_por_nome}. O saldo só muda quando você fechar o acerto.`
            : a.situacao === 'fechado' ? `Fechado em ${dataHora(a.fechado_em)} por ${a.fechado_por_nome}.` : 'Cancelado.'}
        </p>
        <p>Conferidos: <strong>{r.conferidos}</strong> · Para mais: <strong>+{r.para_mais}</strong> · Para menos: <strong>−{r.para_menos}</strong></p>
      </div>

      {aberto && (
        <div className="abas" role="tablist">
          <button role="tab" aria-selected={aba === 'a_conferir'} className={aba === 'a_conferir' ? 'aba ativa' : 'aba'} onClick={() => setAba('a_conferir')}>A conferir ({dados.a_conferir.length})</button>
          <button role="tab" aria-selected={aba === 'conferido'} className={aba === 'conferido' ? 'aba ativa' : 'aba'} onClick={() => setAba('conferido')}>Conferido ({dados.conferidos.length})</button>
        </div>
      )}

      <div className="filtros">
        <div>
          <label htmlFor="filtro">Procurar na lista (nome, código ou código de barras)</label>
          <input id="filtro" value={filtro} onChange={(e) => { setFiltro(e.target.value); setCadastro(null) }} />
        </div>
        {aberto && aba === 'a_conferir' && filtro.trim().length >= 2 && (
          <div><button type="button" className="secundario" onClick={buscarCadastro}>Buscar no cadastro</button></div>
        )}
      </div>

      {aberto && aba === 'a_conferir' && (
        <>
          <ul className="lista">
            {listaAConferir.map((p) => <Linha key={p.produto_codigo} p={p} inicial={p.saldo} salvar={salvar} />)}
            {(cadastro || []).filter((p) => !naLista.has(p.produto_codigo)).map((p) => (
              <Linha key={`cad-${p.produto_codigo}`} p={p} inicial={p.saldo} salvar={salvar} />
            ))}
          </ul>
          {listaAConferir.length === 0 && !cadastro && (
            <p className="cartao">{termo ? 'Nenhum produto da lista bate com a busca. Toque "Buscar no cadastro" para incluir outro produto.' : 'Todos os produtos foram conferidos.'}</p>
          )}
          {cadastro && cadastro.length === 0 && <p className="cartao">Nenhum produto do cadastro encontrado.</p>}
        </>
      )}

      {(!aberto || aba === 'conferido') && (
        <ul className="lista">
          {listaConferidos.map((i) => aberto ? (
            <Linha key={`${i.produto_codigo}-${i.conferido_em}`} p={i} inicial={i.quantidade} conferido={i} salvar={salvar} voltar={voltar} />
          ) : (
            <li key={i.id} className="cartao item" data-testid="item-fechado">
              <span><strong>{i.produto_nome}</strong> <span className="sutil">· {i.produto_codigo}</span></span>
              <span>{i.saldo_ao_salvar} → {i.quantidade} un ({sinal(i.diferenca)}){i.aplicado !== undefined && i.aplicado !== i.diferenca ? ` · aplicado ${sinal(i.aplicado)}` : ''}</span>
            </li>
          ))}
          {listaConferidos.length === 0 && <p className="cartao">Nenhum produto conferido{termo ? ' com essa busca' : ' ainda'}.</p>}
        </ul>
      )}

      {aberto && (
        <div className="cartao">
          {confirmar === 'fechar' ? (
            <>
              <p>Fechar o acerto ajusta o saldo do central nos {r.conferidos} produto(s) conferido(s) (+{r.para_mais} / −{r.para_menos} un). O que ficou em A conferir não muda.</p>
              <div className="acoes">
                <button onClick={() => concluir('fechar')}>Sim, fechar e ajustar o saldo</button>
                <button className="secundario" onClick={() => setConfirmar(null)}>Voltar</button>
              </div>
            </>
          ) : confirmar === 'cancelar' ? (
            <>
              <p>Cancelar descarta o que foi salvo neste acerto. O saldo não muda.</p>
              <div className="acoes">
                <button onClick={() => concluir('cancelar')}>Sim, cancelar o acerto</button>
                <button className="secundario" onClick={() => setConfirmar(null)}>Voltar</button>
              </div>
            </>
          ) : (
            <div className="acoes">
              <button onClick={() => setConfirmar('fechar')} disabled={!r.conferidos}>Fechar acerto</button>
              <button className="secundario" onClick={() => setConfirmar('cancelar')}>Cancelar acerto</button>
            </div>
          )}
        </div>
      )}
    </>
  )
}

export default function AcertoEstoque() {
  const [aberto, setAberto] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  return (
    <section>
      <h2>Acerto de estoque</h2>
      <Aviso erro={erro} ok={ok} />
      {aberto
        ? <Acerto id={aberto} sair={() => setAberto(null)} setErro={setErro} setOk={setOk} />
        : <Inicio abrir={(id) => { setOk(''); setAberto(id) }} setErro={setErro} />}
    </section>
  )
}
