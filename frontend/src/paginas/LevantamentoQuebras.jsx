import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { dataHora } from '../formatos'
import CampoBusca from '../componentes/CampoBusca'
import { useAuth } from '../auth'

// Levantamento de quebras (antes "Acerto de estoque"): escolhe o local (um mercadinho ou o Estoque central).
// O campo vem vazio: digita-se a quantidade da quebra e toca − (falta, vai para Menor) ou + (sobra, vai para Maior).
// O que foi mexido é salvo ao sair da tela (botão Voltar, trocar de tela, fechar ou esconder o app).
// No mercadinho, a falta mostra o que já foi achado nas ocorrências do mesmo mercadinho.
// Desde 08/12/2026 cada operador abre o SEU levantamento; os abertos aparecem "Em andamento" para todos, com quem
// abriu. Só quem abriu lança, conclui ou cancela (o administrador também cancela o de outro); os outros só veem.

const sinal = (n) => (n > 0 ? `+${n}` : String(n))
const abaDe = (dif) => (!dif ? 'todos' : dif < 0 ? 'menor' : 'maior')
const ABAS = [['todos', 'Todos os produtos'], ['menor', 'Menor'], ['maior', 'Maior']]

function Agora() {
  const [agora, setAgora] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setAgora(new Date()), 30000)
    return () => clearInterval(t)
  }, [])
  return <>{dataHora(agora)}</>
}

function Cabecalho({ ultima }) {
  return (
    <p data-testid="cabecalho-datas">
      Última contagem: <strong>{ultima ? dataHora(ultima) : 'nenhuma ainda'}</strong> · Hoje: <strong><Agora /></strong>
    </p>
  )
}

function Inicio({ abrir, setErro }) {
  const [dados, setDados] = useState(null)
  const [escolha, setEscolha] = useState('')
  useEffect(() => { api('/acertos').then(setDados).catch((e) => setErro(e.message)) }, [setErro])

  if (!dados) return <p>Carregando…</p>
  const chave = (l) => l.mercadinho_id || 'central'
  const local = dados.locais.find((l) => chave(l) === escolha)
  const andamento = dados.em_andamento || []
  const outrosAqui = local ? (local.em_andamento || []).filter((a) => !a.meu) : []

  async function novo() {
    setErro('')
    const corpo = local.local === 'central' ? { local: 'central' } : { local: 'mercadinho', mercadinho_id: local.mercadinho_id }
    try { abrir((await api('/acertos', { metodo: 'POST', corpo })).acerto.id) } catch (err) { setErro(err.message) }
  }

  return (
    <>
      {andamento.length > 0 && (
        <div className="cartao" data-testid="em-andamento">
          <h3>Em andamento</h3>
          <ul className="lista">
            {andamento.map((a) => (
              <li key={a.id} className="item">
                <span><strong>Levantamento nº {a.numero} · {a.local_nome}</strong> <span className="etiqueta destaque">Em andamento</span>
                  <span className="sutil"> · {a.meu ? 'seu' : a.criado_por_nome} · aberto em {dataHora(a.criado_em)}</span></span>
                <button className={a.meu ? '' : 'secundario'} onClick={() => abrir(a.id)}>{a.meu ? 'Continuar' : 'Ver'}</button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <div className="cartao">
        <label htmlFor="local">Onde vai contar?</label>
        <select id="local" value={escolha} onChange={(e) => setEscolha(e.target.value)}>
          <option value="">Escolha o mercadinho ou o Estoque central</option>
          {dados.locais.map((l) => <option key={chave(l)} value={chave(l)}>{l.nome}{l.aberto ? ' (seu em andamento)' : (l.em_andamento || []).length ? ' (em andamento)' : ''}</option>)}
        </select>
        {local && (
          <>
            <Cabecalho ultima={local.ultima_contagem} />
            {local.aberto ? (
              <div className="item" data-testid="levantamento-aberto">
                <span><strong>Seu levantamento nº {local.aberto.numero}</strong> <span className="etiqueta destaque">Em andamento</span> <span className="sutil">· aberto em {dataHora(local.aberto.criado_em)}</span></span>
                <button onClick={() => abrir(local.aberto.id)}>Continuar</button>
              </div>
            ) : (
              <>
                <button onClick={novo}>Novo levantamento</button>
                <p className="sutil">{local.local === 'central'
                  ? 'Abre a lista de produtos do estoque central. O saldo só muda quando você concluir o levantamento.'
                  : 'Abre a lista de produtos do mercadinho, com a quantidade do último planograma. Aqui o levantamento só registra: o estoque do mercadinho é ajustado no TouchPay.'}</p>
              </>
            )}
            {outrosAqui.length > 0 && (
              <p className="sutil" data-testid="outros-aqui">Também em andamento aqui: {outrosAqui.map((a) => `nº ${a.numero} de ${a.criado_por_nome}`).join(', ')}. Cada um lança no seu; um produto lançado por um não pode ser lançado pelo outro.</p>
            )}
          </>
        )}
      </div>
      {dados.fechados.length > 0 && (
        <div className="cartao">
          <h3>Concluídos</h3>
          <ul className="lista">
            {dados.fechados.map((a) => (
              <li key={a.id} className="item">
                <span>Levantamento nº {a.numero} · {a.local_nome} <span className="sutil">· {dataHora(a.fechado_em)} · {a.fechado_por_nome} · Menor −{a.unidades_para_menos || 0} / Maior +{a.unidades_para_mais || 0} un</span></span>
                <button className="secundario" onClick={() => abrir(a.id)}>Ver</button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  )
}

function Linha({ p, dif, mudar, aberto, setErro }) {
  const [texto, setTexto] = useState(dif ? String(Math.abs(dif)) : '')
  useEffect(() => { setTexto(dif ? String(Math.abs(dif)) : '') }, [dif])
  const nome = p.produto_nome || p.produto_codigo
  const n = texto === '' ? 0 : parseInt(texto, 10)
  const marcar = (sentido) => {
    if (sentido < 0 && n > p.saldo) { setErro(`${nome}: a quebra (${n}) é maior que o estoque (${p.saldo}).`); return }
    setErro('')
    mudar(p, sentido * n)
  }
  // já marcado: trocar o número corrige a quebra na hora, mantendo o sinal (tocar no outro sinal inverte)
  const trocarNumero = (t) => {
    setTexto(t)
    const novo = t === '' ? 0 : parseInt(t, 10)
    if (!dif || !novo) return
    if (dif < 0 && novo > p.saldo) { setErro(`${nome}: a quebra (${novo}) é maior que o estoque (${p.saldo}).`); return }
    setErro('')
    mudar(p, Math.sign(dif) * novo)
  }
  const bloqueado = !!p.em_outro && !dif
  return (
    <li className="cartao" data-testid={`item-${abaDe(dif)}`}>
      <div className="item">
        <span><strong>{nome}</strong> <span className="sutil">· {p.produto_codigo}{p.codigo_barras && p.codigo_barras !== p.produto_codigo ? ` · ${p.codigo_barras}` : ''}</span></span>
        <span className="sutil" style={{ whiteSpace: 'nowrap' }}>Estoque: {p.saldo} un</span>
      </div>
      {aberto && bloqueado ? (
        <p className="sutil" data-testid="em-outro">Já lançado no levantamento nº {p.em_outro.numero} de {p.em_outro.criado_por_nome}.</p>
      ) : aberto ? (
        <div className="acoes">
          <label className="sr" htmlFor={`q-${p.produto_codigo}`}>Quantidade da quebra de {nome}</label>
          <input id={`q-${p.produto_codigo}`} type="number" min="0" inputMode="numeric" placeholder="Qtd." style={{ maxWidth: '6rem', textAlign: 'center' }}
            value={texto} onFocus={(e) => e.target.select()} onChange={(e) => trocarNumero(e.target.value.replace(/\D/g, ''))} />
          <button type="button" className={dif < 0 ? '' : 'secundario'} aria-pressed={dif < 0} aria-label={`Menos ${nome}`} onClick={() => marcar(-1)} disabled={!n}>−</button>
          <button type="button" className={dif > 0 ? '' : 'secundario'} aria-pressed={dif > 0} aria-label={`Mais ${nome}`} onClick={() => marcar(1)} disabled={!n}>+</button>
          {dif !== 0 && <span className={dif > 0 ? 'etiqueta verde' : 'etiqueta vermelho'}>{sinal(dif)} · contado {p.saldo + dif}</span>}
          {dif !== 0 && <button type="button" className="secundario" aria-label={`Desfazer ${nome}`} onClick={() => mudar(p, 0)}>Desfazer</button>}
        </div>
      ) : (
        <p>{dif !== 0 ? <>Quebra: <strong>{sinal(dif)} un</strong> (contado {p.saldo + dif})</> : 'Sem diferença'}{p.aplicado !== undefined && p.aplicado !== p.diferenca ? ` · aplicado ${sinal(p.aplicado)}` : ''}</p>
      )}
      {p.achado_ocorrencia > 0 && (
        <p className="sutil" data-testid="achado">Achado em ocorrência: {p.achado_ocorrencia} un · Quebra que falta achar: <strong>{p.quebra_restante} un</strong></p>
      )}
      {p.salvo && p.conferido_por_nome && <p className="sutil">Salvo por {p.conferido_por_nome} em {dataHora(p.conferido_em)}</p>}
    </li>
  )
}

function Levantamento({ id, sair, setErro, setOk }) {
  const [dados, setDados] = useState(null)
  const [aba, setAba] = useState('todos')
  const [filtro, setFiltro] = useState('')
  const [cadastro, setCadastro] = useState([])
  const [mudancas, setMudancas] = useState({})
  const [confirmar, setConfirmar] = useState(null)
  const pendentes = useRef({})
  const { usuario } = useAuth()
  const emAndamento = dados?.acerto.situacao === 'aberto'
  const aberto = emAndamento && !!dados?.acerto.meu  // só quem abriu lança
  const podeCancelar = emAndamento && (aberto || usuario?.perfil_id === 'administrador')

  useEffect(() => { api(`/acertos/${id}`).then(setDados).catch((e) => setErro(e.message)) }, [id, setErro])

  // Salva o que foi mexido (uma chamada só). Devolve os dados novos ou null se não havia nada.
  const salvar = useCallback(async ({ ao_sair = false } = {}) => {
    const lista = Object.entries(pendentes.current).map(([produto_codigo, diferenca]) => ({ produto_codigo, diferenca }))
    if (!lista.length) return null
    const enviados = { ...pendentes.current }
    const r = await api(`/acertos/${id}/itens`, { metodo: 'PUT', corpo: { itens: lista }, keepalive: ao_sair })
    for (const [c, q] of Object.entries(enviados)) if (pendentes.current[c] === q) delete pendentes.current[c]
    return r
  }, [id])

  // Salva ao sair: trocar de tela (desmontar), esconder ou fechar o app.
  useEffect(() => {
    const aoEsconder = () => { if (document.visibilityState === 'hidden') salvar({ ao_sair: true }).catch(() => {}) }
    const aoFechar = () => { salvar({ ao_sair: true }).catch(() => {}) }
    document.addEventListener('visibilitychange', aoEsconder)
    window.addEventListener('pagehide', aoFechar)
    return () => {
      document.removeEventListener('visibilitychange', aoEsconder)
      window.removeEventListener('pagehide', aoFechar)
      salvar({ ao_sair: true }).catch(() => {})
    }
  }, [salvar])

  if (!dados) return <p>Carregando…</p>
  const a = dados.acerto
  const termo = filtro.trim().toLowerCase()
  const bate = (p) => !termo || [p.produto_nome, p.produto_codigo, p.codigo_barras].some((v) => (v || '').toLowerCase().includes(termo))
  const naLista = new Set(dados.produtos.map((p) => p.produto_codigo))
  const todos = [...dados.produtos, ...cadastro.filter((p) => !naLista.has(p.produto_codigo))]
  const difDe = (p) => mudancas[p.produto_codigo] ?? (p.diferenca || 0)
  const comAba = todos.map((p) => ({ p, d: difDe(p), aba: abaDe(difDe(p)) }))
  const conta = (k) => comAba.filter((x) => x.aba === k).length
  const naAba = comAba.filter((x) => x.aba === aba && bate(x.p))
  const unidades = (k) => comAba.filter((x) => x.aba === k).reduce((s, x) => s + Math.abs(x.d), 0)
  const naoSalvos = Object.keys(mudancas).length

  function mudar(p, d) {
    pendentes.current[p.produto_codigo] = d
    setMudancas((m) => ({ ...m, [p.produto_codigo]: d }))
    const destino = abaDe(d)
    const nome = p.produto_nome || p.produto_codigo
    if (destino !== aba) setOk(d ? `${nome}: ${sinal(d)} un. Foi para ${ABAS.find(([k]) => k === destino)[1]}.` : `${nome} voltou para Todos os produtos.`)
  }

  async function voltar() {
    setErro('')
    try { await salvar(); sair() } catch (err) { setErro(`${err.message} As mudanças ainda não foram salvas.`) }
  }

  async function buscarCadastro() {
    setErro('')
    try { setCadastro(await api(`/acertos/${id}/buscar?busca=${encodeURIComponent(filtro.trim())}`)) } catch (err) { setErro(err.message) }
  }

  async function concluir(acao) {
    setErro(''); setOk('')
    try {
      if (acao === 'fechar') {
        await salvar()
        const r = await api(`/acertos/${id}/fechar`, { metodo: 'POST' })
        setMudancas({}); setDados(r); setConfirmar(null)
        setOk(r.acerto.local === 'central' ? `Levantamento concluído. Saldo do central ajustado em ${r.acerto.ajustes} produto(s).` : 'Levantamento concluído.')
      } else {
        pendentes.current = {}
        await api(`/acertos/${id}/cancelar`, { metodo: 'POST' })
        setOk('Levantamento cancelado. O saldo não foi alterado.')
        sair()
      }
    } catch (err) { setErro(err.message); setConfirmar(null) }
  }

  const temAlgo = dados.resumo.salvos > 0 || naoSalvos > 0

  return (
    <>
      <div className="cartao">
        <div className="item">
          <h3>Levantamento nº {a.numero} · {a.local_nome}</h3>
          <button className="secundario" onClick={voltar}>Voltar</button>
        </div>
        <p>{emAndamento
          ? <span className="etiqueta destaque" data-testid="situacao">Em andamento</span>
          : <span className="etiqueta cinza" data-testid="situacao">{a.situacao === 'fechado' ? 'Concluído' : 'Cancelado'}</span>}</p>
        <Cabecalho ultima={dados.ultima_contagem} />
        <p className="sutil">
          {aberto ? `Aberto em ${dataHora(a.criado_em)} por você. O que você mexer é salvo ao sair da tela.${a.local === 'central' ? ' O saldo só muda ao concluir.' : ''}`
            : emAndamento ? `Aberto em ${dataHora(a.criado_em)} por ${a.criado_por_nome}. Só ${a.criado_por_nome} lança e conclui este levantamento; você só vê.`
            : a.situacao === 'fechado' ? `Concluído em ${dataHora(a.fechado_em)} por ${a.fechado_por_nome}.` : 'Cancelado.'}
        </p>
        <p>Menor: <strong>−{unidades('menor')} un</strong> · Maior: <strong>+{unidades('maior')} un</strong>
          {dados.resumo.achado_ocorrencia > 0 && <> · Achado em ocorrências: <strong>{dados.resumo.achado_ocorrencia} un</strong></>}
          {aberto && naoSalvos > 0 && <span className="sutil"> · {naoSalvos} produto(s) a salvar ao sair</span>}</p>
      </div>

      <div className="abas" role="tablist">
        {ABAS.map(([k, t]) => (
          <button key={k} role="tab" aria-selected={aba === k} className={aba === k ? 'aba ativa' : 'aba'} onClick={() => setAba(k)}>{t} ({conta(k)})</button>
        ))}
      </div>

      <div className="filtros">
        <div>
          <label htmlFor="filtro">Procurar na lista (nome, código ou código de barras)</label>
          <CampoBusca id="filtro" value={filtro} onChange={(e) => setFiltro(e.target.value)} />
        </div>
        {aberto && aba === 'todos' && filtro.trim().length >= 2 && (
          <div><button type="button" className="secundario" onClick={buscarCadastro}>Buscar no cadastro</button></div>
        )}
      </div>

      <ul className="lista">
        {naAba.map(({ p, d }) => <Linha key={p.produto_codigo} p={p} dif={d} mudar={mudar} aberto={aberto} setErro={setErro} />)}
      </ul>
      {naAba.length === 0 && (
        <p className="cartao">
          {termo ? `Nenhum produto desta aba bate com a busca.${aberto && aba === 'todos' ? ' Toque "Buscar no cadastro" para incluir outro produto.' : ''}`
            : aba === 'todos' ? 'Nenhum produto sem diferença.' : aba === 'menor' ? 'Nenhum produto com quantidade menor que o saldo.' : 'Nenhum produto com quantidade maior que o saldo.'}
        </p>
      )}

      {podeCancelar && !aberto && (
        <div className="cartao">
          {confirmar === 'cancelar' ? (
            <>
              <p>Cancelar descarta tudo o que {a.criado_por_nome} contou neste levantamento. O saldo não muda.</p>
              <div className="acoes">
                <button onClick={() => concluir('cancelar')}>Sim, cancelar o levantamento</button>
                <button className="secundario" onClick={() => setConfirmar(null)}>Voltar</button>
              </div>
            </>
          ) : <button className="secundario" onClick={() => setConfirmar('cancelar')}>Cancelar levantamento de {a.criado_por_nome}</button>}
        </div>
      )}

      {aberto && (
        <div className="cartao">
          {confirmar === 'fechar' ? (
            <>
              {a.local === 'central'
                ? <p>Concluir ajusta o saldo do central: Menor −{unidades('menor')} un e Maior +{unidades('maior')} un. Os produtos sem diferença não mudam.</p>
                : <p>Concluir fecha a contagem de {a.local_nome}: Menor −{unidades('menor')} un e Maior +{unidades('maior')} un. As faltas continuam sendo abatidas pelas ocorrências.</p>}
              <div className="acoes">
                <button onClick={() => concluir('fechar')}>{a.local === 'central' ? 'Sim, concluir e ajustar o saldo' : 'Sim, concluir'}</button>
                <button className="secundario" onClick={() => setConfirmar(null)}>Voltar</button>
              </div>
            </>
          ) : confirmar === 'cancelar' ? (
            <>
              <p>Cancelar descarta tudo o que foi contado neste levantamento. O saldo não muda.</p>
              <div className="acoes">
                <button onClick={() => concluir('cancelar')}>Sim, cancelar o levantamento</button>
                <button className="secundario" onClick={() => setConfirmar(null)}>Voltar</button>
              </div>
            </>
          ) : (
            <div className="acoes">
              <button onClick={() => setConfirmar('fechar')} disabled={!temAlgo}>Concluir levantamento</button>
              <button className="secundario" onClick={() => setConfirmar('cancelar')}>Cancelar levantamento</button>
            </div>
          )}
        </div>
      )}
    </>
  )
}

export default function LevantamentoQuebras() {
  const [aberto, setAberto] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  return (
    <section>
      <h2>Levantamento de quebras</h2>
      <Aviso erro={erro} ok={ok} />
      {aberto
        ? <Levantamento id={aberto} sair={() => { setOk(''); setAberto(null) }} setErro={setErro} setOk={setOk} />
        : <Inicio abrir={(id) => { setOk(''); setAberto(id) }} setErro={setErro} />}
    </section>
  )
}
