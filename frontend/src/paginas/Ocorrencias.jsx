import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import AgendaPesquisa from '../componentes/AgendaPesquisa'
import Aviso from '../componentes/Aviso'
import Carregando from '../componentes/Carregando'
import Verificacao from '../componentes/Verificacao'
import JanelaAncorada from '../componentes/JanelaAncorada'
import Midia, { MidiaProtegida } from '../componentes/Midia'
import FotoAmpliada from '../componentes/FotoAmpliada'
import EnviarConferencia from '../componentes/EnviarConferencia'
import MontarOrcamento from '../componentes/MontarOrcamento'
import { contasOrcamento, valorReal } from '../orcamento'
import Identificar from '../componentes/Identificar'
import SoltarArquivo from '../componentes/SoltarArquivo'
import { enviarFotoDaPessoa } from '../componentes/enviarSindico'
import ResultadoWhatsApp from '../componentes/ResultadoWhatsApp'
import Telefone from '../componentes/Telefone'
import { MarcaContato, desfazerContatoPessoa, registrarContatoPessoa } from '../componentes/ContatoCobranca'
import { useAuth } from '../auth'
import { dataBR, dataHora, real, mascaraTelefone } from '../formatos'
import * as rascunho from '../rascunhoOcorrencia'

const toque = () => typeof window !== 'undefined' && window.matchMedia?.('(pointer: coarse)').matches

function agoraLocal() {
  const d = new Date()
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 16)
}

function paraCampo(iso) {
  const d = new Date(iso)
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 16)
}

/** Linha "mercadinho · data e hora" com o botão para corrigir a data e a hora (cadastro errado). */
function DataHora({ o, setD, extra, podeTrocar = true }) {
  const [editando, setEditando] = useState(false)
  const [valor, setValor] = useState('')
  const [salvando, setSalvando] = useState(false)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const trocas = o.trocas_data_hora || []

  function abrir() { setValor(paraCampo(o.data_hora)); setErro(''); setOk(''); setEditando(true) }
  async function salvar(e) {
    e.preventDefault(); setErro('')
    if (!valor) return setErro('Informe a data e a hora.')
    setSalvando(true)
    try {
      const r = await api(`/ocorrencias/${o.id}/data-hora`, { metodo: 'PUT', corpo: { data_hora: new Date(valor).toISOString() } })
      setD(r); setEditando(false); setOk('Data e hora trocadas.')
    } catch (err) { setErro(err.message) } finally { setSalvando(false) }
  }
  return (
    <div className="data-hora-ocorrencia">
      {!editando || !podeTrocar ? (
        <p className="sutil">
          {o.mercadinho_nome} · <strong>{dataHora(o.data_hora)}</strong>{extra}{' '}
          {podeTrocar && <button type="button" className="link" onClick={abrir}>Trocar data e hora</button>}
        </p>
      ) : (
        <form className="acoes" onSubmit={salvar} aria-label="Trocar data e hora">
          <label>Data e hora do fato
            <input type="datetime-local" value={valor} max={agoraLocal()} onChange={(e) => setValor(e.target.value)} required />
          </label>
          <button type="submit" disabled={salvando}>{salvando ? 'Salvando…' : 'Salvar'}</button>
          <button type="button" className="secundario" onClick={() => { setEditando(false); setErro('') }}>Cancelar</button>
        </form>
      )}
      <Aviso erro={erro} ok={ok} />
      {trocas.length > 0 && (
        <details className="sutil">
          <summary>Data trocada {trocas.length === 1 ? '1 vez' : `${trocas.length} vezes`}</summary>
          <ul className="mini">
            {trocas.map((t, i) => (
              <li key={i}>{dataHora(t.em)}: {t.por_nome} trocou de {dataHora(t.de)} para {dataHora(t.para)}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}

function Passos({ atual }) {
  const nomes = ['O que aconteceu', 'Quem é', 'Orçamento']
  return (
    <ol className="passos-ocorrencia" aria-label="Passos">
      {nomes.map((n, i) => (
        <li key={n} className={i + 1 === atual ? 'atual' : i + 1 < atual ? 'feito' : ''} aria-current={i + 1 === atual ? 'step' : undefined}>
          <span className="passo-num">{i + 1 < atual ? '✓' : i + 1}</span>{n}
        </li>
      ))}
    </ol>
  )
}

// Passo 1: área para soltar várias fotos e vídeos de uma vez (no celular, só fotos).
function SoltarVarios({ arquivos, setArquivos }) {
  const entrada = useRef(null)
  const [sobre, setSobre] = useState(false)
  const [erro, setErro] = useState('')
  const celular = toque()
  function juntar(lista) {
    setErro('')
    const aceitos = []
    for (const a of lista) {
      const foto = a.type.startsWith('image/')
      const video = a.type.startsWith('video/')
      if (!foto && !video) { setErro(`${a.name}: só fotos ou vídeos.`); continue }
      if (video && celular) { setErro('O vídeo é enviado pelo computador.'); continue }
      if (video && a.size > 50 * 1024 * 1024) { setErro(`${a.name}: o vídeo passa de 50 MB.`); continue }
      aceitos.push({ arquivo: a, url: foto ? URL.createObjectURL(a) : null })
    }
    const todos = [...arquivos, ...aceitos]
    if (todos.length > 10) setErro('No máximo 10 arquivos por ocorrência.')
    setArquivos(todos.slice(0, 10))
  }
  return (
    <div className="soltar-campo">
      <span className="soltar-rotulo">Fotos e vídeos das câmeras</span>
      <div className={`soltar-area grande ${sobre ? 'sobre' : ''}`} data-testid="soltar-varios" role="button" tabIndex={0}
        onClick={() => entrada.current?.click()}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); entrada.current?.click() } }}
        onDragOver={(e) => { e.preventDefault(); setSobre(true) }} onDragLeave={() => setSobre(false)}
        onDrop={(e) => { e.preventDefault(); setSobre(false); juntar([...(e.dataTransfer?.files || [])]) }}>
        <strong>{celular ? 'Toque para tirar ou escolher fotos' : 'Arraste aqui as fotos e os vídeos exportados do SIM Next'}</strong>
        <span className="sutil">{celular ? 'a câmera ou a galeria do celular' : 'ou clique para escolher · pode soltar vários de uma vez · vídeo até 50 MB'}</span>
      </div>
      <input ref={entrada} type="file" multiple aria-label="Fotos e vídeos" accept={celular ? 'image/*' : 'image/*,video/*'}
        className="soltar-entrada" onChange={(e) => { juntar([...e.target.files]); e.target.value = '' }} />
      {erro && <span className="erro-campo" role="alert">{erro}</span>}
      {arquivos.length > 0 && (
        <ul className="miniaturas">
          {arquivos.map((a, i) => (
            <li key={`${a.arquivo.name}-${i}`} data-testid="miniatura">
              {a.url ? <img src={a.url} alt={a.arquivo.name} /> : <div className="miniatura-video">🎬<span>{a.arquivo.name}</span></div>}
              <button type="button" className="tirar" aria-label={`Tirar ${a.arquivo.name}`}
                onClick={() => setArquivos(arquivos.filter((_, k) => k !== i))}>×</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

// Passo 1: a ocorrência é do dia que o operador pegou na agenda da pesquisa (mercadinho e data já vêm do dia).
function Passo1({ meuDia, aoCriar, aoSair }) {
  const { usuario } = useAuth()
  const uid = usuario?.id
  const [hora, setHora] = useState('')
  const [obs, setObs] = useState('')
  const [arquivos, setArquivos] = useState([])
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState('')
  const [pronto, setPronto] = useState(false) // só grava o rascunho depois de ler o que estava guardado
  const [deOutroDia, setDeOutroDia] = useState(null)
  const [restaurado, setRestaurado] = useState(false)

  // volta como estava: hora, observação e arquivos escolhidos antes de sair da tela
  useEffect(() => {
    let vivo = true
    const t = rascunho.lerTexto(uid)
    rascunho.lerArquivos(uid).then((lista) => {
      if (!vivo) return
      if (t) {
        setHora(t.hora || ''); setObs(t.obs || '')
        if (meuDia && t.dia && (t.dia !== meuDia.dia || t.mercadinho_id !== meuDia.mercadinho_id)) setDeOutroDia(t)
      }
      if (lista.length) setArquivos(lista.map((a) => ({ arquivo: a, url: a.type?.startsWith('image/') ? URL.createObjectURL(a) : null })))
      if ((t && (t.hora || t.obs)) || lista.length) setRestaurado(true)
      setPronto(true)
    })
    return () => { vivo = false }
  }, [uid]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!pronto || !meuDia) return
    rascunho.gravarTexto(uid, { hora, obs, dia: meuDia.dia, mercadinho_id: meuDia.mercadinho_id, mercadinho_nome: meuDia.mercadinho_nome })
  }, [pronto, uid, hora, obs, meuDia])
  useEffect(() => {
    if (pronto) rascunho.gravarArquivos(uid, arquivos.map((a) => a.arquivo))
  }, [pronto, uid, arquivos])
  async function limpar() {
    await rascunho.limparRascunho(uid)
    setHora(''); setObs(''); setArquivos([]); setDeOutroDia(null); setRestaurado(false)
  }

  if (!meuDia || meuDia.situacao !== 'em_andamento') {
    const msg = !meuDia ? 'Para registrar uma ocorrência, pegue antes um dia na agenda da pesquisa.'
      : meuDia.situacao === 'almoco' ? 'Você está no almoço. Toque em "Voltei do almoço" na agenda para continuar.'
        : 'Seu expediente está encerrado. Toque em "Início do expediente" na agenda para continuar.'
    return (
      <div className="cartao" data-testid="sem-dia">
        <p>{msg}</p>
        <button type="button" onClick={aoSair}>Ir para a agenda</button>
      </div>
    )
  }
  async function avancar(e) {
    e.preventDefault(); setErro('')
    if (!hora) return setErro('Informe a hora do fato.')
    if (!arquivos.length) return setErro('Adicione pelo menos uma foto ou um vídeo.')
    const fd = new FormData()
    fd.append('mercadinho_id', meuDia.mercadinho_id)
    fd.append('data_hora', new Date(`${meuDia.dia}T${hora}`).toISOString())
    fd.append('observacao', obs)
    arquivos.forEach((a) => fd.append('arquivos', a.arquivo))
    setEnviando(true)
    try {
      const r = await api('/ocorrencias', { metodo: 'POST', formulario: fd })
      setPronto(false)
      await rascunho.limparRascunho(uid)
      aoCriar(r)
    } catch (err) { setErro(err.message) } finally { setEnviando(false) }
  }
  return (
    <form className="cartao formulario largo" onSubmit={avancar} aria-label="O que aconteceu">
      <p data-testid="dia-da-ocorrencia"><strong>{meuDia.mercadinho_nome}</strong> · dia <strong>{dataBR(meuDia.dia)}</strong> <span className="sutil">(o dia que você pegou na agenda)</span></p>
      {restaurado && (
        <p className="aviso-rascunho" data-testid="rascunho-restaurado">
          Voltou como você deixou.{deOutroDia ? <strong> Atenção: este rascunho foi começado em {deOutroDia.mercadinho_nome} no dia {dataBR(deOutroDia.dia)}.</strong> : null}{' '}
          <button type="button" className="link" onClick={limpar}>Limpar rascunho</button>
        </p>
      )}
      <div className="linha-campos">
        <label>Hora do fato
          <input type="time" value={hora} onChange={(e) => setHora(e.target.value)} required />
        </label>
      </div>
      <SoltarVarios arquivos={arquivos} setArquivos={setArquivos} />
      <label>Observação (opcional)<input value={obs} onChange={(e) => setObs(e.target.value)} placeholder="ex.: camisa azul, entrou com mochila" /></label>
      <Aviso erro={erro} />
      <button type="submit" disabled={enviando}>{enviando ? 'Procurando rostos…' : 'Próximo: quem é →'}</button>
    </form>
  )
}

/** Percentual de semelhança ao lado da foto salva da pessoa (pedido 14/12/2026). Verde a partir do mínimo dos Parâmetros. */
function Parecida({ valor, minima }) {
  if (valor == null) return null
  return <span className={`etiqueta ${valor >= (minima || 75) ? 'verde' : 'cinza'}`} data-testid="parecida">{valor}% parecida</span>
}

function CartaoSugestao({ s, aoConfirmar, aoRecusar }) {
  return (
    <div className="sugestao" data-testid="sugestao">
      {s.tem_foto ? <Midia pessoaId={s.id} /> : <div className="midia-vazia">Sem foto</div>}
      <div className="sugestao-texto">
        <span className="etiqueta verde grande-etiqueta">{s.semelhanca}% parecida</span>
        <strong>Parece ser {s.nome || `a ${s.rotulo}`}</strong>
        <span className="sutil">{s.ocorrencias} ocorrência{s.ocorrencias === 1 ? '' : 's'}{s.saldo_pendente > 0 ? ` · deve ${real(s.saldo_pendente)}` : ''}</span>
      </div>
      <div className="acoes">
        <button type="button" onClick={aoConfirmar}>É ela</button>
        <button type="button" className="secundario" onClick={aoRecusar}>Não é</button>
      </div>
    </div>
  )
}

function Passo2({ d, acao }) {
  const o = d.ocorrencia
  const [rostoId, setRostoId] = useState(o.rostos[0]?.id || null)
  const [lista, setLista] = useState(false)
  const sugestoes = (rostoId && d.sugestoes[rostoId]) || []
  const escolher = (pessoa_id) => acao(`/ocorrencias/${o.id}/pessoa`, { pessoa_id: pessoa_id || null, rosto_id: rostoId })
  return (
    <div className="cartao passo2">
      {o.rostos.length > 1 && (
        <>
          <p><strong>Achei {o.rostos.length} rostos nas imagens.</strong> Toque em quem levou os produtos.</p>
          <div className="rostos-escolha">
            {o.rostos.map((r) => (
              <button type="button" key={r.id} className={`rosto-botao ${r.id === rostoId ? 'escolhido' : ''}`} onClick={() => setRostoId(r.id)} aria-pressed={r.id === rostoId}>
                <MidiaProtegida caminho={`/ocorrencias/${o.id}/rostos/${r.id}`} alt="Rosto encontrado" />
              </button>
            ))}
          </div>
        </>
      )}
      <div className="passo2-grade">
        <div className="rosto-atual">
          {rostoId
            ? <MidiaProtegida caminho={`/ocorrencias/${o.id}/rostos/${rostoId}`} alt="Rosto da ocorrência" />
            : <div className="midia-vazia">Sem rosto</div>}
          <span className="sutil">{rostoId ? 'Rosto desta ocorrência' : 'Não achei rosto nas imagens'}</span>
        </div>
        <div className="sugestoes">
          {!d.reconhecimento && <p className="sutil">O reconhecimento automático está desligado. Escolha a pessoa na lista, a olho.</p>}
          {d.reconhecimento && rostoId && sugestoes.length === 0 && (
            <p><strong>Ninguém parecido neste mercadinho.</strong> <span className="sutil">(mostro a partir de {d.semelhanca_minima}% de semelhança)</span></p>
          )}
          {d.reconhecimento && !rostoId && <p><strong>Não achei rosto nas fotos.</strong> Escolha na lista ou cadastre como pessoa nova.</p>}
          {sugestoes.map((s) => (
            <CartaoSugestao key={s.id} s={s} aoConfirmar={() => escolher(s.id)}
              aoRecusar={() => acao(`/ocorrencias/${o.id}/recusar`, { pessoa_id: s.id })} />
          ))}
          <button type="button" className={sugestoes.length ? 'secundario' : ''} onClick={() => escolher(null)}>
            {sugestoes.length ? 'Não é nenhuma delas: pessoa nova' : 'É uma pessoa nova'}
          </button>
          <p className="sutil">Pessoa nova recebe um número (ex.: Pessoa #13). O nome você coloca depois, no cadastro dela.</p>
          {d.pessoas_do_mercadinho.length > 0 && (
            <button type="button" className="link" onClick={() => setLista(!lista)} aria-expanded={lista}>
              {lista ? 'Esconder a lista' : `Escolher na lista do mercadinho (${d.pessoas_do_mercadinho.length})`}
            </button>
          )}
        </div>
      </div>
      {lista && (
        <div className="comparar-grade">
          {d.pessoas_do_mercadinho.map((p) => (
            <div key={p.id} className="comparar-item" data-testid="pessoa-lista">
              {p.tem_foto ? <Midia pessoaId={p.id} /> : <div className="midia-vazia">Sem foto</div>}
              <Parecida valor={p.semelhancas?.[rostoId]} minima={d.semelhanca_minima} />
              <strong>{p.rotulo}</strong>
              <span className="sutil">{p.saldo_pendente > 0 ? `deve ${real(p.saldo_pendente)}` : 'sem pendência'}</span>
              <button type="button" className="pequeno" onClick={() => escolher(p.id)}>É esta</button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

/** Dados de quem levou e, se for o caso, do responsável pela dívida (ex.: menor de idade na foto, um maior no contato). */
function DadosPessoa({ d, setD }) {
  const p = d.pessoa
  const vazio = (v) => v || ''
  const [editando, setEditando] = useState(false)
  const [f, setF] = useState({})
  const [outro, setOutro] = useState(false)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [salvando, setSalvando] = useState(false)
  if (!p) return null
  function abrir() {
    setF({ nome: vazio(p.nome), telefone: mascaraTelefone(p.telefone), apartamento: vazio(p.apartamento), observacao: vazio(p.observacao),
      responsavel_nome: vazio(p.responsavel_nome), responsavel_telefone: mascaraTelefone(p.responsavel_telefone), responsavel_parentesco: vazio(p.responsavel_parentesco) })
    setOutro(!!(p.responsavel_nome || p.responsavel_telefone)); setErro(''); setOk(''); setEditando(true)
  }
  const campo = (k) => ({ value: f[k] || '', onChange: (e) => setF({ ...f, [k]: /telefone/.test(k) ? mascaraTelefone(e.target.value) : e.target.value }) })
  async function salvar(e) {
    e.preventDefault(); setErro(''); setSalvando(true)
    const corpo = outro ? f : { ...f, responsavel_nome: '', responsavel_telefone: '', responsavel_parentesco: '' }
    try {
      setD(await api(`/ocorrencias/${d.ocorrencia.id}/pessoa-dados`, { metodo: 'PUT', corpo }))
      setEditando(false); setOk('Dados salvos.')
    } catch (err) { setErro(err.message) } finally { setSalvando(false) }
  }
  // tocar no WhatsApp ou na ligação marca "Entrado em contato" em quem está devendo (o servidor confere)
  const setContatos = (contatos) => setD((x) => ({ ...x, contatos_cobranca: contatos }))
  const contatar = (canal) => { setErro(''); return registrarContatoPessoa(p.id, canal).then(setContatos).catch((e) => setErro(`O contato não foi marcado: ${e.message}`)) }
  // o relatório desta ocorrência já tem a marca dele no orçamento, com o próprio Desfazer
  const contatos = (d.contatos_cobranca || []).filter((c) => !(c.origem === 'conferencia' && c.ocorrencia_id === d.ocorrencia.id))
  if (!editando) {
    return (
      <div className="dados-pessoa" data-testid="dados-pessoa">
        <div className="sutil">{p.telefone && <>tel. <Telefone numero={p.telefone} de={p.rotulo || p.nome} aoContatar={contatar} /></>}{p.telefone && p.apartamento ? ' · ' : ''}{p.apartamento ? `apto ${p.apartamento}` : ''}{!p.telefone && !p.apartamento && 'Sem telefone nem apartamento.'}{p.observacao ? ` · ${p.observacao}` : ''}</div>
        {p.responsavel_nome || p.responsavel_telefone
          ? <div><span className="etiqueta amarelo">Responsável</span> {p.responsavel_nome}{p.responsavel_parentesco ? ` (${p.responsavel_parentesco})` : ''}{p.responsavel_telefone && <> · tel. <Telefone numero={p.responsavel_telefone} de={p.responsavel_nome || 'responsável'} aoContatar={contatar} /></>} <span className="sutil">· a cobrança vai para o responsável</span></div>
          : null}
        <MarcaContato contatos={contatos} aoMudar={setContatos} aoErro={setErro} aoDesfazer={(cid) => desfazerContatoPessoa(p.id, cid)} />
        <button type="button" className="link" onClick={abrir}>Editar dados da pessoa</button>
        <Aviso erro={erro} ok={ok} />
      </div>
    )
  }
  return (
    <form className="formulario dados-pessoa" onSubmit={salvar} aria-label="Dados da pessoa">
      <div className="linha-campos">
        <label>Nome de quem levou<input {...campo('nome')} placeholder="se souber" /></label>
        <label>Telefone (WhatsApp)<input {...campo('telefone')} inputMode="tel" placeholder="(61) 99999-9999" /></label>
        <label>Apartamento<input {...campo('apartamento')} /></label>
      </div>
      <label className="caixa-marcar">
        <input type="checkbox" checked={outro} onChange={(e) => setOutro(e.target.checked)} />
        Quem responde pela dívida é outra pessoa (ex.: quem levou é menor de idade)
      </label>
      {outro && (
        <div className="linha-campos">
          <label>Nome do responsável<input {...campo('responsavel_nome')} /></label>
          <label>Telefone do responsável<input {...campo('responsavel_telefone')} inputMode="tel" placeholder="(61) 99999-9999" /></label>
          <label>Parentesco<input {...campo('responsavel_parentesco')} placeholder="ex.: mãe, pai" /></label>
        </div>
      )}
      <label>Observação<input {...campo('observacao')} placeholder="ex.: menor de idade, mora no bloco C" /></label>
      <Aviso erro={erro} />
      <div className="acoes">
        <button type="submit" disabled={salvando}>{salvando ? 'Salvando…' : 'Salvar dados'}</button>
        <button type="button" className="secundario" onClick={() => setEditando(false)}>Cancelar</button>
      </div>
    </form>
  )
}

// Envios do relatório de conferência: a marca aparece na hora na tela
const mudarConferencias = (setD) => (conferencias) => setD((x) => ({ ...x, ocorrencia: { ...x.ocorrencia, conferencias } }))

function Passo3({ d, setD, acao, concluir }) {
  return (
    <div className="cartao">
      <div className="pessoa-escolhida">
        {d.pessoa?.tem_foto ? <Midia pessoaId={d.pessoa.id} className="mini" /> : null}
        <Parecida valor={d.ocorrencia.semelhanca_confirmada} minima={d.semelhanca_minima} />
        <div>
          <strong>{d.pessoa?.rotulo}</strong>
          <div className="sutil">{d.ocorrencia.mercadinho_nome} · {dataHora(d.ocorrencia.data_hora)}</div>
        </div>
        <button type="button" className="secundario pequeno" onClick={() => acao(`/ocorrencias/${d.ocorrencia.id}/voltar`)}>← Trocar pessoa</button>
      </div>
      <DadosPessoa d={d} setD={setD} />
      <MontarOrcamento orcamento={d.orcamento} ocorrencia={d.ocorrencia} pessoa={d.pessoa} aoMudarConferencias={mudarConferencias(setD)} aoMudar={(orc) => setD((x) => ({ ...x, orcamento: orc }))} aoFechar={concluir}
        rotuloFechar="Concluir ocorrência" rotuloConfirmar="Confirmar: vai para a Cobrança" />
    </div>
  )
}

/** Fotos e vídeos gravados na ocorrência. Tocar numa foto abre ampliada, com zoom (pedido 14/12/2026). */
function Galeria({ o }) {
  const [aberta, setAberta] = useState(null)
  if (o.midias_apagadas_em) return <p className="sutil">Fotos e vídeos apagados pelo prazo.</p>
  const caminho = (m) => `/ocorrencias/${o.id}/midias/${m.id}`
  const fotos = o.midias.filter((m) => m.tipo === 'foto').map((m) => ({ caminho: caminho(m), nome: m.nome }))
  return (
    <div className="galeria">
      {o.midias.map((m) => (
        <MidiaProtegida key={m.id} caminho={caminho(m)} tipo={m.tipo} alt={m.nome}
          aoAmpliar={m.tipo === 'foto' ? () => setAberta(fotos.findIndex((f) => f.caminho === caminho(m))) : undefined} />
      ))}
      {aberta != null && <FotoAmpliada fotos={fotos} indice={aberta} aoTrocar={setAberta} aoFechar={() => setAberta(null)} />}
    </div>
  )
}

function EnviarSindico({ pessoa, ocorrenciaId }) {
  const { pode, novo } = useAuth()
  const [erro, setErro] = useState('')
  const [res, setRes] = useState(null)
  if (!pessoa.tem_foto || pessoa.nome) return null
  if (novo && !pode(['ocorrencias', 'sindicos'])) return null // quem cobra não envia a foto
  async function enviar() {
    setErro(''); setRes(null)
    try { setRes(await enviarFotoDaPessoa(pessoa, ocorrenciaId)) } catch (e) { setErro(e.message) }
  }
  return (
    <div className="enviar-sindico">
      <p className="sutil">Ainda não se sabe quem é. Peça ao síndico o reconhecimento pela foto.</p>
      <div className="acoes">
        <button type="button" onClick={enviar}>Enviar foto ao síndico</button>
        {novo ? <Link to="/ocorrencias?aba=identificar">Ver quem falta identificar</Link> : pode('sindicos') && <Link to="/sindicos">Acompanhar envios</Link>}
      </div>
      <Aviso erro={erro} />
      <ResultadoWhatsApp r={res} />
    </div>
  )
}

const FORMAS_PAG = { dinheiro: 'Dinheiro', pix: 'Pix', cartao: 'Cartão', outro: 'Outro' }

/** Janela sobreposta ao tocar num produto da lista (05/12/2026): marca como pago (total ou parcial) e abate do total.
 * Quantidade: se falta 1 já vem 1; se falta mais de um vem zerada para preencher. */
function PagarItem({ orc, item, ancora, aoFechar, aoPagar }) {
  const falta = item.quantidade - (item.quantidade_paga || 0)
  const preco = item.preco_cobrado ?? item.preco_venda
  const [qtd, setQtd] = useState(falta === 1 ? 1 : 0)
  const [forma, setForma] = useState('dinheiro')
  const [erro, setErro] = useState('')
  const [enviando, setEnviando] = useState(false)
  const valor = (q) => Math.min(Math.round(q * preco * 100) / 100, orc.saldo)
  async function pagar(q) {
    if (!(q > 0)) { setErro('Informe a quantidade paga.'); return }
    setErro(''); setEnviando(true)
    try {
      const novo = await api(`/cobranca/orcamentos/${orc.id}/itens/pagamento`, { metodo: 'POST', corpo: { produto_codigo: item.produto_codigo, quantidade: q, forma } })
      aoPagar(novo, `${q}x ${item.produto_nome} ${q === falta ? 'pago' : 'pago (parcial)'}: ${real(valor(q))} abatido do total.`)
    } catch (e) { setErro(e.message); setEnviando(false) }
  }
  const mudar = (n) => setQtd(Math.max(0, Math.min(falta, n)))
  return (
    <JanelaAncorada ancora={ancora} aoFechar={aoFechar} className="janela-pagar" role="dialog" aria-modal="true" aria-label="Marcar como pago">
      <h3>Marcar como pago</h3>
      <p className="janela-alvo">{item.produto_nome}</p>
      <p className="sutil">{item.quantidade} un · {real(preco)} cada{preco > item.preco_venda ? ', com a taxa de serviço' : ''}{item.quantidade_paga ? ` · já pago ${item.quantidade_paga}` : ''} · falta {falta}</p>
      <Aviso erro={erro} />
      <label htmlFor="pi-qtd">Quantidade paga</label>
      <div className="qtd-linha">
        <button type="button" className="secundario pequeno" aria-label="Menos" onClick={() => mudar(qtd - 1)}>−</button>
        <input id="pi-qtd" inputMode="numeric" value={qtd} onFocus={(e) => e.target.select()}
          onChange={(e) => mudar(Number(e.target.value.replace(/\D/g, '') || 0))} />
        <button type="button" className="secundario pequeno" aria-label="Mais" onClick={() => mudar(qtd + 1)}>+</button>
      </div>
      <p>Valor a abater: <strong data-testid="valor-abater">{real(valor(qtd))}</strong></p>
      <label htmlFor="pi-forma">Forma</label>
      <select id="pi-forma" value={forma} onChange={(e) => setForma(e.target.value)}>
        {Object.entries(FORMAS_PAG).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
      </select>
      <div className="acoes">
        <button type="button" disabled={enviando} onClick={() => pagar(falta)}>Pago total ({falta})</button>
        <button type="button" className="secundario" disabled={enviando || qtd <= 0 || qtd >= falta} onClick={() => pagar(qtd)}>Pago parcial</button>
        <button type="button" className="secundario" onClick={aoFechar}>Cancelar</button>
      </div>
    </JanelaAncorada>
  )
}

const SIT_ORC = { pendente: ['Falta pagar', 'amarelo'], pago: ['Pago', 'verde'], cancelado: ['Cancelado', 'cinza'] }

/** O orçamento da ocorrência concluída: itens, contas e o botão para alterar (enquanto houver saldo a pagar). */
/** Em "Alterar orçamento": troca a foto da pessoa (pedido 08/12/2026). Grava na hora, sem esperar o Salvar. */
function TrocarFotoOrcamento({ d, setD, versao, aoTrocar }) {
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [enviando, setEnviando] = useState(false)
  const p = d.pessoa
  if (!p) return null
  async function trocar(arquivo) {
    setErro(''); setOk(''); setEnviando(true)
    const fd = new FormData(); fd.append('arquivo', arquivo)
    try {
      const nova = await api(`/pessoas/${p.id}/midia/foto`, { metodo: 'PUT', formulario: fd })
      setD({ ...d, pessoa: { ...p, tem_foto: nova?.tem_foto ?? true } })
      aoTrocar()
      setOk('Foto trocada.')
    } catch (e) { setErro(e.message) } finally { setEnviando(false) }
  }
  return (
    <div className="orc-foto" data-testid="orcamento-foto">
      {p.tem_foto ? <Midia pessoaId={p.id} versao={versao} className="mini" /> : <div className="midia-vazia mini">Sem foto</div>}
      <div>
        <Aviso erro={erro} ok={ok} />
        <SoltarArquivo rotulo={enviando ? 'Enviando a foto…' : 'Trocar a foto'} accept="image/*" capture="environment" aoEscolher={trocar} />
      </div>
    </div>
  )
}

function OrcamentoConcluido({ d, setD, versaoFoto = 0, aoTrocarFoto = () => {}, alterando, setAlterando }) {
  const { novo, pode } = useAuth()
  const orc = d.orcamento
  const [ok, setOk] = useState('')
  const [pagando, setPagando] = useState(null)
  if (!orc) return null
  const levou = orc.itens.filter((i) => i.tipo !== 'pago')
  const pagos = orc.itens.filter((i) => i.tipo === 'pago')
  const alteracoes = orc.alteracoes || []
  const contas = contasOrcamento(orc.itens, orc.total)
  const [sit, cor] = orc.desistida ? ['Cobrança desistida', 'cinza'] : SIT_ORC[orc.situacao] || [orc.situacao, 'cinza']
  if (alterando && orc.situacao === 'pendente') {
    return (
      <div className="orc-documento">
        <h4>{novo ? 'Alterar os produtos' : 'Alterar orçamento'}</h4>
        <TrocarFotoOrcamento d={d} setD={setD} versao={versaoFoto} aoTrocar={aoTrocarFoto} />
        <MontarOrcamento orcamento={orc} aoCancelar={() => setAlterando(false)}
          aoMudar={(alterado) => {
            // o relatório de conferência enviado antes não vale mais para os produtos novos (o servidor também tira a marca)
            const reenviar = d.ocorrencia.conferencias?.length > 0
            setD({ ...d, orcamento: alterado, ocorrencia: { ...d.ocorrencia, total: alterado.total, conferencias: [] } })
            setAlterando(false)
            setOk(novo ? `Ocorrência alterada. A cobrança já está com o valor novo.${reenviar ? ' Envie a conferência de novo.' : ''}` : 'Orçamento alterado. A Cobrança já está com o valor novo.')
          }} />
      </div>
    )
  }
  return (
    <div className="orc-documento" data-testid="orcamento-concluido">
      <div className="cabecalho">
        <h4>{novo ? 'O que levou' : 'Orçamento'}</h4>
        <span className={`etiqueta ${cor}`}>{sit}</span>
      </div>
      <Aviso ok={ok} />
      <table className="orc-tabela">
        <tbody>
          {levou.map((i, k) => {
            const pagas = i.quantidade_paga || 0
            const pagavel = orc.situacao === 'pendente' && pagas < i.quantidade
            return (
              <tr key={`r${k}`} data-testid="item-levou">
                <td>{i.quantidade}x {pagavel
                  ? <button type="button" className="link" onClick={(ev) => { setOk(''); setPagando({ item: i, ancora: ev.currentTarget.getBoundingClientRect() }) }}>{i.produto_nome}</button>
                  : i.produto_nome} <span className="sutil">({real(i.preco_venda)} cada)</span>
                  {pagas > 0 && <span className={`etiqueta ${pagas >= i.quantidade ? 'verde' : 'amarelo'}`}>{pagas >= i.quantidade ? 'pago' : `${pagas} de ${i.quantidade} pago`}</span>}
                  {' '}<Verificacao situacao={i.verificacao} verificado={i.verificado} quantidade={i.quantidade} />
                </td>
                <td>{real(valorReal(i))}</td>
              </tr>
            )
          })}
          {pagos.map((i, k) => (
            <tr key={`p${k}`} className="pago"><td>{i.quantidade}x {i.produto_nome} <span className="etiqueta verde">pagou no caixa</span></td><td>−{real(valorReal(i))}</td></tr>
          ))}
        </tbody>
        <tfoot>
          <tr data-testid="subtotal-orcamento"><td>Subtotal</td><td>{real(contas.subtotal)}</td></tr>
          <tr data-testid="taxa-servico"><td>Taxa de serviço</td><td>{real(contas.taxa)}</td></tr>
          <tr className="destaque" data-testid="total-orcamento"><td>Valor total</td><td>{real(orc.total)}</td></tr>
          {orc.pago > 0 && <tr><td>Já pago</td><td>{real(orc.pago)}</td></tr>}
          {orc.situacao === 'pendente' && <tr className="destaque"><td>Falta pagar</td><td>{real(orc.saldo)}</td></tr>}
        </tfoot>
      </table>
      {orc.situacao === 'pendente' && <p className="sutil">Toque no nome do produto para marcar como pago.</p>}
      {pagando && (
        <PagarItem orc={orc} item={pagando.item} ancora={pagando.ancora} aoFechar={() => setPagando(null)}
          aoPagar={(pago, msg) => {
            setPagando(null)
            setD({ ...d, orcamento: pago })
            setOk(pago.situacao === 'pago' ? `${msg} Dívida quitada.` : msg)
          }} />
      )}
      {['pendente', 'pago'].includes(orc.situacao) && (
        <EnviarConferencia ocorrencia={d.ocorrencia} pessoa={d.pessoa} itens={orc.itens} total={orc.total} pago={orc.pago} quitado={orc.situacao === 'pago'} aoMudarConferencias={mudarConferencias(setD)} />
      )}
      {orc.situacao === 'pendente' && (
        <div className="acoes">
          {!novo && <button type="button" className="secundario" onClick={() => { setOk(''); setAlterando(true) }}>Alterar orçamento</button>}
          {!novo && <Link to="/cobranca">Ir para a Cobrança</Link>}
          {novo && pode('cobranca') && d.pessoa && <Link to={`/pessoas?cobrar=${d.pessoa.id}`}>Ir para a cobrança</Link>}
        </div>
      )}
      {alteracoes.length > 0 && (
        <details className="sutil">
          <summary>Orçamento alterado {alteracoes.length === 1 ? '1 vez' : `${alteracoes.length} vezes`}</summary>
          <ul className="mini">
            {alteracoes.map((a, i) => (
              <li key={i}>{dataHora(a.em)}: {a.por_nome} mudou o total de {real(a.antes.total)} para {real(a.depois.total)}{a.motivo ? ` (${a.motivo})` : ''}</li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}

function Concluida({ d, setD, novaOcorrencia, aoSair }) {
  const { novo, pode } = useAuth()
  const o = d.ocorrencia
  const [versaoFoto, setVersaoFoto] = useState(0)
  // no modelo novo, produtos e data/hora mudam no mesmo lugar: "Alterar ocorrência"
  const [alterando, setAlterando] = useState(false)
  const pendente = d.orcamento?.situacao === 'pendente'
  return (
    <div className="cartao">
      <h3>Ocorrência #{o.numero}</h3>
      <DataHora o={o} setD={setD} extra={o.observacao ? ` · ${o.observacao}` : ''} podeTrocar={!novo || alterando} />
      {d.pessoa && (
        <div className="pessoa-escolhida">
          {d.pessoa.tem_foto ? <Midia pessoaId={d.pessoa.id} versao={versaoFoto} className="mini" /> : null}
          <Parecida valor={o.semelhanca_confirmada} minima={d.semelhanca_minima} />
          <div>
            <Link to={`/pessoas?id=${d.pessoa.id}`}><strong>{d.pessoa.rotulo}</strong></Link>
            {novo ? <div className="sutil">{d.pessoa.apartamento ? `apto ${d.pessoa.apartamento} · ` : ''}toque no nome para ver a ficha</div> : <DadosPessoa d={d} setD={setD} />}
          </div>
        </div>
      )}
      {novo && !alterando && <div className="acoes"><button type="button" className="secundario" onClick={() => setAlterando(true)}>Alterar ocorrência</button></div>}
      {novo && alterando && !pendente && (
        <div className="acoes">
          <span className="sutil">A cobrança já foi encerrada: dá para corrigir a data e a hora, os produtos não mudam mais.</span>
          <button type="button" className="secundario" onClick={() => setAlterando(false)}>Pronto</button>
        </div>
      )}
      <OrcamentoConcluido d={d} setD={setD} versaoFoto={versaoFoto} aoTrocarFoto={() => setVersaoFoto((v) => v + 1)} alterando={alterando} setAlterando={setAlterando} />
      {d.pessoa && <EnviarSindico pessoa={d.pessoa} ocorrenciaId={o.id} />}
      <Galeria o={o} />
      {!novo && novaOcorrencia && <div className="acoes"><button type="button" onClick={novaOcorrencia}>Nova ocorrência</button></div>}
      {novo && pode('ocorrencias') && (
        <div className="acoes">
          <button type="button" onClick={novaOcorrencia}>Registrar outra ocorrência</button>
          <button type="button" className="secundario" onClick={aoSair}>Voltar para as câmeras</button>
        </div>
      )}
    </div>
  )
}

function Assistente({ id, meuDia, aoTrocarId, aoSair, rotuloVoltar }) {
  const { usuario, novo } = useAuth()
  const uid = usuario?.id
  const [d, setD] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [descartar, setDescartar] = useState(false)
  const [ocupado, setOcupado] = useState(false)

  useEffect(() => {
    setErro(''); setOk('')
    if (!id) { setD(null); rascunho.marcarOnde(uid, 'nova'); return }
    api(`/ocorrencias/${id}`).then(setD).catch((e) => { rascunho.esquecerOnde(uid); setErro(e.message) })
  }, [id, uid])
  // em andamento: ao voltar para Ocorrências, abre nela de novo; concluída: o registro acabou
  const situacao = d?.ocorrencia?.situacao
  useEffect(() => {
    if (!id || !situacao) return
    if (situacao === 'aberta') rascunho.marcarOnde(uid, 'id', id)
    else rascunho.esquecerOnde(uid)
  }, [id, situacao, uid])

  const acao = useCallback(async (caminho, corpo) => {
    setErro(''); setOcupado(true)
    try { setD(await api(caminho, { metodo: 'POST', corpo: corpo || {} })) } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }, [])

  async function concluir() {
    const r = await api(`/ocorrencias/${d.ocorrencia.id}/concluir`, { metodo: 'POST' })
    setD(r)
    setOk(novo && !r.pessoa?.nome
      ? `Ocorrência concluída: ${real(r.ocorrencia.total)}. Falta saber quem é: envie a foto ao síndico.`
      : `Ocorrência concluída. ${real(r.ocorrencia.total)} foi para a Cobrança de ${r.pessoa?.rotulo}.`)
  }
  async function confirmarDescarte() {
    setErro('')
    try { await api(`/ocorrencias/${d.ocorrencia.id}`, { metodo: 'DELETE' }); rascunho.esquecerOnde(uid); aoSair() } catch (e) { setErro(e.message) }
  }

  const o = d?.ocorrencia
  const passo = !o ? 1 : o.situacao === 'concluida' ? 4 : o.pessoa_id ? 3 : 2
  useEffect(() => { try { window.scrollTo(0, 0) } catch { /* jsdom */ } }, [passo])
  if (id && !d) return <Aviso erro={erro} />
  return (
    <>
      <div className="cabecalho">
        <h2>{o ? `Ocorrência #${o.numero}` : 'Nova ocorrência'}</h2>
        <button type="button" className="secundario" onClick={aoSair}>← {rotuloVoltar || (novo ? 'Voltar' : 'Agenda e ocorrências')}</button>
      </div>
      {passo <= 3 && <Passos atual={passo} />}
      {passo > 1 && passo <= 3 && (
        <DataHora o={o} setD={setD} extra={` · ${o.midias.length} arquivo${o.midias.length === 1 ? '' : 's'}`} />
      )}
      <Aviso erro={erro} ok={ok} />
      {passo === 1 && <Passo1 meuDia={meuDia} aoSair={aoSair} aoCriar={(r) => { setD(r); aoTrocarId(r.ocorrencia.id) }} />}
      <div className={ocupado ? 'ocupado' : ''}>
        {passo === 2 && <Passo2 key={o.id} d={d} acao={acao} />}
        {passo === 3 && <Passo3 d={d} setD={setD} acao={acao} concluir={concluir} />}
        {passo === 4 && <Concluida d={d} setD={setD} novaOcorrencia={() => aoTrocarId(null)} aoSair={aoSair} />}
      </div>
      {passo > 1 && passo <= 3 && (
        <div className="descartar">
          {!descartar
            ? <button type="button" className="link" onClick={() => setDescartar(true)}>Descartar esta ocorrência</button>
            : (
              <div className="acoes">
                <span>Apagar a ocorrência, os arquivos{o.pessoa_criada_id ? ' e a pessoa nova' : ''}?</span>
                <button type="button" onClick={confirmarDescarte}>Sim, descartar</button>
                <button type="button" className="secundario" onClick={() => setDescartar(false)}>Não</button>
              </div>
            )}
        </div>
      )}
    </>
  )
}

const SITUACAO = { aberta: ['Em andamento', 'amarelo'], concluida: ['Concluída', 'verde'] }
const FILTROS = [['', 'Todas'], ['aberta', 'Em andamento'], ['concluida', 'Concluídas']]

function Pagamento({ o }) {
  if (o.orcamento_situacao === 'cancelado') return <span className="etiqueta cinza">Cobrança desistida</span>
  if (o.orcamento_situacao === 'pago') return <span className="etiqueta verde">Pago</span>
  if (o.orcamento_situacao === 'pendente' && o.saldo > 0) return <span className="etiqueta vermelho">Falta {real(o.saldo)}</span>
  return null
}

export default function Ocorrencias() {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const location = useLocation()
  const { usuario, novo, pode } = useAuth()
  const cameras = pode('ocorrencias') // no modelo novo, quem cobra também abre uma ocorrência por aqui
  const uid = usuario?.id
  const [dados, setDados] = useState(null)
  const rolagem = useRef(0) // onde a lista estava quando a ocorrência foi aberta
  const [meuDia, setMeuDia] = useState(undefined)
  const [merc, setMerc] = useState('')
  const [sit, setSit] = useState('')
  const [erro, setErro] = useState('')
  const id = params.get('id')
  const nova = params.get('nova') === '1'
  // saiu da tela no meio do registro: volta para onde estava
  const [voltando] = useState(() => (cameras && !id && !nova && !params.get('aba') ? rascunho.ondeEstava(uid) : null))
  useEffect(() => {
    if (voltando) setParams(voltando.onde === 'id' && voltando.id ? { id: voltando.id } : { nova: '1' }, { replace: true })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (id || nova || !cameras) return
    api(`/ocorrencias${merc ? `?mercadinho_id=${merc}` : ''}`).then(setDados).catch((e) => setErro(e.message))
  }, [merc, id, nova, cameras])
  // modelo novo: quem ainda ninguém sabe quem é, para a aba Identificar
  const [ident, setIdent] = useState(null)
  const carregarIdent = useCallback(() => { api('/prevencao/identificar').then(setIdent).catch((e) => setErro(e.message)) }, [])
  useEffect(() => { if (novo && !id && !nova && pode(['ocorrencias', 'sindicos'])) carregarIdent() }, [novo, id, nova, carregarIdent]) // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (cameras && !dados && (id || nova)) api('/ocorrencias?situacao=aberta').then(setDados).catch((e) => setErro(e.message))
  }, [dados, id, nova, cameras])
  useEffect(() => {  // a Nova ocorrência é do dia que o operador pegou na agenda
    if (nova && !id) { setMeuDia(undefined); api('/pesquisa/meu-dia').then(setMeuDia).catch((e) => setErro(e.message)) }
  }, [nova, id])

  // 14/12/2026: o Voltar da ocorrência volta para a tela de onde ela foi aberta
  // (a pessoa, a Base de perdas ou a lista, no mesmo ponto e com os mesmos filtros)
  const voltar = location.state?.voltar
  useEffect(() => {
    if (id || nova || !dados || !rolagem.current) return
    const y = rolagem.current
    rolagem.current = 0
    try { window.scrollTo(0, y) } catch { /* jsdom */ }
  }, [id, nova, dados])
  function sair() {
    rascunho.esquecerOnde(uid)
    if (voltar) { navigate(-1); return }
    setDados(null)
    navigate('/ocorrencias', { replace: true })
  }
  function abrir(oid) {
    try { rolagem.current = window.scrollY || 0 } catch { /* jsdom */ }
    setParams({ id: oid }, { state: { voltar: true } })
  }

  if (id || nova) {
    if ((cameras && !dados) || (nova && !id && meuDia === undefined)) return <section>{erro ? <Aviso erro={erro} /> : <Carregando />}</section>
    return (
      <section>
        <Assistente id={id} meuDia={meuDia}
          aoTrocarId={(novoId) => setParams(novoId ? { id: novoId } : { nova: '1' }, { replace: !!novoId })}
          rotuloVoltar={location.state?.rotulo}
          aoSair={sair} />
      </section>
    )
  }
  if (novo && !pode(['ocorrencias', 'sindicos'])) return <Navigate to="/pessoas" replace />
  const aba = !novo ? '' : !cameras || params.get('aba') === 'identificar' ? 'identificar' : 'pesquisa'
  const abas = novo && (
    <>
      <div className="cabecalho"><h2>Câmeras</h2></div>
      <div className="abas" role="tablist">
        {cameras && <button type="button" role="tab" aria-selected={aba === 'pesquisa'} className={aba === 'pesquisa' ? 'aba ativa' : 'aba'} onClick={() => setParams({}, { replace: true })}>Pesquisa</button>}
        <button type="button" role="tab" aria-selected={aba === 'identificar'} className={aba === 'identificar' ? 'aba ativa' : 'aba'} onClick={() => setParams({ aba: 'identificar' }, { replace: true })}>Identificar{ident ? ` (${ident.pessoas.length})` : ''}</button>
      </div>
    </>
  )
  if (aba === 'identificar') return <section>{abas}<Aviso erro={erro} />{!ident && !erro && <Carregando />}<Identificar d={ident} recarregar={carregarIdent} /></section>
  return (
    <section>
      {abas || <div className="cabecalho"><h2>Pesquisa nas câmeras e ocorrências</h2></div>}
      <p className="sutil">Pegue um dia de um mercadinho na agenda, assista às gravações desse dia e {novo ? 'registre cada ocorrência: fotos, vídeos, quem foi e o que levou.' : 'registre cada evento visto: fotos, vídeos, quem foi e o orçamento do que levou.'} O sistema sugere quem é pelo rosto, e você confirma.</p>
      <AgendaPesquisa aoNovaOcorrencia={() => setParams({ nova: '1' })} rotuloNova={novo ? 'Registrar ocorrência' : undefined} />
      <h3>{novo ? 'Últimas ocorrências' : 'Ocorrências registradas'}</h3>
      <Aviso erro={erro} />
      <div className="filtros">
        <div>
          <label htmlFor="o-merc">Mercadinho</label>
          <select id="o-merc" value={merc} onChange={(e) => setMerc(e.target.value)}>
            <option value="">Todos</option>
            {(dados?.mercadinhos || []).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
          </select>
        </div>
        <div className="abas-filtro" role="group" aria-label="Situação">
          {FILTROS.map(([v, n]) => (
            <button key={v} type="button" className={`pequeno ${sit === v ? '' : 'secundario'}`} aria-pressed={sit === v} onClick={() => setSit(v)}>{n}</button>
          ))}
        </div>
      </div>
      {!dados && !erro && <Carregando />}
      {dados && dados.ocorrencias.length > 0 && dados.ocorrencias.every((o) => sit && o.situacao !== sit) && <p className="sutil">Nenhuma ocorrência nesta situação.</p>}
      {dados && dados.ocorrencias.length === 0 && <p className="cartao">Nenhuma ocorrência ainda. Pegue um dia na agenda e toque em "{novo ? 'Registrar ocorrência' : 'Nova ocorrência'}" para registrar a primeira.</p>}
      <ul className="lista">
        {(dados?.ocorrencias || []).filter((o) => !sit || o.situacao === sit).map((o) => (
          <li key={o.id}>
            <button className="cartao ocorrencia-linha" onClick={() => abrir(o.id)} data-testid="ocorrencia">
              <span>
                <strong>#{o.numero}</strong> · {dataHora(o.data_hora)} · {o.mercadinho_nome}
                <div className="sutil">{o.pessoa_rotulo || 'Pessoa ainda não escolhida'} · {o.fotos} foto{o.fotos === 1 ? '' : 's'}{o.videos ? ` · ${o.videos} vídeo${o.videos === 1 ? '' : 's'}` : ''}{o.total != null ? ` · ${real(o.total)}` : ''}</div>
              </span>
              <span className="acoes">
                <Pagamento o={o} />
                {o.enviado_sindico && <span className="etiqueta azul" title="Foto enviada ao síndico">Enviado</span>}
                {o.situacao === 'concluida' && <Verificacao situacao={o.verificacao} />}
                <span className={`etiqueta ${SITUACAO[o.situacao]?.[1] || 'cinza'}`}>{SITUACAO[o.situacao]?.[0] || o.situacao}</span>
              </span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
