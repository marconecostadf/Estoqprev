import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { dataHora, real } from '../formatos'

const MOTIVOS = { quebra: 'Quebra', furto: 'Furto', perda: 'Perda' }
const SITUACOES = { contando: 'Contando', revisao: 'Revisando diferenças', finalizada: 'Finalizada', cancelada: 'Cancelada' }
const ORIGEM = { picklist: 'planograma', produtos_a_vencer: 'Produtos a vencer', central: 'saldo do central' }
const nomeLocal = (c) => (c.local === 'central' ? 'Estoque central' : c.mercadinho_nome)
const sinal = (n) => (n > 0 ? `+${n}` : String(n))

function Inicio({ abrir }) {
  const [locais, setLocais] = useState(null)
  const [recentes, setRecentes] = useState([])
  const [escolha, setEscolha] = useState('central')
  const [erro, setErro] = useState('')
  useEffect(() => {
    api('/conferencias/locais').then(setLocais).catch((e) => setErro(e.message))
    api('/conferencias?situacao=finalizada').then(setRecentes).catch(() => {})
  }, [])

  async function comecar(e) {
    e.preventDefault(); setErro('')
    const corpo = escolha === 'central' ? { local: 'central' } : { local: 'mercadinho', mercadinho_id: escolha }
    try { abrir((await api('/conferencias', { metodo: 'POST', corpo })).conferencia.id) } catch (err) { setErro(err.message) }
  }

  return (
    <>
      <form className="cartao" onSubmit={comecar}>
        <h3>Nova conferência</h3>
        <div className="linha-campos">
          <div>
            <label htmlFor="local">Onde vai contar</label>
            <select id="local" value={escolha} onChange={(e) => setEscolha(e.target.value)}>
              <option value="central">Estoque central</option>
              {(locais?.mercadinhos || []).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
            </select>
          </div>
          <div><button type="submit">Começar conferência</button></div>
        </div>
        <p className="sutil">A quantidade do sistema fica escondida até você terminar a contagem.</p>
      </form>
      <Aviso erro={erro} />
      {locais?.abertas?.length > 0 && (
        <div className="cartao">
          <h3>Em andamento</h3>
          <ul className="lista">
            {locais.abertas.map((c) => (
              <li key={c.id} className="item" data-testid="conferencia-aberta">
                <span><strong>{nomeLocal(c)}</strong> <span className="sutil">· {SITUACOES[c.situacao]} · {dataHora(c.criado_em)} · {c.criado_por_nome}</span></span>
                <button onClick={() => abrir(c.id)}>Continuar</button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {recentes.length > 0 && (
        <div className="cartao">
          <h3>Finalizadas</h3>
          <ul className="lista">
            {recentes.map((c) => (
              <li key={c.id} className="item">
                <span>{nomeLocal(c)} <span className="sutil">· {dataHora(c.finalizada_em)} · {c.finalizada_por_nome}</span></span>
                <button className="secundario" onClick={() => abrir(c.id)}>Ver e trocas</button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  )
}

function Contagem({ dados, recarregar, setErro, setOk }) {
  const c = dados.conferencia
  const [busca, setBusca] = useState('')
  const [produtos, setProdutos] = useState([])
  const [valores, setValores] = useState({})
  const [confirmar, setConfirmar] = useState(false)
  const contados = Object.fromEntries(dados.itens.map((i) => [i.produto_codigo, i]))

  const buscar = useCallback((termo) => {
    const q = termo ? `?busca=${encodeURIComponent(termo)}` : ''
    api(`/conferencias/${c.id}/produtos${q}`).then(setProdutos).catch((e) => setErro(e.message))
  }, [c.id, setErro])
  useEffect(() => { buscar('') }, [buscar])

  async function gravar(p) {
    setErro(''); setOk('')
    const v = valores[p.produto_codigo] ?? ''
    if (v === '') return setErro(`Digite a quantidade contada de ${p.produto_nome}.`)
    try {
      await api(`/conferencias/${c.id}/itens`, { metodo: 'PUT', corpo: { produto_codigo: p.produto_codigo, quantidade_contada: parseInt(v, 10) } })
      setOk(`${p.produto_nome}: ${v} un contadas.`)
      setValores({ ...valores, [p.produto_codigo]: undefined })
      recarregar()
    } catch (err) { setErro(err.message) }
  }

  async function terminar() {
    setErro('')
    try { await api(`/conferencias/${c.id}/terminar-contagem`, { metodo: 'POST' }); setOk('Contagem terminada. Confira as diferenças.'); recarregar() } catch (err) { setErro(err.message) }
  }

  return (
    <>
      <form className="filtros" onSubmit={(e) => { e.preventDefault(); buscar(busca) }}>
        <div>
          <label htmlFor="busca">Buscar produto (nome, código ou código de barras)</label>
          <input id="busca" value={busca} onChange={(e) => setBusca(e.target.value)} />
        </div>
        <div><button type="submit" className="secundario">Buscar</button></div>
      </form>
      <p className="sutil">{dados.itens.length} produto(s) contado(s). Produtos que você não contar ficam fora da conferência.</p>
      <ul className="lista">
        {produtos.map((p) => {
          const feito = contados[p.produto_codigo]
          return (
            <li key={p.produto_codigo} className="cartao" data-testid="produto-contar">
              <div className="item">
                <span><strong>{p.produto_nome}</strong> <span className="sutil">· {p.produto_codigo}{p.codigo_barras ? ` · ${p.codigo_barras}` : ''}</span></span>
                {feito && <span className="etiqueta verde">Contado: {feito.quantidade_contada} un</span>}
              </div>
              <div className="acoes">
                <label className="sr" htmlFor={`q-${p.produto_codigo}`}>Quantidade contada de {p.produto_nome}</label>
                <input id={`q-${p.produto_codigo}`} type="number" min="0" inputMode="numeric" style={{ maxWidth: '7rem' }}
                  value={valores[p.produto_codigo] ?? ''} onChange={(e) => setValores({ ...valores, [p.produto_codigo]: e.target.value })} />
                <button onClick={() => gravar(p)}>{feito ? 'Corrigir' : 'Gravar'}</button>
              </div>
            </li>
          )
        })}
      </ul>
      {produtos.length === 0 && <p className="cartao">Nenhum produto encontrado. Use a busca para achar outro produto do cadastro.</p>}
      <div className="cartao">
        {!confirmar ? (
          <button onClick={() => setConfirmar(true)} disabled={!dados.itens.length}>Terminar contagem</button>
        ) : (
          <>
            <p>Depois de terminar você vê as diferenças e não pode mais recontar nesta conferência.</p>
            <div className="acoes">
              <button onClick={terminar}>Sim, terminar e ver diferenças</button>
              <button className="secundario" onClick={() => setConfirmar(false)}>Voltar</button>
            </div>
          </>
        )}
      </div>
    </>
  )
}

function AtribuirPessoa({ i, pessoas, acao, c }) {
  const atribuidas = (i.atribuicoes || []).reduce((t, a) => t + a.quantidade, 0)
  const resta = i.quantidade_perda - atribuidas
  const [pessoa, setPessoa] = useState('')
  const [qtd, setQtd] = useState(String(resta))
  return (
    <div className="atribuir" data-testid="atribuir-pessoa">
      {(i.atribuicoes || []).map((a) => (
        <div key={a.orcamento_id} className="item">
          <span>{a.quantidade} un com <strong>{a.pessoa_nome || 'pessoa não identificada'}</strong> (furto/pendente)</span>
          <button type="button" className="pequeno secundario" onClick={() => acao(`/conferencias/${c.id}/itens/${i.id}/pessoa/${a.orcamento_id}`, 'DELETE', undefined, 'Atribuição desfeita.')}>Desfazer</button>
        </div>
      ))}
      {resta > 0 && (
        <div className="acoes">
          <label htmlFor={`pes-${i.id}`}>Quem levou?</label>
          <select id={`pes-${i.id}`} value={pessoa} onChange={(e) => setPessoa(e.target.value)}>
            <option value="">Escolha a pessoa</option>
            {pessoas.map((p) => <option key={p.id} value={p.id}>{p.nome || 'Não identificada'}{p.apartamento ? ` · ${p.apartamento}` : ''} · {dataHora(p.criado_em)}</option>)}
          </select>
          <input aria-label="Quantidade da pessoa" type="number" min="1" max={resta} value={qtd} onChange={(e) => setQtd(e.target.value)} style={{ maxWidth: '5rem' }} />
          <button type="button" className="pequeno" disabled={!pessoa}
            onClick={() => acao(`/conferencias/${c.id}/itens/${i.id}/pessoa`, 'POST', { pessoa_id: pessoa, quantidade: parseInt(qtd, 10) }, 'Furto atribuído: vai para o orçamento da pessoa.')}>Atribuir</button>
        </div>
      )}
      {pessoas.length === 0 && <span className="sutil">Cadastre a pessoa em "Pessoas e orçamento" para atribuir o furto.</span>}
    </div>
  )
}

function Revisao({ dados, setDados, setErro, setOk }) {
  const c = dados.conferencia
  const r = dados.resumo
  const faltas = dados.itens.filter((i) => i.diferenca < 0)
  const sobras = dados.itens.filter((i) => i.diferenca > 0)
  const iguais = dados.itens.filter((i) => i.diferenca === 0)
  const semSistema = dados.itens.filter((i) => i.quantidade_sistema == null)
  const faltasAbertas = faltas.filter((i) => i.quantidade_perda > 0)
  const sobrasAbertas = sobras.filter((i) => i.quantidade_sobra > 0)
  const [troca, setTroca] = useState({ falta: '', sobra: '' })
  const [pessoas, setPessoas] = useState([])
  useEffect(() => {
    if (c.local === 'mercadinho') api(`/conferencias/${c.id}/pessoas`).then(setPessoas).catch(() => {})
  }, [c.id, c.local])
  const revisando = c.situacao === 'revisao'

  async function acao(caminho, metodo, corpo, msg) {
    setErro(''); setOk('')
    try { setDados(await api(caminho, { metodo, corpo })); if (msg) setOk(msg) } catch (err) { setErro(err.message) }
  }

  const linha = (i) => (
    <li key={i.id} className={`cartao sep ${i.diferenca < 0 ? 'vencido' : 'alerta'}`} data-testid="divergencia">
      <div className="item">
        <strong>{i.produto_nome}</strong>
        <strong>{sinal(i.diferenca)} un</strong>
      </div>
      <div className="sutil">
        Sistema {i.quantidade_sistema} ({ORIGEM[i.origem_sistema]}) · contado {i.quantidade_contada} · {real(Math.abs(i.valor_diferenca))} pelo custo · contou: {i.contado_por_nome}
      </div>
      {i.quantidade_troca > 0 && <div className="sutil">{i.quantidade_troca} un em troca</div>}
      {i.diferenca < 0 && i.quantidade_perda > 0 && (
        <div className="acoes">
          <label htmlFor={`m-${i.id}`}>Motivo ({i.quantidade_perda} un)</label>
          <select id={`m-${i.id}`} value={i.motivo || ''} disabled={!revisando}
            onChange={(e) => acao(`/conferencias/${c.id}/itens/${i.id}/motivo`, 'PUT', { motivo: e.target.value })}>
            <option value="" disabled>Escolha</option>
            {Object.entries(MOTIVOS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
          </select>
        </div>
      )}
      {i.motivo === 'furto' && c.local === 'mercadinho' && (
        <AtribuirPessoa i={i} pessoas={pessoas} acao={acao} c={c} />
      )}
      {i.diferenca > 0 && i.quantidade_sobra > 0 && <span className="etiqueta destaque">Sobra: {i.quantidade_sobra} un</span>}
    </li>
  )

  return (
    <>
      <div className="cartao nums" data-testid="resumo-conferencia">
        <div className="num"><strong>{r.contados}</strong><span>contados</span></div>
        <div className="num"><strong>{r.com_divergencia}</strong><span>com diferença</span></div>
        <div className="num"><strong>{r.unidades_falta}</strong><span>un faltando ({real(r.valor_falta)})</span></div>
        <div className="num"><strong>{r.unidades_sobra}</strong><span>un sobrando</span></div>
        <div className="num"><strong>{r.unidades_troca}</strong><span>un em troca</span></div>
      </div>
      {c.local === 'mercadinho' && revisando && <p className="sutil">No mercadinho a conferência só registra. Ajuste o estoque no TouchPay.</p>}
      {c.local === 'central' && revisando && <p className="sutil">Ao finalizar, o saldo do estoque central é ajustado pela contagem.</p>}

      {faltas.length > 0 && <h3 className="secao">Faltou</h3>}
      <ul className="lista">{faltas.map(linha)}</ul>
      {sobras.length > 0 && <h3 className="secao">Sobrou</h3>}
      <ul className="lista">{sobras.map(linha)}</ul>

      {(faltas.length > 0 && sobras.length > 0) || dados.trocas.length > 0 ? (
        <div className="cartao" data-testid="trocas">
          <h3>Troca</h3>
          <p className="sutil">Ligue um produto que faltou a outro que sobrou (ex.: pipoca de bacon trocada por pipoca natural). A troca sai das perdas.</p>
          {faltasAbertas.length > 0 && sobrasAbertas.length > 0 && (
            <div className="linha-campos">
              <div>
                <label htmlFor="t-falta">Faltou</label>
                <select id="t-falta" value={troca.falta} onChange={(e) => setTroca({ ...troca, falta: e.target.value })}>
                  <option value="">Escolha</option>
                  {faltasAbertas.map((i) => <option key={i.id} value={i.id}>{i.produto_nome} ({i.quantidade_perda} un)</option>)}
                </select>
              </div>
              <div>
                <label htmlFor="t-sobra">Sobrou</label>
                <select id="t-sobra" value={troca.sobra} onChange={(e) => setTroca({ ...troca, sobra: e.target.value })}>
                  <option value="">Escolha</option>
                  {sobrasAbertas.map((i) => <option key={i.id} value={i.id}>{i.produto_nome} ({i.quantidade_sobra} un)</option>)}
                </select>
              </div>
              <div>
                <button disabled={!troca.falta || !troca.sobra}
                  onClick={() => { acao(`/conferencias/${c.id}/trocas`, 'POST', { falta_item_id: troca.falta, sobra_item_id: troca.sobra }, 'Troca vinculada.'); setTroca({ falta: '', sobra: '' }) }}>
                  Vincular troca
                </button>
              </div>
            </div>
          )}
          <ul className="lista">
            {dados.trocas.map((t) => (
              <li key={t.id} className="sep" data-testid="troca">
                <div className="item">
                  <span>{t.quantidade} un: <strong>{t.falta_produto_nome}</strong> trocado por <strong>{t.sobra_produto_nome}</strong></span>
                  <button className="secundario" onClick={() => acao(`/conferencias/${c.id}/trocas/${t.id}`, 'DELETE', undefined, 'Troca desfeita.')}>Desfazer</button>
                </div>
                <div className="sutil">
                  Faltou {real(t.valor_falta)} · sobrou {real(t.valor_sobra)} · diferença {real(t.diferenca_valor)}
                </div>
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {(iguais.length > 0 || semSistema.length > 0) && (
        <details className="cartao">
          <summary>Sem diferença ({iguais.length}) e sem quantidade no sistema ({semSistema.length})</summary>
          <ul className="mini">
            {iguais.map((i) => <li key={i.id}>{i.produto_nome}: {i.quantidade_contada} un, igual ao sistema</li>)}
            {semSistema.map((i) => <li key={i.id}>{i.produto_nome}: {i.quantidade_contada} un contadas · sem quantidade no sistema</li>)}
          </ul>
        </details>
      )}

      {revisando && (
        <div className="cartao acoes">
          <button onClick={() => acao(`/conferencias/${c.id}/finalizar`, 'POST', undefined, 'Conferência finalizada.')} disabled={r.faltas_sem_motivo > 0}>
            Finalizar conferência
          </button>
          {r.faltas_sem_motivo > 0 && <span className="sutil">Falta marcar o motivo de {r.faltas_sem_motivo} produto(s).</span>}
        </div>
      )}
      {c.situacao === 'finalizada' && (
        <p className="sutil">Finalizada em {dataHora(c.finalizada_em)} por {c.finalizada_por_nome}{c.local === 'central' ? ` · ${c.ajustes_central} ajuste(s) no central` : ''}.</p>
      )}
    </>
  )
}

export default function Conferencia() {
  const [cid, setCid] = useState(null)
  const [dados, setDados] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  const recarregar = useCallback(() => {
    if (cid) api(`/conferencias/${cid}`).then(setDados).catch((e) => setErro(e.message))
  }, [cid])
  useEffect(() => { setDados(null); recarregar() }, [recarregar])

  async function cancelar() {
    setErro('')
    try { await api(`/conferencias/${cid}/cancelar`, { metodo: 'POST' }); setCid(null); setOk('Conferência cancelada.') } catch (err) { setErro(err.message) }
  }

  const c = dados?.conferencia
  return (
    <section>
      <div className="cabecalho">
        <h2>Conferência física{c ? ` · ${nomeLocal(c)}` : ''}</h2>
        {cid && <button className="secundario" onClick={() => { setCid(null); setOk(''); setErro('') }}>Voltar</button>}
      </div>
      {c && <p className="sutil">{SITUACOES[c.situacao]} · aberta em {dataHora(c.criado_em)} por {c.criado_por_nome}</p>}
      <Aviso erro={erro} ok={ok} />
      {!cid && <Inicio abrir={(id) => { setOk(''); setCid(id) }} />}
      {c?.situacao === 'contando' && <Contagem dados={dados} recarregar={recarregar} setErro={setErro} setOk={setOk} />}
      {(c?.situacao === 'revisao' || c?.situacao === 'finalizada') && (
        <Revisao dados={dados} setDados={setDados} setErro={setErro} setOk={setOk} />
      )}
      {c && ['contando', 'revisao'].includes(c.situacao) && (
        <button className="secundario" onClick={cancelar}>Cancelar conferência</button>
      )}
    </section>
  )
}
