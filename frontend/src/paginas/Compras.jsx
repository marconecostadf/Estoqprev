import { useCallback, useEffect, useRef, useState } from 'react'
import { api, token } from '../api'
import Aviso from '../componentes/Aviso'
import { useAuth } from '../auth'
import { dataHora, real } from '../formatos'
import CampoBusca from '../componentes/CampoBusca'

const ESTADOS = {
  a_comprar: ['A comprar', 'cinza'],
  nao_encontrado: ['Não encontrado', 'vermelho'],
  indo_buscar: ['Indo buscar', 'destaque'],
  comprado: ['Comprado', 'verde'],
  nao_comprar: ['Não comprar', 'cinza'],
}
const ORDEM = { a_comprar: 0, nao_encontrado: 1, indo_buscar: 2, comprado: 3, nao_comprar: 4 }
const EM_ABERTO = ['a_comprar', 'nao_encontrado', 'indo_buscar']

function endereçoTempoReal() {
  const base = import.meta.env.VITE_API_URL || window.location.origin
  return `${base.replace(/^http/, 'ws')}/api/ws/compras?token=${encodeURIComponent(token.ler() || '')}`
}

const SEM_CATEGORIA = 'Sem categoria'
// mesma chave do backend: ignora maiúsculas, acentos e espaços extras ("congelados" = "Congelados")
const chaveCategoria = (c) => String(c || '').replace(/\s+/g, ' ').trim().normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

function ordenar(itens) {
  return [...itens].sort((a, b) => (ORDEM[a.situacao] - ORDEM[b.situacao]) || (a.produto_nome || '').localeCompare(b.produto_nome || ''))
}

function paraMercadinhos(i) {
  return i.destino === 'central' ? 0 : (i.destinos || []).reduce((n, d) => n + d.quantidade, 0)
}

// Conexão ao vivo: quem estiver com a lista aberta vê na hora o que os outros marcaram.
function useTempoReal(aoReceber) {
  const [conectado, setConectado] = useState(false)
  const ref = useRef(aoReceber)
  ref.current = aoReceber
  useEffect(() => {
    if (typeof WebSocket === 'undefined') return undefined
    let ws, tentativa, fechado = false
    const abrir = () => {
      ws = new WebSocket(endereçoTempoReal())
      ws.onopen = () => setConectado(true)
      ws.onmessage = (ev) => { try { ref.current(JSON.parse(ev.data)) } catch { /* ignora */ } }
      ws.onclose = () => { setConectado(false); if (!fechado) tentativa = setTimeout(abrir, 3000) }
    }
    abrir()
    return () => { fechado = true; clearTimeout(tentativa); ws && ws.close() }
  }, [])
  return conectado
}

// Peguei: a quantidade é livre. O que passar do pedido vai para onde o operador escolher: um mercadinho ou o
// estoque central (que confere e digita a validade na tela Recebimento estoque central).
function FormComprado({ item, aoConfirmar, aoCancelar, ocupado, mercadinhosAtivos }) {
  const [qtd, setQtd] = useState(String(item.quantidade))
  const [valor, setValor] = useState('')
  const [destino, setDestino] = useState('')
  const paraCentral = item.destino === 'central'
  const excedente = paraCentral ? 0 : Math.max(0, (parseInt(qtd, 10) || 0) - paraMercadinhos(item))
  const id = item.id
  function enviar(e) {
    e.preventDefault()
    aoConfirmar({
      quantidade_comprada: parseInt(qtd, 10) || undefined,
      valor_real_unitario: valor ? parseFloat(valor.replace(',', '.')) : undefined,
      destino_excedente: excedente > 0 ? destino : undefined,
    })
  }
  return (
    <form className="form-comprado" onSubmit={enviar}>
      <div className="linha-campos">
        <div>
          <label htmlFor={`qtd-${id}`}>Quantidade comprada</label>
          <input id={`qtd-${id}`} type="text" inputMode="numeric" value={qtd} onFocus={(e) => e.target.select()}
            onChange={(e) => setQtd(e.target.value.replace(/\D/g, ''))} required />
        </div>
        <div>
          <label htmlFor={`valor-${id}`}>Valor pago por unidade (R$)</label>
          <input id={`valor-${id}`} inputMode="decimal" placeholder={item.preco_compra ? `previsto ${real(item.preco_compra)}` : 'obrigatório'}
            value={valor} onChange={(e) => setValor(e.target.value)} />
        </div>
      </div>
      {paraCentral && <p className="sutil">Vai para o Recebimento estoque central, onde se confere e digita a validade.</p>}
      {excedente > 0 && (
        <div className="excedente" data-testid="excedente">
          <p><strong>Você comprou {excedente} un a mais que o pedido.</strong> Para onde vão?</p>
          <label htmlFor={`destino-${id}`}>Destino da quantidade a mais</label>
          <select id={`destino-${id}`} value={destino} onChange={(e) => setDestino(e.target.value)} required>
            <option value="">Escolha…</option>
            <option value="central">Estoque central (vai para o Recebimento estoque central)</option>
            {(mercadinhosAtivos || []).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
          </select>
        </div>
      )}
      <div className="acoes">
        <button type="submit" disabled={ocupado}>Confirmar comprado</button>
        <button type="button" className="secundario" onClick={aoCancelar}>Cancelar</button>
      </div>
    </form>
  )
}

function Item({ item, executar, ocupado, mercadinho, categoriaDoItem, mercadinhosAtivos, avisar }) {
  const { usuario } = useAuth() || {}
  const [comprando, setComprando] = useState(false)
  const [ajustando, setAjustando] = useState(false)
  const [novaQtd, setNovaQtd] = useState(String(item.quantidade))
  // com um mercadinho escolhido no filtro, o item mostra só a parte dele
  const doFiltro = mercadinho && mercadinho !== 'central' ? (item.destinos || []).find((d) => d.mercadinho_id === mercadinho) : null
  const destinosVisiveis = doFiltro ? [doFiltro] : (item.destinos || [])
  const [rotulo, classe] = ESTADOS[item.situacao] || ['', 'cinza']
  const vouBuscar = () => executar(`/compras/itens/${item.id}/avancar`, { de: item.situacao })
  const comprar = (corpo) => executar(`/compras/itens/${item.id}/comprado`,
    { ...corpo, de: item.situacao, ...(doFiltro && item.destinos.length > 1 ? { mercadinho_id: doFiltro.mercadinho_id } : {}) })
  const naoEncontrado = () => executar(`/compras/itens/${item.id}/nao-encontrado`, { de: item.situacao })
  const naoComprar = () => executar(`/compras/itens/${item.id}/nao-comprar`, { de: item.situacao })
  // outro operador está indo buscar: o Peguei avisa e não abre
  const outroIndo = item.situacao === 'indo_buscar' && item.indo_buscar_por_id && usuario?.id && item.indo_buscar_por_id !== usuario.id
  const peguei = () => (outroIndo ? avisar(`Outro operador (${item.indo_buscar_por_nome}) está indo buscar este produto.`) : setComprando(true))
  const aberto = EM_ABERTO.includes(item.situacao)
  return (
    <li className={`cartao item-compra estado-${item.situacao}`} data-testid="item-compra">
      <div className="item">
        <strong>{item.produto_nome}</strong>
        <strong className="qtd" data-testid="qtd-item">{doFiltro ? doFiltro.quantidade : item.quantidade} un</strong>
      </div>
      {item.codigo_barras && <div className="sutil cod-barras" data-testid="cod-barras">Cód. barras {item.codigo_barras}</div>}
      <div className="categoria-item"><span className="etiqueta categoria" data-testid="categoria-item">{categoriaDoItem || SEM_CATEGORIA}</span></div>
      <div className="precos-item">
        <span className="preco-compra" data-testid="preco-compra">Compra prevista {real(item.preco_compra)}</span>
        {item.preco_venda ? <span className="sutil">Venda {real(item.preco_venda)}</span> : null}
      </div>
      <div className="destinos">
        {item.fora_da_lista && <span className="etiqueta destaque" data-testid="etiqueta-fora-lista">Fora da lista</span>}
        {item.destino === 'central'
          ? <span className="etiqueta destaque">Direto para o estoque central</span>
          : destinosVisiveis.map((d) => (
            <span key={d.mercadinho_id} className={`etiqueta ${d.mercadinho_id === mercadinho ? 'destaque' : 'cinza'}`}>{d.mercadinho_nome}{d.prioritario ? ' ★' : ''}: {d.quantidade}{d.quebra ? ` (${d.quebra} de quebra${d.quebra_ocorrencia ? `, ${d.quebra_ocorrencia} das ocorrências` : ''})` : ''}</span>
          ))}
      </div>
      <div className="estado">
        <span className={`etiqueta ${classe}`}>{rotulo}</span>
        {item.situacao === 'indo_buscar' && <span> por <strong>{item.indo_buscar_por_nome}</strong></span>}
        {item.situacao === 'nao_encontrado' && (
          <span> por <strong>{item.nao_encontrado_por_nome}</strong>{item.nao_encontrado_em ? ` em ${dataHora(item.nao_encontrado_em)}` : ''} · tente em outro mercado</span>
        )}
        {item.situacao === 'comprado' && (
          <span> por <strong>{item.comprado_por_nome}</strong> · {item.quantidade_comprada} un a {real(item.custo_real_unitario)}
            {item.excedente_central > 0 ? ` · ${item.excedente_central} un para o central` : ''}
            {item.excedente_mercadinho > 0 ? ` · ${item.excedente_mercadinho} un a mais para ${item.excedente_mercadinho_nome}` : ''}</span>
        )}
        {item.situacao === 'nao_comprar' && <span> por <strong>{item.nao_comprar_por_nome}</strong>{item.nao_comprar_em ? ` em ${dataHora(item.nao_comprar_em)}` : ''}</span>}
      </div>

      {comprando && aberto ? (
        <FormComprado item={doFiltro ? { ...item, quantidade: doFiltro.quantidade, destinos: [doFiltro] } : item} ocupado={ocupado} mercadinhosAtivos={mercadinhosAtivos} aoCancelar={() => setComprando(false)}
          aoConfirmar={async (corpo) => { if (await comprar(corpo)) setComprando(false) }} />
      ) : ajustando ? (
        <form className="acoes nao-imprimir" onSubmit={async (e) => {
          e.preventDefault()
          if (await executar(`/compras/itens/${item.id}/quantidade`, { quantidade: parseInt(novaQtd, 10) }, 'PUT')) setAjustando(false)
        }}>
          <label htmlFor={`ajuste-${item.id}`}>Nova quantidade</label>
          <input id={`ajuste-${item.id}`} type="number" min="1" value={novaQtd} onChange={(e) => setNovaQtd(e.target.value)} />
          <button type="submit" disabled={ocupado}>Salvar</button>
          <button type="button" className="secundario" onClick={() => setAjustando(false)}>Cancelar</button>
        </form>
      ) : (
        <div className="acoes nao-imprimir">
          {item.situacao !== 'indo_buscar' && aberto && <button disabled={ocupado} onClick={vouBuscar}>Vou buscar</button>}
          {aberto && <button disabled={ocupado} onClick={peguei}>Peguei</button>}
          {item.situacao !== 'nao_encontrado' && aberto && (
            <button className="nao-achou" disabled={ocupado} onClick={naoEncontrado}>Não encontrado</button>
          )}
          {aberto && <button className="secundario" disabled={ocupado} onClick={naoComprar}>Não comprar</button>}
          {item.situacao !== 'a_comprar' && (
            <button className="secundario" disabled={ocupado} onClick={() => executar(`/compras/itens/${item.id}/voltar`)}>Voltar</button>
          )}
          {aberto && (
            <button className="secundario" onClick={() => { setNovaQtd(String(item.quantidade)); setAjustando(true) }}>Ajustar quantidade</button>
          )}
        </div>
      )}
    </li>
  )
}

// Abastecimento do estoque central: pesquisa o produto, digita a quantidade comprada e o valor pago.
// A compra vai para o Recebimento estoque central (confere e digita a validade).
function Abastecimento({ aoRegistrar, aoErrar }) {
  const [busca, setBusca] = useState('')
  const [achados, setAchados] = useState(null)
  const [escolhido, setEscolhido] = useState(null)
  const [qtd, setQtd] = useState('')
  const [valor, setValor] = useState('')
  const [feitos, setFeitos] = useState([])

  async function pesquisar(e) {
    e.preventDefault()
    if (!busca.trim()) return
    try { setAchados(await api(`/compras/produtos?busca=${encodeURIComponent(busca.trim())}`)) } catch (err) { aoErrar(err.message) }
  }
  async function registrar(e) {
    e.preventDefault()
    try {
      const r = await api('/compras/abastecimento', { metodo: 'POST', corpo: {
        produto_codigo: escolhido.codigo, quantidade: parseInt(qtd, 10), valor_unitario: parseFloat(valor.replace(',', '.')) } })
      aoRegistrar(r)
      setFeitos((l) => [...l, `${r.produto_nome}: ${r.quantidade} un a ${real(r.custo_unitario)}`])
      setEscolhido(null); setQtd(''); setValor(''); setBusca(''); setAchados(null)
    } catch (err) { aoErrar(err.message) }
  }
  return (
    <section className="cartao nao-imprimir" aria-label="Abastecimento do estoque central">
      <h3>Abastecimento do estoque central</h3>
      <p className="sutil">Pesquise o produto, informe a quantidade comprada e o valor pago. A compra vai para o Recebimento estoque central, onde se confere e digita a validade.</p>
      {!escolhido && (
        <form className="linha-campos" onSubmit={pesquisar}>
          <div>
            <label htmlFor="abast-busca">Produto</label>
            <CampoBusca id="abast-busca" placeholder="Nome, código ou código de barras" value={busca} onChange={(e) => setBusca(e.target.value)} aoLimpar={() => { setBusca(''); setAchados(null) }} />
          </div>
          <div><button type="submit" className="secundario">Pesquisar</button></div>
        </form>
      )}
      {!escolhido && achados && (achados.length === 0
        ? <p className="sutil">Nenhum produto encontrado.</p>
        : (
          <ul className="lista" data-testid="achados">
            {achados.map((p) => (
              <li key={p.codigo} className="item">
                <span><strong>{p.nome}</strong>{p.codigo_barras && <span className="sutil"> · {p.codigo_barras}</span>}</span>
                <button type="button" onClick={() => setEscolhido(p)}>Escolher</button>
              </li>
            ))}
          </ul>
        ))}
      {escolhido && (
        <form onSubmit={registrar}>
          <p><strong>{escolhido.nome}</strong>{escolhido.codigo_barras && <span className="sutil"> · {escolhido.codigo_barras}</span>}</p>
          <div className="linha-campos">
            <div>
              <label htmlFor="abast-qtd">Quantidade comprada</label>
              <input id="abast-qtd" type="text" inputMode="numeric" autoFocus value={qtd} onChange={(e) => setQtd(e.target.value.replace(/\D/g, ''))} required />
            </div>
            <div>
              <label htmlFor="abast-valor">Valor pago por unidade (R$)</label>
              <input id="abast-valor" inputMode="decimal" value={valor} onChange={(e) => setValor(e.target.value)} required />
            </div>
          </div>
          <div className="acoes">
            <button type="submit">Registrar compra</button>
            <button type="button" className="secundario" onClick={() => setEscolhido(null)}>Trocar produto</button>
          </div>
        </form>
      )}
      {feitos.length > 0 && <p className="sutil" data-testid="abastecidos">Registrados agora: {feitos.join(' · ')}</p>}
    </section>
  )
}

// Fora da lista (13/12/2026): compra de produto que não está na lista. Pesquisa dinâmica no cadastro de produtos,
// quantidade, valor pago e um ou mais destinos. Com mais de um destino, digita a quantidade de cada um: a soma tem
// de ser igual à quantidade comprada (maior é criticado; menor mostra quanto falta distribuir).
export function ForaDaLista({ mercadinhosAtivos, aoRegistrar, aoFechar }) {
  const [busca, setBusca] = useState('')
  const [achados, setAchados] = useState([])
  const [nada, setNada] = useState(false)
  const [produto, setProduto] = useState(null)
  const [qtd, setQtd] = useState('')
  const [valor, setValor] = useState('')
  const [marcados, setMarcados] = useState([]) // ids dos destinos na ordem em que foram marcados
  const [partes, setPartes] = useState({})
  const [erro, setErro] = useState('')
  const [enviando, setEnviando] = useState(false)

  // pesquisa dinâmica: procura a cada letra digitada
  useEffect(() => {
    const termo = busca.trim()
    setNada(false)
    if (!termo || produto) { setAchados([]); return undefined }
    let valido = true
    const t = setTimeout(async () => {
      try {
        const r = await api(`/compras/produtos?busca=${encodeURIComponent(termo)}`)
        if (!valido) return
        setAchados(r); setNada(r.length === 0)
      } catch (e) { if (valido) setErro(e.message) }
    }, 250)
    return () => { valido = false; clearTimeout(t) }
  }, [busca, produto])

  const opcoes = [...(mercadinhosAtivos || []).map((m) => ({ id: m.id, nome: m.nome })), { id: 'central', nome: 'Estoque central' }]
  const nomeDe = (id) => opcoes.find((o) => o.id === id)?.nome || id
  const total = parseInt(qtd, 10) || 0
  const varios = marcados.length > 1
  const soma = marcados.reduce((n, id) => n + (parseInt(partes[id], 10) || 0), 0)
  const falta = total - soma
  let critica = ''
  if (varios && total > 0) {
    if (soma > total) critica = `A soma dos destinos (${soma} un) não pode ser maior que a quantidade comprada (${total} un).`
    else if (marcados.some((id) => !(parseInt(partes[id], 10) > 0))) critica = 'Informe a quantidade de cada destino marcado.'
    else if (falta > 0) critica = `Faltam ${falta} un para distribuir.`
  }
  const valorNum = parseFloat(String(valor).replace(',', '.'))
  const pronto = produto && total > 0 && valorNum > 0 && marcados.length > 0 && !critica

  function marcar(id) {
    setMarcados((l) => (l.includes(id) ? l.filter((x) => x !== id) : [...l, id]))
  }

  async function registrar(e) {
    e.preventDefault()
    if (!pronto) return
    setErro(''); setEnviando(true)
    try {
      const r = await api('/compras/fora-da-lista', { metodo: 'POST', corpo: {
        produto_codigo: produto.codigo, quantidade: total, valor_unitario: valorNum,
        destinos: marcados.map((id) => (varios ? { destino: id, quantidade: parseInt(partes[id], 10) } : { destino: id })) } })
      aoRegistrar(r, marcados.map((id) => `${nomeDe(id)}: ${varios ? parseInt(partes[id], 10) : total}`).join(' · '))
    } catch (err) { setErro(err.message) } finally { setEnviando(false) }
  }

  return (
    <section className="cartao fora-da-lista nao-imprimir" aria-label="Comprar fora da lista">
      <div className="item">
        <h3>Fora da lista</h3>
        <button type="button" className="secundario" onClick={aoFechar}>Fechar</button>
      </div>
      <p className="sutil">Para comprar um produto que não está na lista. Pesquise o produto, informe a quantidade, o valor pago e para onde vai.</p>
      <Aviso erro={erro} />
      {!produto && (
        <div className="com-janela" style={{ maxWidth: 420, width: '100%' }}>
          <label htmlFor="fora-busca">Produto</label>
          <CampoBusca id="fora-busca" autoFocus autoComplete="off" placeholder="Digite o nome, código ou código de barras" value={busca}
            onChange={(e) => setBusca(e.target.value)} aoLimpar={() => { setBusca(''); setAchados([]) }} />
          {achados.length > 0 && (
            <ul className="janela-pesquisa" role="listbox" aria-label="Produtos encontrados">
              {achados.map((p) => (
                <li key={p.codigo} role="option" aria-selected="false">
                  <button type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => { setProduto(p); setAchados([]) }}>
                    <strong>{p.nome}</strong>{p.codigo_barras ? <span className="sutil"> · {p.codigo_barras}</span> : null}
                  </button>
                </li>
              ))}
            </ul>
          )}
          {nada && <p className="sutil">Nenhum produto encontrado no cadastro.</p>}
        </div>
      )}
      {produto && (
        <form onSubmit={registrar}>
          <p><strong data-testid="fora-produto">{produto.nome}</strong>{produto.codigo_barras && <span className="sutil"> · {produto.codigo_barras}</span>}
            {' '}<button type="button" className="link" onClick={() => { setProduto(null); setBusca('') }}>trocar produto</button></p>
          <div className="linha-campos">
            <div>
              <label htmlFor="fora-qtd">Quantidade comprada</label>
              <input id="fora-qtd" type="text" inputMode="numeric" value={qtd} onChange={(e) => setQtd(e.target.value.replace(/\D/g, ''))} required />
            </div>
            <div>
              <label htmlFor="fora-valor">Valor de compra por unidade (R$)</label>
              <input id="fora-valor" inputMode="decimal" value={valor} onChange={(e) => setValor(e.target.value)} required />
            </div>
          </div>
          <fieldset className="destinos-fora">
            <legend>Destino (pode marcar mais de um)</legend>
            {opcoes.map((o) => (
              <div key={o.id} className="destino-fora">
                <label className="linha"><input type="checkbox" checked={marcados.includes(o.id)} onChange={() => marcar(o.id)} /> {o.nome}</label>
                {varios && marcados.includes(o.id) && (
                  <input aria-label={`Quantidade para ${o.nome}`} inputMode="numeric" className="qtd-destino" value={partes[o.id] || ''}
                    onChange={(e) => setPartes((x) => ({ ...x, [o.id]: e.target.value.replace(/\D/g, '') }))} />
                )}
              </div>
            ))}
          </fieldset>
          {marcados.length === 1 && total > 0 && <p className="sutil">As {total} un vão para {nomeDe(marcados[0])}.</p>}
          {varios && total > 0 && <p className="sutil" data-testid="fora-soma">Distribuído {soma} de {total} un.</p>}
          {critica && <p className="vermelho-texto" role="alert" data-testid="fora-critica">{critica}</p>}
          {marcados.includes('central') && <p className="sutil">O que vai para o estoque central passa pelo Recebimento estoque central (confere e digita a validade).</p>}
          <div className="acoes">
            <button type="submit" disabled={!pronto || enviando}>Registrar compra</button>
          </div>
        </form>
      )}
    </section>
  )
}

// Só o administrador (13/12/2026): finaliza a compra de outro operador que não finalizou, com justificativa.
function FinalizarDeOutros({ abertas, aoFinalizar, ocupado }) {
  const [escolhido, setEscolhido] = useState(null)
  const [justificativa, setJustificativa] = useState('')
  if (!abertas?.length) return null
  return (
    <div className="cartao finalizar-outros nao-imprimir" data-testid="finalizar-outros">
      <p className="sutil"><strong>Compras de outros operadores sem finalizar</strong></p>
      <ul className="lista-simples">
        {abertas.map((a) => (
          <li key={a.operador_id}>
            <strong>{a.operador_nome}</strong>: {a.comprados} {a.comprados === 1 ? 'produto comprado' : 'produtos comprados'}
            {a.abastecimentos > 0 && ` e ${a.abastecimentos} abastecimento${a.abastecimentos > 1 ? 's' : ''} do central`}
            {escolhido !== a.operador_id && (
              <> {' '}<button className="secundario" disabled={ocupado} onClick={() => { setEscolhido(a.operador_id); setJustificativa('') }}>Finalizar compra de {a.operador_nome}</button></>
            )}
            {escolhido === a.operador_id && (
              <form className="justificar" role="dialog" aria-label="Justificar finalização" onSubmit={async (e) => {
                e.preventDefault()
                if (await aoFinalizar(a, justificativa.trim())) setEscolhido(null)
              }}>
                <label htmlFor={`just-${a.operador_id}`}>Justificativa (obrigatória)</label>
                <textarea id={`just-${a.operador_id}`} rows={2} value={justificativa} onChange={(e) => setJustificativa(e.target.value)}
                  placeholder="Ex.: o operador saiu sem finalizar" required />
                <div className="acoes">
                  <button type="submit" disabled={ocupado || justificativa.trim().length < 5}>Finalizar compra de {a.operador_nome}</button>
                  <button type="button" className="secundario" onClick={() => setEscolhido(null)}>Cancelar</button>
                </div>
              </form>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

// mesma conta do backend: venda = compra / percentual de custo, arredondado ao centavo
export function vendaPeloPercentual(compra, percentual) {
  if (!compra || !percentual) return null
  return Math.round((compra * 100 / percentual) * 100 + 1e-9) / 100
}
const numero = (t) => { const v = parseFloat(String(t).replace(',', '.')); return Number.isFinite(v) && v > 0 ? v : null }

// Produtos comprados acima da compra prevista: o preço é acertado no outro sistema e aqui só se marca.
// 08/12/2026: já mostra o preço de venda calculado pelo preço de compra; editar a compra recalcula a venda.
function AcertoPreco({ a, aoAcertar, ocupado }) {
  const [compra, setCompra] = useState(String(a.valor_pago).replace('.', ','))
  const valorCompra = numero(compra)
  const venda = vendaPeloPercentual(valorCompra, a.percentual_custo)
  return (
    <li className="cartao item-compra" data-testid="item-acertar-preco">
      <div className="item">
        <strong>{a.produto_nome}</strong>
        <button disabled={ocupado || !valorCompra} onClick={() => aoAcertar(a, valorCompra)}>Acertar preço</button>
      </div>
      {a.codigo_barras && <div className="sutil cod-barras">Cód. barras {a.codigo_barras}</div>}
      {a.categoria && <div className="categoria-item"><span className="etiqueta categoria">{a.categoria}</span></div>}
      <div className="precos-item">
        <span className="preco-compra">Previsto {real(a.preco_previsto)}</span>
        <span className="vermelho-texto"><strong>Pago {real(a.valor_pago)}</strong></span>
      </div>
      <div className="campos-acerto-preco">
        <div>
          <label htmlFor={`acerto-compra-${a.id}`}>Preço de compra (R$)</label>
          <input id={`acerto-compra-${a.id}`} inputMode="decimal" value={compra} onChange={(e) => setCompra(e.target.value)} />
        </div>
        <div>
          <span className="rotulo">Preço de venda</span>
          <strong className="preco-venda-calculado" data-testid="venda-calculada">{venda ? real(venda) : '—'}</strong>
        </div>
      </div>
      {a.percentual_custo && <div className="sutil">Venda = compra ÷ {String(a.percentual_custo).replace('.', ',')}% (percentual de custo dos Parâmetros)</div>}
      <div className="sutil">{a.quantidade} un · comprado por {a.comprado_por_nome} em {dataHora(a.criado_em)}{a.origem === 'abastecimento' ? ' · abastecimento do central' : ''}</div>
    </li>
  )
}

function AcertarPreco({ itens, aoAcertar, ocupado }) {
  if (!itens.length) return <p className="sutil">Nenhum produto comprado acima do preço previsto.</p>
  return (
    <ul className="lista" aria-label="Acertar preço">
      {itens.map((a) => <AcertoPreco key={a.id} a={a} aoAcertar={aoAcertar} ocupado={ocupado} />)}
    </ul>
  )
}

// Histórico de compras finalizadas (08/12/2026): o que cada operador comprou, para onde foi e os abastecimentos.
function HistoricoCompras() {
  const [compras, setCompras] = useState(null)
  const [erro, setErro] = useState('')
  useEffect(() => { api('/compras/historico').then(setCompras).catch((e) => setErro(e.message)) }, [])
  if (erro) return <p className="vermelho-texto">{erro}</p>
  if (!compras) return <p className="sutil">Carregando…</p>
  if (!compras.length) return <p className="sutil">Nenhuma compra finalizada nos últimos 90 dias.</p>
  return (
    <>
    <p className="sutil">O histórico guarda as compras dos últimos 90 dias. As mais antigas são apagadas automaticamente.</p>
    <ul className="lista" aria-label="Histórico de compras">
      {compras.map((c) => (
        <li key={c.id} className="cartao" data-testid="compra-finalizada">
          <details>
            <summary>
              <strong>{dataHora(c.finalizada_em)}</strong> · {c.operador_nome}
              {c.finalizada_por_nome && <span className="etiqueta cinza"> finalizada por {c.finalizada_por_nome}</span>} · {c.itens.length} {c.itens.length === 1 ? 'produto' : 'produtos'}
              {c.abastecimentos?.length > 0 && ` · ${c.abastecimentos.length} abastecimento${c.abastecimentos.length > 1 ? 's' : ''}`} · {real(c.total)}
            </summary>
            {c.justificativa && <p className="sutil" data-testid="justificativa">Finalizada por {c.finalizada_por_nome} no lugar de {c.operador_nome}. Justificativa: {c.justificativa}</p>}
            {c.itens.length > 0 && (
              <ul className="lista-simples">
                {c.itens.map((i) => (
                  <li key={i.item_compra_id}>
                    <strong>{i.produto_nome}</strong>{i.fora_da_lista ? ' (fora da lista)' : ''}: {i.quantidade_comprada} un a {real(i.custo_unitario)}
                    <div className="sutil">{[...i.entregas.map((e) => `${e.mercadinho_nome}: ${e.quantidade}`),
                      ...(i.estoque_central ? [`Estoque central: ${i.estoque_central}`] : [])].join(' · ')}</div>
                  </li>
                ))}
              </ul>
            )}
            {c.abastecimentos?.length > 0 && (
              <>
                <div className="sutil"><strong>Abastecimento do estoque central</strong></div>
                <ul className="lista-simples">
                  {c.abastecimentos.map((a) => <li key={a.recebimento_id}><strong>{a.produto_nome}</strong>: {a.quantidade} un a {real(a.custo_unitario)}</li>)}
                </ul>
              </>
            )}
          </details>
        </li>
      ))}
    </ul>
    </>
  )
}

export default function Compras() {
  const [geracao, setGeracao] = useState(null)
  const [itens, setItens] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [filtro, setFiltro] = useState('todos')
  const [mercadinho, setMercadinho] = useState('')
  const [categoria, setCategoria] = useState('')
  const [baseCategorias, setBaseCategorias] = useState([])
  const [minha, setMinha] = useState(null) // o que o operador comprou e quem mais está comprando
  const [confirmarFim, setConfirmarFim] = useState(false)
  const [mercadinhosAtivos, setMercadinhosAtivos] = useState([])
  const [acertos, setAcertos] = useState([])
  const [confirmarTransferir, setConfirmarTransferir] = useState(false)
  const [bloqueioTransferir, setBloqueioTransferir] = useState('')
  const [foraAberto, setForaAberto] = useState(false)
  const [abertas, setAbertas] = useState([]) // compras de outros operadores sem finalizar (só administrador)
  const { usuario } = useAuth() || {}
  const ehAdmin = usuario?.perfil_id === 'administrador'

  const carregar = useCallback(() => api('/compras/lista').then((r) => {
    setGeracao(r.geracao); setItens(ordenar(r.itens)); setBaseCategorias(r.categorias || [])
  })
    .catch((e) => setErro(e.message)), [])
  useEffect(() => { carregar() }, [carregar])
  const carregarMinha = useCallback(() => api('/compras/minha-compra').then(setMinha).catch(() => {}), [])
  useEffect(() => { carregarMinha() }, [carregarMinha])
  useEffect(() => { api('/compras/mercadinhos').then(setMercadinhosAtivos).catch(() => {}) }, [])
  const carregarAcertos = useCallback(() => api('/compras/acertar-preco').then(setAcertos).catch(() => {}), [])
  useEffect(() => { carregarAcertos() }, [carregarAcertos])
  const carregarAbertas = useCallback(() => (ehAdmin ? api('/compras/compras-abertas').then(setAbertas).catch(() => {}) : Promise.resolve()), [ehAdmin])
  useEffect(() => { carregarAbertas() }, [carregarAbertas])

  async function finalizarDeOutro(a, justificativa) {
    setErro(''); setOk(''); setOcupado(true)
    try {
      const r = await api('/compras/finalizar-outro', { metodo: 'POST', corpo: { operador_id: a.operador_id, justificativa } })
      setOk(`Compra de ${a.operador_nome} finalizada. ${r.itens.length} ${r.itens.length === 1 ? 'produto foi' : 'produtos foram'} para o Histórico, com a justificativa.`)
      carregar(); carregarAbertas()
      return true
    } catch (e) { setErro(e.message); carregarAbertas(); return false } finally { setOcupado(false) }
  }

  async function acertarPreco(a, precoCompra) {
    setErro(''); setOk(''); setOcupado(true)
    try {
      const r = await api(`/compras/acertar-preco/${a.id}`, { metodo: 'POST', corpo: { preco_compra: precoCompra } })
      setOk(`${a.produto_nome}: preço acertado. Compra ${real(r.preco_compra_acertado ?? precoCompra)} · venda ${real(r.preco_venda_acertado ?? vendaPeloPercentual(precoCompra, a.percentual_custo))}.`)
      carregarAcertos()
    } catch (e) { setErro(e.message); carregarAcertos() } finally { setOcupado(false) }
  }

  // antes de finalizar: atualiza o que o operador comprou e se outro operador ainda está comprando
  async function pedirFim() {
    setErro(''); setOk(''); setOcupado(true)
    try {
      setMinha(await api('/compras/minha-compra'))
      setConfirmarFim(true)
    } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }

  // aba Não encontrados: devolve todos para "A comprar" (só com a aba "A comprar" vazia, na lista inteira)
  async function transferirNaoEncontrados() {
    setErro(''); setOk(''); setBloqueioTransferir(''); setOcupado(true)
    try {
      const r = await api('/compras/nao-encontrados/transferir', { metodo: 'POST' })
      r.itens.forEach(atualizarItem)
      setOk(`${r.transferidos} ${r.transferidos === 1 ? 'item transferido' : 'itens transferidos'} para "A comprar".`)
    } catch (e) {
      if (e.status === 422) setBloqueioTransferir(e.message)
      else setErro(e.message)
      carregar()
    } finally { setOcupado(false); setConfirmarTransferir(false) }
  }

  function irParaAComprar() {
    setMercadinho(''); setCategoria(''); setFiltro('a_comprar'); setBloqueioTransferir('')
  }

  async function finalizarCompra() {
    setErro(''); setOk(''); setOcupado(true)
    try {
      const outros = (minha?.outros_operadores || []).length > 0
      const r = await api('/compras/finalizar', { metodo: 'POST', corpo: { outros_cientes: outros } })
      const n = r.itens.length
      setOk(`Sua compra foi finalizada em ${dataHora(r.finalizada_em)}. ${n} ${n === 1 ? 'produto comprado foi' : 'produtos comprados foram'} para o Histórico. Na lista ficam só os não comprados.`)
      setConfirmarFim(false)
      carregar()
      carregarMinha()
    } catch (e) {
      setErro(e.message)
      if (e.status === 409) carregarMinha() // outro operador entrou na compra enquanto isso
    } finally { setOcupado(false) }
  }

  const atualizarItem = useCallback((item) => setItens((lista) => {
    if (!lista) return lista
    const outros = lista.filter((i) => i.id !== item.id)
    return ordenar(item.ativa === false ? outros : [...outros, item])
  }), [])
  const aoVivo = useTempoReal((msg) => { if (msg.tipo === 'item') atualizarItem(msg.item) })

  async function executar(caminho, corpo, metodo = 'POST') {
    setErro(''); setOk(''); setOcupado(true)
    try {
      const item = await api(caminho, { metodo, corpo })
      atualizarItem(item)
      if (caminho.endsWith('/comprado') || caminho.endsWith('/avancar') || caminho.endsWith('/voltar')) { carregarAcertos(); carregarMinha(); carregarAbertas() }
      return true
    } catch (e) {
      setErro(e.message)
      if (e.status === 409 || e.status === 404) carregar()
      return false
    } finally { setOcupado(false) }
  }

  // mercadinhos que aparecem nos destinos da lista (para o filtro)
  const mercadinhos = [...new Map((itens || []).flatMap((i) => (i.destinos || []))
    .map((d) => [d.mercadinho_id, d.mercadinho_nome])).entries()].sort((a, b) => (a[1] || '').localeCompare(b[1] || ''))
  const temCentral = (itens || []).some((i) => i.destino === 'central')
  const doMercadinho = (i) => !mercadinho || (mercadinho === 'central' ? i.destino === 'central'
    : (i.destinos || []).some((d) => d.mercadinho_id === mercadinho))
  // base de categorias montada a partir dos produtos; o item mostra a categoria com o nome da base
  const nomePorChave = new Map(baseCategorias.map((c) => [chaveCategoria(c.nome), c.nome]))
  const categoriaDe = (i) => (chaveCategoria(i.categoria) ? nomePorChave.get(chaveCategoria(i.categoria)) || i.categoria.trim() : SEM_CATEGORIA)
  const doMercadinhoLista = (itens || []).filter(doMercadinho)
  const porCategoria = doMercadinhoLista.reduce((m, i) => m.set(categoriaDe(i), (m.get(categoriaDe(i)) || 0) + 1), new Map())
  const categorias = [...new Set([...baseCategorias.map((c) => c.nome), ...porCategoria.keys()])]
    .sort((a, b) => (a === SEM_CATEGORIA) - (b === SEM_CATEGORIA) || a.localeCompare(b))
  const daCategoria = (i) => !categoria || categoriaDe(i) === categoria
  const daLista = doMercadinhoLista.filter(daCategoria)
  // com uma categoria escolhida, os produtos dela aparecem em ordem alfabética
  const lista = !['acertar_preco', 'abastecimento', 'historico'].includes(filtro)
  // "Todos" não mostra o que foi marcado "Não comprar" (fica só na aba dele)
  const visiveis = daLista.filter((i) => (filtro === 'todos' ? i.situacao !== 'nao_comprar' : i.situacao === filtro))
    .sort(categoria ? (a, b) => (a.produto_nome || '').localeCompare(b.produto_nome || '') : () => 0)
  const contagem = (s) => daLista.filter((i) => i.situacao === s).length
  // o botão de transferir vale para a lista inteira (sem os filtros)
  const totalNaoEncontrados = (itens || []).filter((i) => i.situacao === 'nao_encontrado').length
  const totalAComprar = (itens || []).filter((i) => i.situacao === 'a_comprar').length
  return (
    <section className="tela-compras">
      <div className="cabecalho">
        <h2>Comprar no mercado</h2>
        <div className="acoes nao-imprimir">
          <span className={`etiqueta ${aoVivo ? 'verde' : 'cinza'}`} data-testid="ao-vivo">{aoVivo ? 'Ao vivo' : 'Sem atualização ao vivo'}</span>
          <button onClick={() => setForaAberto(true)} disabled={foraAberto}>Fora da lista</button>
          <button className="secundario" onClick={() => window.print()}>Imprimir</button>
        </div>
      </div>
      <Aviso erro={erro} ok={ok} />
      {foraAberto && (
        <ForaDaLista mercadinhosAtivos={mercadinhosAtivos} aoFechar={() => setForaAberto(false)}
          aoRegistrar={(item, para) => {
            setErro(''); setOk(`${item.produto_nome}: ${item.quantidade_comprada} un compradas fora da lista (${para}). Estão em Comprados, na sua compra.`)
            atualizarItem(item); setForaAberto(false); carregarAcertos(); carregarMinha()
          }} />
      )}
      {geracao && <p className="sutil">Lista gerada em {dataHora(geracao.data)} por {geracao.funcionario_nome}.</p>}
      {lista && itens && itens.length === 0 && <p className="cartao">Nenhum item para comprar. Gere a lista na tela "Lista de compra".</p>}
      {itens && itens.length > 0 && (
        <div className="filtros-compra nao-imprimir">
          <div>
            <label htmlFor="filtro-mercadinho">Mercadinho</label>
            <select id="filtro-mercadinho" value={mercadinho} onChange={(e) => setMercadinho(e.target.value)}>
              <option value="">Todos os mercadinhos</option>
              {mercadinhos.map(([id, nome]) => <option key={id} value={id}>{nome}</option>)}
              {temCentral && <option value="central">Estoque central</option>}
            </select>
          </div>
          <div>
            <label htmlFor="filtro-categoria">Categoria</label>
            <select id="filtro-categoria" value={categoria} onChange={(e) => setCategoria(e.target.value)}>
              <option value="">Todas as categorias</option>
              {categorias.map((c) => <option key={c} value={c}>{c} ({porCategoria.get(c) || 0})</option>)}
            </select>
          </div>
        </div>
      )}
      {minha && (minha.comprados > 0 || minha.abastecimentos > 0) && (
        <div className="cartao finalizar-compra nao-imprimir" data-testid="finalizar-compra">
          <p className="sutil">Sua compra: <strong>{minha.comprados}</strong> {minha.comprados === 1 ? 'produto comprado' : 'produtos comprados'}
            {minha.abastecimentos > 0 && <> e <strong>{minha.abastecimentos}</strong> abastecimento{minha.abastecimentos > 1 ? 's' : ''} do central</>}.</p>
          {!confirmarFim
            ? <button onClick={pedirFim} disabled={ocupado}>Finalizar minha compra</button>
            : (
              <div className={`acoes${minha.outros_operadores?.length ? ' alerta-operadores' : ''}`} role="dialog" aria-label="Confirmar fim da compra">
                {minha.outros_operadores?.length > 0
                  ? <span>Outro operador também está comprando: <strong>{minha.outros_operadores.join(', ')}</strong>.
                    {' '}<strong>Deseja encerrar? O outro operador está ciente?</strong></span>
                  : <span>Finalizar sua compra agora?</span>}
                <span className="sutil">Os produtos que você comprou vão para o Histórico e saem da lista. Ficam só os não comprados.
                  {minha.indo_buscar > 0 && ` ${minha.indo_buscar} ${minha.indo_buscar === 1 ? 'item que você estava indo buscar volta' : 'itens que você estava indo buscar voltam'} para A comprar.`}</span>
                <button onClick={finalizarCompra} disabled={ocupado}>{minha.outros_operadores?.length ? 'Sim, encerrar' : 'Sim, finalizar'}</button>
                <button className="secundario" onClick={() => setConfirmarFim(false)}>Cancelar</button>
              </div>
            )}
        </div>
      )}
      {ehAdmin && <FinalizarDeOutros abertas={abertas} aoFinalizar={finalizarDeOutro} ocupado={ocupado} />}
      {itens && (
        <div className="abas nao-imprimir" role="tablist">
          {[['todos', `Todos (${daLista.length - contagem('nao_comprar')})`], ['a_comprar', `A comprar (${contagem('a_comprar')})`],
            ['nao_encontrado', `Não encontrados (${contagem('nao_encontrado')})`], ['indo_buscar', `Indo buscar (${contagem('indo_buscar')})`], ['comprado', `Comprados (${contagem('comprado')})`],
            ['nao_comprar', `Não comprar (${contagem('nao_comprar')})`], ['acertar_preco', `Acertar preço (${acertos.length})`],
            ['abastecimento', 'Abastecimento do central'], ['historico', 'Histórico']].map(([k, t]) => (
            <button key={k} role="tab" aria-selected={filtro === k} className={filtro === k ? 'aba ativa' : 'aba'} onClick={() => setFiltro(k)}>{t}</button>
          ))}
        </div>
      )}
      {filtro === 'nao_encontrado' && visiveis.length > 0 && (
        <p className="sutil nao-imprimir">Itens que não foram achados. Em outro mercado, use "Vou buscar" ou "Peguei" normalmente.</p>
      )}
      {filtro === 'nao_encontrado' && totalNaoEncontrados > 0 && (
        <div className="cartao nao-imprimir" data-testid="transferir-nao-encontrados">
          {!confirmarTransferir
            ? <button onClick={() => { setBloqueioTransferir(''); setConfirmarTransferir(true) }} disabled={ocupado}>Transferir todos os itens para "A comprar"</button>
            : (
              <div className="acoes" role="dialog" aria-label="Confirmar transferência">
                <span>Transferir os <strong>{totalNaoEncontrados}</strong> {totalNaoEncontrados === 1 ? 'item não encontrado' : 'itens não encontrados'} (de todos os mercadinhos) para "A comprar"?</span>
                <button onClick={transferirNaoEncontrados} disabled={ocupado}>Sim, transferir</button>
                <button className="secundario" onClick={() => setConfirmarTransferir(false)}>Cancelar</button>
              </div>
            )}
          {bloqueioTransferir && (
            <div className="aviso erro" role="alert" data-testid="bloqueio-transferir">
              <p>{bloqueioTransferir}</p>
              {totalAComprar > 0 && <button className="secundario" onClick={irParaAComprar}>Ir para "A comprar" ({totalAComprar})</button>}
            </div>
          )}
        </div>
      )}
      {lista && itens && itens.length > 0 && visiveis.length === 0 && <p className="sutil">Nenhum item nesta aba para os filtros escolhidos.</p>}
      {lista && (
        <ul className="lista">
          {visiveis.map((i) => <Item key={`${i.id}-${i.situacao}`} item={i} executar={executar} ocupado={ocupado} mercadinho={mercadinho}
            categoriaDoItem={categoriaDe(i)} mercadinhosAtivos={mercadinhosAtivos} avisar={(m) => { setOk(''); setErro(m) }} />)}
        </ul>
      )}
      {filtro === 'historico' && <HistoricoCompras />}
      {filtro === 'acertar_preco' && <AcertarPreco itens={acertos} aoAcertar={acertarPreco} ocupado={ocupado} />}
      {filtro === 'abastecimento' && (
        <Abastecimento aoRegistrar={(r) => { setErro(''); setOk(`${r.produto_nome}: ${r.quantidade} un enviadas para o Recebimento estoque central.`); carregarAcertos(); carregarMinha() }}
          aoErrar={(m) => { setOk(''); setErro(m) }} />
      )}
    </section>
  )
}
