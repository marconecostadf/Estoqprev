import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api } from '../api'
import Aviso from './Aviso'
import Carregando from './Carregando'
import { dataBR, dataHora } from '../formatos'

// Pesquisa nas câmeras (03/12/2026): agenda do mês com os mercadinhos dentro de cada dia.
// Verde = livre, amarelo = um operador está pesquisando (inclui as pausas), vermelho = terminado,
// azul = não houve quebra (05/12/2026: botão na janela do dia verde e ao lado de "Terminei o dia").
// Só dias que já passaram podem ser pegos. Cada operador fica com um mercadinho num dia até terminar.

const SEMANA = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb']
const MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
export const SITUACAO_DIA = {
  livre: 'Livre', em_andamento: 'Pesquisando', almoco: 'No almoço', fora_expediente: 'Expediente encerrado', terminado: 'Terminado', sem_quebra: 'Não houve quebra',
}
const hora = (d) => (d ? new Date(d).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : '')

export function duracao(min) {
  const h = Math.floor((min || 0) / 60)
  const m = (min || 0) % 60
  return h ? `${h}h${String(m).padStart(2, '0')}` : `${m} min`
}

function mesSeguinte(mes, passo) {
  const [a, m] = mes.split('-').map(Number)
  const d = new Date(a, m - 1 + passo, 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

function diasDoMes(mes) {
  const [a, m] = mes.split('-').map(Number)
  const primeiro = new Date(a, m - 1, 1).getDay()
  const total = new Date(a, m, 0).getDate()
  const celulas = Array(primeiro).fill(null)
  for (let d = 1; d <= total; d++) celulas.push(`${mes}-${String(d).padStart(2, '0')}`)
  return celulas
}

/** Painel do dia que o operador está segurando: os botões mudam conforme a situação (um depende do outro). */
export function MeuDia({ dia, aoMudar, aoNovaOcorrencia, rotuloNova = 'Nova ocorrência' }) {
  const [erro, setErro] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [terminar, setTerminar] = useState(null) // 'terminar' ou 'sem-quebra' esperando confirmação
  // pausa (08/12/2026): antes de sair, informa o horário da GRAVAÇÃO em que parou, para continuar dali na volta
  const [pausa, setPausa] = useState(null) // 'almoco' ou 'fim-expediente' esperando o horário
  const [horario, setHorario] = useState('')
  async function fazer(acao, corpo) {
    setErro(''); setOcupado(true)
    try {
      await api(`/pesquisa/${dia.id}/${acao}`, { metodo: 'POST', ...(corpo ? { corpo } : {}) })
      setTerminar(null); setPausa(null); setHorario(''); aoMudar()
    } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  function pausar(e) {
    e.preventDefault()
    if (!horario) return setErro('Informe o horário da gravação em que você parou.')
    fazer(pausa, { horario_gravacao: horario })
  }
  const s = dia.situacao
  // logo depois de voltar da pausa (e até a próxima ação), mostra de onde continuar a gravação
  const ultimo = (dia.eventos || [])[(dia.eventos || []).length - 1]
  const voltouAgora = s === 'em_andamento' && ['voltou_almoco', 'inicio_expediente'].includes(ultimo?.tipo)
  return (
    <div className={`cartao meu-dia ${s}`} data-testid="meu-dia">
      <div>
        <span className="etiqueta amarelo">{SITUACAO_DIA[s]}</span>
        <h3>Você está com {dia.mercadinho_nome} · {dataBR(dia.dia)}</h3>
        <p className="sutil">Começou às {hora(dia.inicio)} · {duracao(dia.minutos_trabalhados)} trabalhados (sem contar as pausas)</p>
        {dia.horario_gravacao && s !== 'em_andamento' && (
          <p className="gravacao-parou" data-testid="gravacao-parou">
            Você parou a gravação às <strong>{dia.horario_gravacao}</strong>. Ao voltar, continue a partir desse horário.
          </p>
        )}
        {dia.horario_gravacao && voltouAgora && (
          <p className="gravacao-parou destaque" role="status" data-testid="continuar-gravacao">
            Continue a gravação a partir das <strong>{dia.horario_gravacao}</strong>
          </p>
        )}
      </div>
      {pausa && (
        <form className="formulario pausa-gravacao" onSubmit={pausar}>
          <label htmlFor="horario-gravacao">
            {pausa === 'almoco' ? 'Saindo para o almoço.' : 'Encerrando o expediente.'} Em que horário da gravação você parou?
          </label>
          <input id="horario-gravacao" type="time" autoFocus value={horario} onChange={(e) => setHorario(e.target.value)} />
          <div className="acoes">
            <button type="submit" disabled={ocupado}>{pausa === 'almoco' ? 'Confirmar saída' : 'Confirmar fim do expediente'}</button>
            <button type="button" className="secundario" onClick={() => { setPausa(null); setErro('') }}>Voltar</button>
          </div>
        </form>
      )}
      <div className="acoes">
        {s === 'em_andamento' && !pausa && (
          <>
            <button type="button" onClick={aoNovaOcorrencia}>{rotuloNova}</button>
            <button type="button" className="secundario" disabled={ocupado} onClick={() => { setPausa('almoco'); setTerminar(null) }}>Saí para o almoço</button>
            <button type="button" className="secundario" disabled={ocupado} onClick={() => { setPausa('fim-expediente'); setTerminar(null) }}>Fim do expediente</button>
            {!terminar
              ? (
                <>
                  <button type="button" className="secundario" onClick={() => setTerminar('terminar')}>Terminei o dia</button>
                  <button type="button" className="azul" onClick={() => setTerminar('sem-quebra')}>Não houve quebra</button>
                </>
              ) : (
                <span className="acoes">
                  <span>{terminar === 'terminar' ? 'Terminou de ver as câmeras deste dia?' : 'Terminou de ver as câmeras e não houve quebra neste dia?'}</span>
                  <button type="button" className={terminar === 'terminar' ? '' : 'azul'} disabled={ocupado} onClick={() => fazer(terminar)}>
                    {terminar === 'terminar' ? 'Sim, terminei' : 'Sim, não houve quebra'}
                  </button>
                  <button type="button" className="secundario" onClick={() => setTerminar(null)}>Não</button>
                </span>
              )}
          </>
        )}
        {s === 'almoco' && <button type="button" disabled={ocupado} onClick={() => fazer('voltar-almoco')}>Voltei do almoço</button>}
        {s === 'fora_expediente' && <button type="button" disabled={ocupado} onClick={() => fazer('inicio-expediente')}>Início do expediente</button>}
      </div>
      <Aviso erro={erro} />
    </div>
  )
}

/** Histórico de um mercadinho num dia: quem pegou, pausas, término e ocorrências. O administrador libera ou reabre. */
function DetalheDia({ id, admin, aoFechar, aoMudar }) {
  const [d, setD] = useState(null)
  const [erro, setErro] = useState('')
  const [motivo, setMotivo] = useState('')
  const [pedindo, setPedindo] = useState(false)
  useEffect(() => { api(`/pesquisa/${id}`).then(setD).catch((e) => setErro(e.message)) }, [id])
  async function admAcao(acao) {
    setErro('')
    if (acao === 'reabrir' && !motivo.trim()) return setErro('Escreva o motivo.')
    try { await api(`/pesquisa/${id}/${acao}`, { metodo: 'POST', corpo: { motivo } }); aoMudar(); aoFechar() } catch (e) { setErro(e.message) }
  }
  if (!d) return <div className="cartao"><Aviso erro={erro} /></div>
  const aberto = ['em_andamento', 'almoco', 'fora_expediente'].includes(d.situacao)
  // cancelar (04/12): apaga os horários do operador; o dia fica verde e as ocorrências continuam
  const acaoAdm = aberto ? ['cancelar', `Cancelar o dia de ${d.operador_nome}`, `Os horários de ${d.operador_nome} neste dia são apagados e o dia volta a ficar verde para outro operador pegar. As ocorrências já registradas continuam.`]
    : ['terminado', 'sem_quebra'].includes(d.situacao) ? ['reabrir', 'Reabrir o dia', 'O dia volta a ficar verde para alguém pesquisar de novo.'] : null
  return (
    <div className="cartao detalhe-dia" role="dialog" aria-label={`Histórico de ${d.mercadinho_nome} em ${dataBR(d.dia)}`}>
      <div className="cabecalho">
        <h3>{d.mercadinho_nome} · {dataBR(d.dia)}</h3>
        <button type="button" className="secundario pequeno" onClick={aoFechar}>Fechar</button>
      </div>
      <p>
        <span className={`etiqueta ${d.cor}`}>{SITUACAO_DIA[d.situacao]}</span>{' '}
        {d.operador_nome && <>com <strong>{d.operador_nome}</strong> · </>}
        {duracao(d.minutos_trabalhados)} trabalhados
      </p>
      <ol className="eventos" aria-label="Histórico">
        {d.eventos.map((e, i) => (
          <li key={i}><strong>{dataHora(e.em)}</strong> · {e.nome} · {e.por_nome}{e.horario_gravacao ? ` · parou a gravação às ${e.horario_gravacao}` : ''}{e.motivo ? ` · motivo: ${e.motivo}` : ''}</li>
        ))}
      </ol>
      {d.ocorrencias.length > 0 && (
        <p className="sutil">Ocorrências registradas neste dia: {d.ocorrencias.map((o) => `#${o.numero}`).join(', ')}</p>
      )}
      {admin && acaoAdm && (!pedindo
        ? <button type="button" className="secundario" onClick={() => setPedindo(true)}>{acaoAdm[1]}</button>
        : (
          <div className="formulario">
            <p className="sutil">{acaoAdm[2]}</p>
            <label>{acaoAdm[0] === 'cancelar' ? 'Motivo (opcional)' : 'Motivo'}<input value={motivo} onChange={(e) => setMotivo(e.target.value)} placeholder={acaoAdm[0] === 'cancelar' ? 'ex.: pegou o dia errado' : 'ex.: faltou ver uma câmera'} /></label>
            <div className="acoes">
              <button type="button" onClick={() => admAcao(acaoAdm[0])}>{acaoAdm[0] === 'cancelar' ? 'Sim, cancelar' : acaoAdm[1]}</button>
              <button type="button" className="secundario" onClick={() => setPedindo(false)}>Voltar</button>
            </div>
          </div>
        ))}
      <Aviso erro={erro} />
    </div>
  )
}

/** Consulta do histórico da pesquisa por período, mercadinho e operador. */
export function HistoricoPesquisa({ mercadinhos }) {
  const [f, setF] = useState({ de: '', ate: '', mercadinho_id: '', operador_id: '' })
  const [dados, setDados] = useState(null)
  const [aberto, setAberto] = useState(null)
  const [erro, setErro] = useState('')
  const carregar = useCallback(() => {
    const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString()
    api(`/pesquisa/historico${q ? `?${q}` : ''}`).then(setDados).catch((e) => setErro(e.message))
  }, [f])
  useEffect(() => { carregar() }, [carregar])
  const campo = (k) => ({ value: f[k], onChange: (e) => setF({ ...f, [k]: e.target.value }) })
  return (
    <div className="historico-pesquisa">
      <div className="filtros">
        <div><label htmlFor="h-de">De</label><input id="h-de" type="date" {...campo('de')} /></div>
        <div><label htmlFor="h-ate">Até</label><input id="h-ate" type="date" {...campo('ate')} /></div>
        <div>
          <label htmlFor="h-merc">Mercadinho</label>
          <select id="h-merc" {...campo('mercadinho_id')}>
            <option value="">Todos</option>
            {mercadinhos.map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="h-op">Operador</label>
          <select id="h-op" {...campo('operador_id')}>
            <option value="">Todos</option>
            {(dados?.operadores || []).map((o) => <option key={o.id} value={o.id}>{o.nome}</option>)}
          </select>
        </div>
      </div>
      <Aviso erro={erro} />
      {dados && dados.dias.length === 0 && <p className="sutil">Nenhum dia pesquisado neste filtro.</p>}
      <div className="tabela-rolagem">
        {dados && dados.dias.length > 0 && (
          <table className="tabela">
            <thead><tr><th>Dia</th><th>Mercadinho</th><th>Situação</th><th>Operador</th><th>Início</th><th>Término</th><th>Trabalhado</th><th>Ocorrências</th></tr></thead>
            <tbody>
              {dados.dias.map((d) => (
                <tr key={d.id} data-testid="linha-historico" className="clicavel" onClick={() => setAberto(d.id)}>
                  <td>{dataBR(d.dia)}</td><td>{d.mercadinho_nome}</td>
                  <td><span className={`etiqueta ${d.cor}`}>{SITUACAO_DIA[d.situacao]}</span></td>
                  <td>{d.operador_nome || [...d.eventos].reverse().find((e) => e.tipo === 'pegou')?.por_nome || '—'}</td>
                  <td>{d.inicio ? dataHora(d.inicio) : '—'}</td><td>{d.termino ? dataHora(d.termino) : '—'}</td>
                  <td>{duracao(d.minutos_trabalhados)}</td><td>{d.ocorrencias}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      {aberto && <DetalheDia id={aberto} admin={false} aoFechar={() => setAberto(null)} aoMudar={carregar} />}
    </div>
  )
}

/** Janela (05/12/2026): ao tocar num mercadinho verde, abre sobreposta logo abaixo do nome tocado
 * (onde está o mouse/dedo) para a pessoa confirmar que pegou o dia. Sem espaço embaixo, abre em cima. */
function ConfirmarPegar({ pegar, aoConfirmar, aoSemQuebra, aoCancelar }) {
  const [ocupado, setOcupado] = useState(false)
  const ref = useRef(null)
  const [pos, setPos] = useState(null)
  useEffect(() => {
    const tecla = (e) => { if (e.key === 'Escape') aoCancelar() }
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  }, [aoCancelar])
  useLayoutEffect(() => {
    const r = pegar.ancora
    const el = ref.current
    if (!r || !el) return
    const larg = el.offsetWidth, alt = el.offsetHeight, m = 8
    const left = Math.max(m, Math.min(r.left, window.innerWidth - larg - m))
    const embaixo = r.bottom + 6
    const top = embaixo + alt > window.innerHeight - m && r.top - alt - 6 > m ? r.top - alt - 6 : embaixo
    setPos({ top: top + window.scrollY, left: left + window.scrollX })
  }, [pegar])
  async function confirmar(acao) { setOcupado(true); try { await acao() } finally { setOcupado(false) } }
  return createPortal(
    <>
      <div className="janela-fundo" data-testid="janela-fundo" onClick={aoCancelar} />
      <div ref={ref} className="janela confirmar-pegar" role="dialog" aria-modal="true" aria-labelledby="titulo-pegar"
        style={pos ? { top: pos.top, left: pos.left } : { visibility: pegar.ancora ? 'hidden' : 'visible' }}>
        <h3 id="titulo-pegar">Confirmar que você pegou o dia</h3>
        <p className="janela-alvo"><strong>{pegar.mercadinho.nome}</strong> · {dataBR(pegar.dia)}</p>
        <p className="sutil">O dia fica com você até você terminar. Ninguém mais pode pegar este mercadinho neste dia.
          Se já viu as câmeras e não houve quebra, toque em <strong>Não houve quebra</strong>: o dia fica azul.</p>
        <div className="acoes">
          <button type="button" autoFocus disabled={ocupado} onClick={() => confirmar(aoConfirmar)}>Pegar o dia</button>
          <button type="button" className="azul" disabled={ocupado} onClick={() => confirmar(aoSemQuebra)}>Não houve quebra</button>
          <button type="button" className="secundario" onClick={aoCancelar}>Cancelar</button>
        </div>
      </div>
    </>,
    document.body,
  )
}

export default function AgendaPesquisa({ aoNovaOcorrencia, rotuloNova }) {
  const [mes, setMes] = useState(null)
  const [a, setA] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [pegar, setPegar] = useState(null)   // {dia, mercadinho}
  const [aberto, setAberto] = useState(null) // id do dia para ver o histórico
  const [aba, setAba] = useState('agenda')
  const carregar = useCallback(() => {
    api(`/pesquisa/agenda${mes ? `?mes=${mes}` : ''}`).then((r) => { setA(r); setMes(r.mes) }).catch((e) => setErro(e.message))
  }, [mes])
  useEffect(() => { carregar() }, [carregar])

  async function confirmarPegar() {
    setErro(''); setOk('')
    try {
      await api('/pesquisa/pegar', { metodo: 'POST', corpo: { mercadinho_id: pegar.mercadinho.id, dia: pegar.dia } })
      setOk(`Você pegou ${pegar.mercadinho.nome} em ${dataBR(pegar.dia)}. Bom trabalho!`)
      setPegar(null); carregar()
    } catch (e) { setErro(e.message); setPegar(null) }
  }
  async function marcarSemQuebra() {
    setErro(''); setOk('')
    try {
      await api('/pesquisa/sem-quebra', { metodo: 'POST', corpo: { mercadinho_id: pegar.mercadinho.id, dia: pegar.dia } })
      setOk(`${pegar.mercadinho.nome} em ${dataBR(pegar.dia)} marcado como sem quebra.`)
      setPegar(null); carregar()
    } catch (e) { setErro(e.message); setPegar(null) }
  }
  function tocar(dia, m, reg, ev) {
    setErro(''); setOk('')
    if (reg && reg.situacao !== 'livre') return setAberto(reg.id)
    if (a.meu_dia) return setErro(`Você já está com ${a.meu_dia.mercadinho_nome} em ${dataBR(a.meu_dia.dia)}. Termine esse antes de pegar outro.`)
    setPegar({ dia, mercadinho: m, ancora: ev?.currentTarget?.getBoundingClientRect() })
  }
  if (!a) return erro ? <Aviso erro={erro} /> : <Carregando />
  const [ano, mm] = a.mes.split('-').map(Number)
  return (
    <div className="pesquisa">
      {a.meu_dia && <MeuDia dia={a.meu_dia} aoMudar={carregar} aoNovaOcorrencia={aoNovaOcorrencia} rotuloNova={rotuloNova} />}
      <div className="abas-filtro" role="group" aria-label="Pesquisa nas câmeras">
        <button type="button" className={`pequeno ${aba === 'agenda' ? '' : 'secundario'}`} aria-pressed={aba === 'agenda'} onClick={() => setAba('agenda')}>Agenda da pesquisa</button>
        <button type="button" className={`pequeno ${aba === 'historico' ? '' : 'secundario'}`} aria-pressed={aba === 'historico'} onClick={() => setAba('historico')}>Histórico</button>
      </div>
      {aba === 'historico' ? <HistoricoPesquisa mercadinhos={a.mercadinhos} /> : (
        <>
          {!a.meu_dia && <p className="sutil">Para registrar ocorrências, toque num mercadinho <strong>verde</strong> de um dia que já passou e pegue o dia.</p>}
          <div className="legenda-agenda sutil">
            <span><i className="bolinha verde" /> Livre</span>
            <span><i className="bolinha amarelo" /> Pesquisando</span>
            <span><i className="bolinha vermelho" /> Terminado</span>
            <span><i className="bolinha azul" /> Não houve quebra</span>
          </div>
          <Aviso erro={erro} ok={ok} />
          {pegar && <ConfirmarPegar pegar={pegar} aoConfirmar={confirmarPegar} aoSemQuebra={marcarSemQuebra} aoCancelar={() => setPegar(null)} />}
          {aberto && <DetalheDia id={aberto} admin={a.admin} aoFechar={() => setAberto(null)} aoMudar={carregar} />}
          <div className="cabecalho mes-agenda">
            <button type="button" className="secundario pequeno" aria-label="Mês anterior" onClick={() => setMes(mesSeguinte(a.mes, -1))}>‹</button>
            <h3>{MESES[mm - 1].replace(/^./, (c) => c.toUpperCase())} de {ano}</h3>
            <button type="button" className="secundario pequeno" aria-label="Próximo mês" onClick={() => setMes(mesSeguinte(a.mes, 1))}>›</button>
          </div>
          <div className="agenda" data-testid="agenda">
            {SEMANA.map((s) => <div key={s} className="agenda-semana">{s}</div>)}
            {diasDoMes(a.mes).map((dia, i) => {
              if (!dia) return <div key={`v${i}`} className="agenda-vazio" aria-hidden="true" />
              const passou = dia < a.hoje
              const regs = a.dias[dia] || {}
              return (
                <div key={dia} className={`agenda-dia ${passou ? '' : 'bloqueado'} ${dia === a.hoje ? 'hoje' : ''}`} data-testid={`dia-${dia}`}>
                  <div className="agenda-num">{Number(dia.slice(8))}<span className="agenda-dia-semana"> {SEMANA[new Date(`${dia}T12:00`).getDay()]}</span></div>
                  {passou ? a.mercadinhos.map((m) => {
                    const reg = regs[m.id]
                    const corDia = reg?.cor || 'verde'
                    const titulo = reg && reg.situacao !== 'livre' ? `${m.nome}: ${SITUACAO_DIA[reg.situacao]} (${reg.operador_nome || ''})` : `${m.nome}: livre`
                    return (
                      <button type="button" key={m.id} className={`chip-merc ${corDia}`} title={titulo} aria-label={`${dataBR(dia)} ${titulo}`}
                        onClick={(ev) => tocar(dia, m, reg, ev)}>
                        <span className="chip-nome">{m.nome}</span>
                        {reg?.operador_nome && reg.situacao !== 'livre' && <span className="chip-op">{reg.operador_nome.split(' ')[0]}</span>}
                      </button>
                    )
                  }) : <span className="sutil agenda-bloq">{dia === a.hoje ? 'Hoje' : ''}</span>}
                </div>
              )
            })}
          </div>
        </>
      )}
    </div>
  )
}
