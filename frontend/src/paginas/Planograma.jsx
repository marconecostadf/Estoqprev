import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { dataBR, dataHora, real } from '../formatos'
import CampoBusca from '../componentes/CampoBusca'

const ONDE = ['Vendas', 'Planograma geral']

function ListaProdutos({ titulo, itens }) {
  if (!itens.length) return null
  return (
    <details>
      <summary>{titulo} ({itens.length})</summary>
      <ul className="mini">{itens.map((p) => <li key={p.codigo}>{p.nome} <span className="sutil">· {p.codigo}</span></li>)}</ul>
    </details>
  )
}

function Enviar({ rodada, aoEnviar }) {
  const [mercadinhoId, setMercadinhoId] = useState('')
  const [arquivo, setArquivo] = useState(null)
  const [previa, setPrevia] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const campo = useRef(null)
  const [versao, setVersao] = useState(0)

  function formulario() {
    const f = new FormData()
    f.append('arquivo', arquivo)
    f.append('mercadinho_id', mercadinhoId)
    return f
  }
  const mostrarErro = (e) => setErro(e.erros?.length ? `${e.message} ${e.erros.join(' ')}` : e.message)

  async function conferir() {
    setErro(''); setOk(''); setPrevia(null)
    if (!mercadinhoId) { setErro('Escolha de qual mercadinho é este planograma.'); return }
    if (!arquivo) { setErro('Escolha o arquivo.'); return }
    setOcupado(true)
    try { setPrevia(await api('/planograma/previa', { metodo: 'POST', formulario: formulario() })) }
    catch (e) { mostrarErro(e) } finally { setOcupado(false) }
  }

  async function confirmar() {
    setErro(''); setOcupado(true)
    try {
      const r = await api('/planograma/confirmar', { metodo: 'POST', formulario: formulario() })
      const l = r.lista_mercadinho
      let msg = `${r.mercadinho.nome}: lista atualizada com ${l.produtos} produtos (${l.entraram} entraram, ${l.sairam} saíram).`
      const novos = (r.central?.incluidos || 0) + (r.central?.reativados || 0)
      msg += novos ? ` Estoque central: ${novos} produtos novos deram entrada, com saldo 0.` : ' Estoque central: nenhum produto novo.'
      const fora = r.rodada.fora_dos_planogramas?.length || 0
      if (r.pronta_para_atualizar) {
        if (fora) msg += ` Atenção: ${fora} produtos do estoque central não estão em nenhum planograma e precisam ser removidos.`
        msg += ' Todos os mercadinhos enviaram: toque em "Atualizar estoque central" na rodada.'
      } else {
        msg += ` Faltam os planogramas de ${r.rodada.faltam.join(', ')}.`
      }
      setOk(msg)
      setPrevia(null); setArquivo(null); setMercadinhoId('')
      if (campo.current) campo.current.value = ''
      setVersao((v) => v + 1)
      aoEnviar()
    } catch (e) { mostrarErro(e) } finally { setOcupado(false) }
  }

  const lm = previa?.lista_mercadinho
  return (
    <div className="cartao" data-testid="enviar-planograma">
      <h3>Enviar planograma</h3>
      <p className="onde">No TouchPay: <strong>{ONDE.join(' › ')}</strong> (versão Excel)</p>
      <p className="sutil">Um arquivo por mercadinho. Ele atualiza a lista e o preço de venda do mercadinho na hora e dá entrada no estoque central, com saldo 0, nos produtos que ainda não estão lá.</p>
      <p className="sutil">A base precisa estar vazia: antes do primeiro planograma da rodada, toque em <strong>Limpar base</strong>.</p>
      <label htmlFor="plan-merc">Mercadinho deste arquivo</label>
      <select id="plan-merc" value={mercadinhoId} onChange={(e) => { setMercadinhoId(e.target.value); setPrevia(null) }}>
        <option value="">Escolha…</option>
        {(rodada?.mercadinhos || []).map((m) => (
          <option key={m.id} value={m.id} disabled={m.enviado}>{m.nome}{m.enviado ? ' (já enviado nesta rodada)' : ''}</option>
        ))}
      </select>
      <label htmlFor="plan-arq">Arquivo (.xlsx)</label>
      <input key={versao} id="plan-arq" ref={campo} type="file" accept=".xlsx,.xls"
        onChange={(e) => { setArquivo(e.target.files[0] || null); setPrevia(null); setErro(''); setOk('') }} />
      <Aviso erro={erro} ok={ok} />
      {lm && (
        <div className="resumo-importacao" data-testid="previa-planograma">
          <p><strong>Lista do {previa.mercadinho.nome}</strong>: {lm.produtos} produtos no arquivo.
            {' '}{lm.entram.length} entram, {lm.saem.length} saem e {lm.ficam} continuam.</p>
          <ListaProdutos titulo="Entram na lista" itens={lm.entram} />
          <ListaProdutos titulo="Saem da lista" itens={lm.saem} />
          <ListaProdutos titulo="Dão entrada no estoque central" itens={previa.central.entram || []} />
          {previa.central.ja_enviou_nesta_rodada && (
            <p className="aviso erro" role="alert">Este mercadinho já enviou o planograma nesta rodada. Só é permitido um arquivo por mercadinho.</p>
          )}
        </div>
      )}
      <div className="acoes">
        {lm
          ? <>
            <button onClick={confirmar} disabled={ocupado || previa.central.ja_enviou_nesta_rodada}>Confirmar importação</button>
            <button className="secundario" onClick={() => setPrevia(null)}>Voltar</button>
          </>
          : <button onClick={conferir} disabled={ocupado}>{ocupado ? 'Lendo…' : 'Conferir arquivo'}</button>}
      </div>
    </div>
  )
}

function Rodada({ rodada, aoMudar }) {
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [ocupado, setOcupado] = useState(false)
  if (!rodada) return null
  async function atualizar() {
    setErro(''); setOk(''); setOcupado(true)
    try {
      const c = await api('/planograma/rodada/atualizar-central', { metodo: 'POST' })
      setOk(`Estoque central atualizado: ${c.incluidos} incluídos, ${c.reativados} reativados, ${c.atualizados} atualizados e ` +
        `${c.marcados_exclusao} fora de todos os planogramas.` +
        (c.marcados_exclusao ? ' Confirme a remoção no quadro "Remover do estoque central".' : ''))
      aoMudar()
    } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  const enviados = rodada.mercadinhos.filter((m) => m.enviado).length
  async function cancelar() {
    setErro('')
    try { await api('/planograma/rodada/cancelar', { metodo: 'POST' }); aoMudar() } catch (e) { setErro(e.message) }
  }
  const u = rodada.ultima_concluida
  const fora = rodada.fora_dos_planogramas || []
  return (
    <div className="cartao" data-testid="rodada-central">
      <h3>Rodada do estoque central</h3>
      <p className="sutil">Cada planograma enviado já dá entrada nos produtos novos. Quando todos os mercadinhos ativos enviarem, o app avisa
        quais produtos do central não estão em nenhum planograma e aparece o botão para atualizar o estoque central.
        Ele atualiza só a lista de produtos: não mexe na quantidade nem na validade.</p>
      <p><strong>{enviados} de {rodada.mercadinhos.length}</strong> mercadinhos enviaram.</p>
      <ul className="mini">
        {rodada.mercadinhos.map((m) => (
          <li key={m.id}>
            {m.enviado
              ? <><span className="etiqueta verde">Enviado</span> {m.nome} <span className="sutil">· {dataHora(m.enviado_em)} · {m.enviado_por} · {m.produtos} produtos</span></>
              : <><span className="etiqueta destaque">Falta</span> {m.nome}</>}
          </li>
        ))}
      </ul>
      {fora.length > 0 && (
        <div className="aviso erro" data-testid="fora-dos-planogramas">
          <p><strong>{fora.length} produtos do estoque central não estão em nenhum planograma.</strong> Toque em Atualizar estoque central
            e depois confirme a remoção deles.</p>
          <details>
            <summary>Ver produtos ({fora.length})</summary>
            <ul className="mini">{fora.map((p) => <li key={p.codigo}>{p.nome} · {p.codigo} · {p.saldo > 0 ? `saldo ${p.saldo} un` : 'sem saldo'}</li>)}</ul>
          </details>
        </div>
      )}
      <Aviso erro={erro} ok={ok} />
      {rodada.id && (
        <div className="acoes">
          {rodada.pronta_para_atualizar && (
            <button onClick={atualizar} disabled={ocupado}>{ocupado ? 'Atualizando…' : 'Atualizar estoque central'}</button>
          )}
          <button className="secundario" onClick={cancelar} disabled={ocupado}>Cancelar rodada</button>
        </div>
      )}
      {u && (
        <p className="sutil">Última rodada concluída em {dataHora(u.concluida_em)}: {u.resultado.incluidos} incluídos,
          {' '}{u.resultado.reativados} reativados, {u.resultado.atualizados} atualizados e {u.resultado.marcados_exclusao} fora de todos os planogramas.</p>
      )}
    </div>
  )
}

function Exclusoes({ produtos, aoMudar }) {
  const [sel, setSel] = useState([])
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const marcados = produtos.filter((p) => p.marcado_exclusao)
  const selComSaldo = marcados.filter((p) => sel.includes(p.codigo) && p.saldo > 0)
  const alternar = (c) => setSel(sel.includes(c) ? sel.filter((x) => x !== c) : [...sel, c])

  async function enviar(acao) {
    setErro(''); setOk('')
    try {
      const r = await api(`/planograma/central/${acao}`, { metodo: 'POST', corpo: { codigos: sel } })
      if (acao === 'excluir') {
        setOk(`${r.excluidos} removidos do estoque central.` +
          (r.com_saldo.length ? ` Retire do central o saldo de: ${r.com_saldo.map((p) => `${p.nome} (${p.saldo} un)`).join(', ')}.` : ''))
      } else {
        setOk(`${r.mantidos} mantidos no estoque central.`)
      }
      setSel([]); aoMudar()
    } catch (e) { setErro(e.message) }
  }

  return (
    <div className="cartao" data-testid="exclusoes-central">
      <h3>Remover do estoque central</h3>
      <p className="sutil">Produtos do central que não vieram em nenhum planograma, com ou sem saldo. Só saem quando você confirmar.
        Produto com saldo também pode ser removido: confira o saldo e retire o produto do central.</p>
      {marcados.length === 0 && <p className="sutil">Nenhum produto marcado.</p>}
      {marcados.length > 0 && (
        <>
          <label className="linha-check">
            <input type="checkbox" checked={sel.length === marcados.length}
              onChange={(e) => setSel(e.target.checked ? marcados.map((p) => p.codigo) : [])} /> Selecionar todos
          </label>
          <ul className="lista">
            {marcados.map((p) => (
              <li key={p.codigo}>
                <label className="linha-check">
                  <input type="checkbox" checked={sel.includes(p.codigo)} onChange={() => alternar(p.codigo)} />
                  {p.nome} <span className="sutil">· {p.codigo} · {real(p.preco_venda)}</span>
                  {p.saldo > 0 ? <span className="etiqueta vermelho">Saldo {p.saldo} un</span> : <span className="etiqueta cinza">Sem saldo</span>}
                </label>
              </li>
            ))}
          </ul>
          {selComSaldo.length > 0 && (
            <p className="aviso erro" role="alert">Atenção: {selComSaldo.length} selecionado(s) ainda têm saldo no central
              ({selComSaldo.map((p) => `${p.nome}: ${p.saldo} un`).join(', ')}).</p>
          )}
          <div className="acoes">
            <button onClick={() => enviar('excluir')} disabled={!sel.length}>Confirmar remoção ({sel.length})</button>
            <button className="secundario" onClick={() => enviar('manter')} disabled={!sel.length}>Manter no central</button>
          </div>
        </>
      )}
      <Aviso erro={erro} ok={ok} />
      <p className="sutil">{produtos.length} produtos no estoque central.</p>
    </div>
  )
}

function Validades({ mercadinhos, aoMudar = () => {} }) {
  const [arquivo, setArquivo] = useState(null)
  const [vinculos, setVinculos] = useState({})
  const [previa, setPrevia] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const campo = useRef(null)
  const [versao, setVersao] = useState(0)
  const [conferidoCom, setConferidoCom] = useState(null)

  function formulario() {
    const f = new FormData()
    f.append('arquivo', arquivo)
    f.append('vinculos', JSON.stringify(vinculos))
    return f
  }
  async function conferir() {
    setErro(''); setOk(''); setPrevia(null)
    if (!arquivo) { setErro('Escolha o arquivo de validade.'); return }
    setOcupado(true)
    try {
      const r = await api('/planograma/validade/previa', { metodo: 'POST', formulario: formulario() })
      // o mercadinho reconhecido vem pré-escolhido; a pessoa pode trocar por outro
      const v = { ...vinculos }
      r.pontos.forEach((p) => { if (!v[p.codigo] && p.mercadinho_id) v[p.codigo] = p.mercadinho_id })
      setVinculos(v); setConferidoCom(JSON.stringify(v)); setPrevia(r)
    }
    catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  async function confirmar() {
    setErro(''); setOcupado(true)
    try {
      const r = await api('/planograma/validade/confirmar', { metodo: 'POST', formulario: formulario() })
      setOk(`Validades atualizadas: ${r.pontos.map((p) => `${p.mercadinho_nome} (${p.resumo.atualizados} produtos)`).join('; ')}.`)
      aoMudar()
      setPrevia(null); setArquivo(null); setVinculos({}); setConferidoCom(null)
      if (campo.current) campo.current.value = ''
      setVersao((v) => v + 1)
    } catch (e) { setErro(e.erros?.length ? `${e.message} ${e.erros.join(' ')}` : e.message) } finally { setOcupado(false) }
  }

  const mudou = previa && conferidoCom !== JSON.stringify(vinculos)
  const podeConfirmar = previa?.ok && !mudou
  return (
    <div className="cartao" data-testid="validades-planograma">
      <h3>Datas de validade</h3>
      <p className="onde">No TouchPay: <strong>Estoque › Relatórios operacionais › Produtos a vencer</strong></p>
      <p className="sutil">Um arquivo só com todos os mercadinhos. O app separa pelo ponto de venda e troca a validade da lista
        de cada mercadinho que veio no arquivo. A validade fica no registro de cada produto da lista e vale para todas as telas (Validade e transferências, painel e lista de compra).</p>
      <p className="sutil"><strong>Envie depois do planograma, no mesmo dia:</strong> cada mercadinho do arquivo precisa ter recebido o planograma hoje.</p>
      <label htmlFor="val-arq">Arquivo de validade (.xlsx)</label>
      <input key={versao} id="val-arq" ref={campo} type="file" accept=".xlsx,.xls"
        onChange={(e) => { setArquivo(e.target.files[0] || null); setPrevia(null); setVinculos({}); setErro(''); setOk('') }} />
      <Aviso erro={erro} ok={ok} />
      {previa && previa.pontos.length > 0 && (
        <div className="ligar-ponto">
          {previa.pontos.map((p) => (
            <div key={p.codigo}>
              <label htmlFor={`val-ponto-${p.codigo}`}>Ponto {p.codigo} - {p.nome} é qual mercadinho?</label>
              <select id={`val-ponto-${p.codigo}`} value={vinculos[p.codigo] || ''}
                onChange={(e) => setVinculos({ ...vinculos, [p.codigo]: e.target.value })}>
                <option value="">Escolha…</option>
                {mercadinhos.map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
              </select>
            </div>
          ))}
          <p className="sutil">O app já escolhe o mercadinho ligado ao ponto. Para gravar em outro mercadinho, troque aqui e
            toque em Conferir de novo: a ligação do ponto passa para o mercadinho escolhido.</p>
        </div>
      )}
      {previa && !previa.ok && previa.erros.length > 0 && (
        <ul className="erros" role="alert">{previa.erros.map((x) => <li key={x}>{x}</li>)}</ul>
      )}
      {podeConfirmar && (
        <ul className="mini resumo-importacao" data-testid="previa-validades">
          {previa.pontos.map((p) => (
            <li key={p.codigo}>
              <strong>{p.mercadinho_nome}</strong>: {p.resumo.no_arquivo} registros no arquivo, {p.resumo.atualizados} com validade, {p.resumo.sem_validade} ficam sem validade,
              {' '}{p.resumo.vencidos} vencidos e {p.resumo.vencendo} vencendo.
              <ListaProdutos titulo="Fora da lista do mercadinho (não são gravados)" itens={p.resumo.fora_da_lista} />
            </li>
          ))}
        </ul>
      )}
      <div className="acoes">
        {podeConfirmar
          ? <>
            <button onClick={confirmar} disabled={ocupado}>Confirmar validades</button>
            <button className="secundario" onClick={() => setPrevia(null)}>Voltar</button>
          </>
          : <button onClick={conferir} disabled={ocupado}>{ocupado ? 'Lendo…' : 'Conferir validades'}</button>}
      </div>
    </div>
  )
}

function ListaCentral({ produtos }) {
  const [busca, setBusca] = useState('')
  const t = busca.trim().toLowerCase()
  const vistos = produtos.filter((p) => !t || (p.nome || '').toLowerCase().includes(t) || p.codigo.includes(t))
  return (
    <div className="cartao" data-testid="lista-central">
      <h3>Lista do estoque central</h3>
      <p className="sutil">{produtos.length} produtos, compostos pelos planogramas de todos os mercadinhos.</p>
      <label htmlFor="busca-central">Buscar</label>
      <CampoBusca id="busca-central" value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Nome ou código de barras" />
      <ul className="mini">
        {vistos.slice(0, 200).map((p) => (
          <li key={p.codigo}>{p.nome} <span className="sutil">· {p.codigo} · {real(p.preco_venda)} · saldo {p.saldo}</span>
            {p.marcado_exclusao && <span className="etiqueta vermelho">Fora dos planogramas</span>}</li>
        ))}
      </ul>
      {vistos.length > 200 && <p className="sutil">Mostrando 200 de {vistos.length}. Use a busca.</p>}
    </div>
  )
}

const CHAVE_DESTINO = 'estoqprev_planograma_destino'
function destinoSalvo() {
  try { return localStorage.getItem(CHAVE_DESTINO) || 'central' } catch { return 'central' }
}

function ListasMercadinhos({ versao }) {
  const [resumo, setResumo] = useState([])
  const [aberto, setAberto] = useState(null)
  const [itens, setItens] = useState([])
  useEffect(() => { api('/planograma/mercadinhos').then(setResumo).catch(() => {}) }, [versao])
  async function abrir(id) {
    if (aberto === id) { setAberto(null); return }
    setAberto(id); setItens([])
    try { setItens(await api(`/planograma/mercadinho/${id}`)) } catch { setItens([]) }
  }
  return (
    <div className="cartao" data-testid="listas-mercadinhos">
      <h3>Listas dos mercadinhos</h3>
      <p className="sutil">Confira o que está gravado na lista de cada mercadinho.</p>
      <p data-testid="total-listas"><strong>Total: {resumo.reduce((t, m) => t + m.produtos, 0)} registros, {' '}
        {resumo.reduce((t, m) => t + m.com_validade, 0)} atualizados com validade.</strong></p>
      <ul className="lista">
        {resumo.map((m) => (
          <li key={m.id}>
            <button className="secundario" onClick={() => abrir(m.id)} aria-expanded={aberto === m.id}>
              {m.nome}: {m.produtos} produtos
            </button>
            <div className="sutil">Planograma: {m.ultimo_planograma_em ? dataHora(m.ultimo_planograma_em) : 'nunca enviado'}
              {' '}· Validade: {m.ultima_validade_em ? `${dataHora(m.ultima_validade_em)} (${m.com_validade} com data)` : 'nunca enviada'}</div>
            {aberto === m.id && (
              <ul className="mini" data-testid={`itens-${m.id}`}>
                {itens.slice(0, 300).map((p) => (
                  <li key={p.codigo}>{p.nome} <span className="sutil">· {p.codigo} · estoque {p.quantidade_estoque ?? '—'}
                    {' '}· desejada {p.quantidade_desejada ?? '—'} · validade {p.validade ? dataBR(p.validade) : '—'}</span></li>
                ))}
                {itens.length > 300 && <li className="sutil">Mostrando 300 de {itens.length}.</li>}
              </ul>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

function LimparBase({ aoLimpar }) {
  const [aberto, setAberto] = useState(false)
  const [texto, setTexto] = useState('')
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [ocupado, setOcupado] = useState(false)
  async function limpar() {
    setErro(''); setOk(''); setOcupado(true)
    try {
      const r = await api('/planograma/limpar-base', { metodo: 'POST', corpo: { confirmacao: texto } })
      setOk(`Base limpa: ${r.produtos_apagados} produtos apagados das listas dos mercadinhos` +
        `${r.rodada_cancelada ? ', a rodada aberta foi cancelada' : ''} e a lista do Comprar no mercado foi zerada` +
        `${r.itens_compra_zerados ? ` (${r.itens_compra_zerados} itens)` : ''}. Pode começar a rodada da semana.`)
      setAberto(false); setTexto('')
      aoLimpar()
    } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }
  return (
    <div className="cartao" data-testid="limpar-base">
      <h3>Limpar base</h3>
      <p className="sutil">Use antes da rodada da semana. Apaga a lista de todos os mercadinhos, com as validades, cancela a
        rodada aberta e zera a lista do Comprar no mercado. O estoque central e as compras já feitas não são mexidos.</p>
      {!aberto && <div className="acoes"><button className="secundario" onClick={() => { setAberto(true); setOk('') }}>Limpar base</button></div>}
      {aberto && (
        <div role="group" aria-label="Confirmar limpeza">
          <p className="aviso erro">Isto apaga as listas de todos os mercadinhos e a lista do Comprar no mercado, e não pode ser desfeito. Para confirmar, digite LIMPAR.</p>
          <label htmlFor="confirma-limpar">Digite LIMPAR</label>
          <input id="confirma-limpar" value={texto} onChange={(e) => setTexto(e.target.value)} autoComplete="off" />
          <div className="acoes">
            <button onClick={limpar} disabled={ocupado || texto.trim().toUpperCase() !== 'LIMPAR'}>{ocupado ? 'Limpando…' : 'Confirmar limpeza'}</button>
            <button className="secundario" onClick={() => { setAberto(false); setTexto(''); setErro('') }}>Cancelar</button>
          </div>
        </div>
      )}
      <Aviso erro={erro} ok={ok} />
    </div>
  )
}

export default function Planograma() {
  const [rodada, setRodada] = useState(null)
  const [central, setCentral] = useState([])
  const [destino, setDestino] = useState(destinoSalvo)
  const [versao, setVersao] = useState(0)
  const carregar = () => {
    setVersao((v) => v + 1)
    api('/planograma/rodada').then(setRodada).catch(() => {})
    api('/planograma/central').then(setCentral).catch(() => {})
  }
  useEffect(carregar, [])
  function escolher(d) {
    setDestino(d)
    try { localStorage.setItem(CHAVE_DESTINO, d) } catch { /* sem armazenamento: só não lembra */ }
  }

  const paraRemover = Math.max(rodada?.marcados_exclusao || 0, rodada?.fora_dos_planogramas?.length || 0)
  return (
    <section>
      <h2>Importar planograma</h2>
      {destino === 'mercadinho' && paraRemover > 0 && (
        <div className="aviso erro" role="alert" data-testid="aviso-remover-central">
          {paraRemover} produtos do estoque central não estão em nenhum planograma e precisam ser removidos.{' '}
          <button className="secundario" onClick={() => escolher('central')}>Ver no estoque central</button>
        </div>
      )}
      <fieldset className="destino-importacao">
        <legend>Onde salvar</legend>
        <label className="linha-check"><input type="radio" name="destino" checked={destino === 'central'}
          onChange={() => escolher('central')} /> Estoque central</label>
        <label className="linha-check"><input type="radio" name="destino" checked={destino === 'mercadinho'}
          onChange={() => escolher('mercadinho')} /> Lista do mercadinho</label>
      </fieldset>
      {destino === 'central'
        ? <p className="sutil">Envie o planograma de <strong>todos os mercadinhos</strong>. O produto que ainda não existe no central
          entra na hora. Quando o último mercadinho enviar, o app avisa o que não está em nenhum arquivo: toque em
          <strong> Atualizar estoque central</strong> e confirme a remoção.
          Cada envio também atualiza a lista daquele mercadinho.</p>
        : <p className="sutil">O planograma atualiza a lista do mercadinho na hora: entra o que está no arquivo e sai o que não
          está. O mesmo envio conta para a rodada do estoque central. As datas de validade entram pelo quadro ao lado.</p>}
      {destino === 'central'
        ? (
          <div className="quadros-importacao">
            <Rodada rodada={rodada} aoMudar={carregar} />
            <Enviar rodada={rodada} aoEnviar={carregar} />
            <Exclusoes produtos={central} aoMudar={carregar} />
            <ListaCentral produtos={central} />
            <LimparBase aoLimpar={carregar} />
          </div>
        )
        : (
          <div className="quadros-importacao">
            <Enviar rodada={rodada} aoEnviar={carregar} />
            <Validades mercadinhos={rodada?.mercadinhos || []} aoMudar={carregar} />
            <ListasMercadinhos versao={versao} />
            <LimparBase aoLimpar={carregar} />
          </div>
        )}
    </section>
  )
}
