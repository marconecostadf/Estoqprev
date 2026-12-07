import { useCallback, useEffect, useRef, useState } from 'react'
import { api, token } from '../api'
import Aviso from '../componentes/Aviso'
import CampoData from '../componentes/CampoData'
import { dataBR, dataHora, real } from '../formatos'
import CampoBusca from '../componentes/CampoBusca'

const ESTADOS = {
  a_comprar: ['A comprar', 'cinza'],
  nao_encontrado: ['Não encontrado', 'vermelho'],
  indo_buscar: ['Indo buscar', 'destaque'],
  comprado: ['Comprado', 'verde'],
}
const ORDEM = { a_comprar: 0, nao_encontrado: 1, indo_buscar: 2, comprado: 3 }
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

function FormComprado({ item, aoConfirmar, aoCancelar, ocupado }) {
  const [qtd, setQtd] = useState(String(item.quantidade))
  const [valor, setValor] = useState('')
  const [validade, setValidade] = useState('')
  const [semValidade, setSemValidade] = useState(false)
  const excedente = Math.max(0, (parseInt(qtd, 10) || 0) - paraMercadinhos(item))
  const id = item.id
  function enviar(e) {
    e.preventDefault()
    aoConfirmar({
      quantidade_comprada: parseInt(qtd, 10) || undefined,
      valor_real_unitario: valor ? parseFloat(valor.replace(',', '.')) : undefined,
      validade: excedente > 0 && !semValidade && validade ? validade : undefined,
      sem_validade: excedente > 0 && semValidade,
    })
  }
  return (
    <form className="form-comprado" onSubmit={enviar}>
      <div className="linha-campos">
        <div>
          <label htmlFor={`qtd-${id}`}>Quantidade comprada</label>
          <input id={`qtd-${id}`} type="number" min="1" inputMode="numeric" value={qtd} onChange={(e) => setQtd(e.target.value)} required />
        </div>
        <div>
          <label htmlFor={`valor-${id}`}>Valor pago por unidade (R$)</label>
          <input id={`valor-${id}`} inputMode="decimal" placeholder={item.preco_compra ? `previsto ${real(item.preco_compra)}` : 'obrigatório'}
            value={valor} onChange={(e) => setValor(e.target.value)} />
        </div>
      </div>
      {excedente > 0 && (
        <div className="excedente" data-testid="excedente">
          <p><strong>{excedente} un vão para o estoque central.</strong> Informe a validade:</p>
          <label htmlFor={`val-${id}`}>Validade</label>
          <CampoData id={`val-${id}`} value={validade} disabled={semValidade} onChange={setValidade} />
          <label className="caixa"><input type="checkbox" checked={semValidade} onChange={(e) => setSemValidade(e.target.checked)} /> Produto sem validade</label>
        </div>
      )}
      <div className="acoes">
        <button type="submit" disabled={ocupado}>Confirmar comprado</button>
        <button type="button" className="secundario" onClick={aoCancelar}>Cancelar</button>
      </div>
    </form>
  )
}

function Item({ item, executar, ocupado, mercadinho, categoriaDoItem }) {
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
        {item.destino === 'central'
          ? <span className="etiqueta destaque">Direto para o estoque central</span>
          : destinosVisiveis.map((d) => (
            <span key={d.mercadinho_id} className={`etiqueta ${d.mercadinho_id === mercadinho ? 'destaque' : 'cinza'}`}>{d.mercadinho_nome}{d.prioritario ? ' ★' : ''}: {d.quantidade}{d.quebra ? ` (${d.quebra} de quebra)` : ''}</span>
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
            {item.excedente_central > 0 ? ` · ${item.excedente_central} un para o central` : ''}</span>
        )}
      </div>

      {comprando && aberto ? (
        <FormComprado item={doFiltro ? { ...item, quantidade: doFiltro.quantidade, destinos: [doFiltro] } : item} ocupado={ocupado} aoCancelar={() => setComprando(false)}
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
          {aberto && <button disabled={ocupado} onClick={() => setComprando(true)}>Peguei</button>}
          {item.situacao !== 'nao_encontrado' && aberto && (
            <button className="nao-achou" disabled={ocupado} onClick={naoEncontrado}>Não encontrado</button>
          )}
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

// Monta a compra para o estoque central: pesquisa o produto pelo nome (ou código) e informa a quantidade.
function CompraCentral({ aoIncluir, aoErrar }) {
  const [busca, setBusca] = useState('')
  const [achados, setAchados] = useState(null)
  const [escolhido, setEscolhido] = useState(null)
  const [qtd, setQtd] = useState('')
  const [incluidos, setIncluidos] = useState([])

  async function pesquisar(e) {
    e.preventDefault()
    if (!busca.trim()) return
    try { setAchados(await api(`/compras/produtos?busca=${encodeURIComponent(busca.trim())}`)) } catch (err) { aoErrar(err.message) }
  }
  async function incluir(e) {
    e.preventDefault()
    try {
      const item = await api('/compras/itens-central', { metodo: 'POST',
        corpo: { produto_codigo: escolhido.codigo, quantidade: parseInt(qtd, 10) } })
      aoIncluir(item)
      setIncluidos((l) => [...l, `${item.produto_nome}: ${item.quantidade} un`])
      setEscolhido(null); setQtd(''); setBusca(''); setAchados(null)
    } catch (err) { aoErrar(err.message) }
  }
  return (
    <section className="cartao nao-imprimir" aria-label="Comprar para o estoque central">
      <h3>Comprar para o estoque central</h3>
      <p className="sutil">Pesquise o produto pelo nome, escolha e informe a quantidade. Tudo o que for comprado entra no estoque central.</p>
      {!escolhido && (
        <form className="linha-campos" onSubmit={pesquisar}>
          <div>
            <label htmlFor="central-busca">Nome do produto</label>
            <CampoBusca id="central-busca" placeholder="Nome, código ou código de barras" value={busca} onChange={(e) => setBusca(e.target.value)} aoLimpar={() => { setBusca(''); setAchados(null) }} />
          </div>
          <div><button type="submit" className="secundario">Pesquisar</button></div>
        </form>
      )}
      {!escolhido && achados && (achados.length === 0
        ? <p className="sutil">Nenhum produto encontrado com esse nome.</p>
        : (
          <ul className="lista" data-testid="achados">
            {achados.map((p) => (
              <li key={p.codigo} className="item">
                <span><strong>{p.nome}</strong> <span className="sutil">Cód. {p.codigo}</span></span>
                <button type="button" onClick={() => setEscolhido(p)}>Escolher</button>
              </li>
            ))}
          </ul>
        ))}
      {escolhido && (
        <form onSubmit={incluir}>
          <p><strong>{escolhido.nome}</strong> <span className="sutil">Cód. {escolhido.codigo}</span></p>
          <div className="linha-campos">
            <div>
              <label htmlFor="central-qtd">Quantidade</label>
              <input id="central-qtd" type="number" min="1" inputMode="numeric" autoFocus value={qtd} onChange={(e) => setQtd(e.target.value)} required />
            </div>
            <div className="acoes">
              <button type="submit">Incluir na lista</button>
              <button type="button" className="secundario" onClick={() => setEscolhido(null)}>Trocar produto</button>
            </div>
          </div>
        </form>
      )}
      {incluidos.length > 0 && (
        <p className="sutil" data-testid="incluidos">Incluídos agora: {incluidos.join(' · ')}</p>
      )}
    </section>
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
  const [finalizacoes, setFinalizacoes] = useState([])
  const [confirmarFim, setConfirmarFim] = useState(false)

  const carregar = useCallback(() => api('/compras/lista').then((r) => {
    setGeracao(r.geracao); setItens(ordenar(r.itens)); setBaseCategorias(r.categorias || [])
  })
    .catch((e) => setErro(e.message)), [])
  useEffect(() => { carregar() }, [carregar])
  const carregarFinalizacoes = useCallback(() => api('/compras/finalizacoes').then(setFinalizacoes).catch(() => {}), [])
  useEffect(() => { carregarFinalizacoes() }, [carregarFinalizacoes])
  useEffect(() => { setConfirmarFim(false) }, [mercadinho])

  async function finalizarCompra() {
    setErro(''); setOk(''); setOcupado(true)
    try {
      const r = await api('/compras/finalizar', { metodo: 'POST', corpo: { mercadinho_id: mercadinho } })
      setOk(`Compra de ${r.mercadinho_nome} finalizada em ${dataHora(r.finalizada_em)}. As quebras a partir de ${dataBR(r.quebras_desde)} às 00:00 entram na próxima lista.`)
      setConfirmarFim(false)
      carregarFinalizacoes()
    } catch (e) { setErro(e.message) } finally { setOcupado(false) }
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
  const visiveis = daLista.filter((i) => filtro === 'todos' || i.situacao === filtro)
    .sort(categoria ? (a, b) => (a.produto_nome || '').localeCompare(b.produto_nome || '') : () => 0)
  const contagem = (s) => daLista.filter((i) => i.situacao === s).length
  return (
    <section className="tela-compras">
      <div className="cabecalho">
        <h2>Comprar no mercado</h2>
        <div className="acoes nao-imprimir">
          <span className={`etiqueta ${aoVivo ? 'verde' : 'cinza'}`} data-testid="ao-vivo">{aoVivo ? 'Ao vivo' : 'Sem atualização ao vivo'}</span>
          <button className="secundario" onClick={() => window.print()}>Imprimir</button>
        </div>
      </div>
      <Aviso erro={erro} ok={ok} />
      {geracao && <p className="sutil">Lista gerada em {dataHora(geracao.data)} por {geracao.funcionario_nome}.</p>}
      {itens && itens.length === 0 && <p className="cartao">Nenhum item para comprar. Gere a lista na tela "Lista de compra".</p>}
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
      {mercadinho && mercadinho !== 'central' && (() => {
        const f = finalizacoes.find((x) => x.mercadinho_id === mercadinho)
        const nome = f?.mercadinho_nome || mercadinhos.find(([id]) => id === mercadinho)?.[1]
        return (
          <div className="cartao finalizar-compra nao-imprimir" data-testid="finalizar-compra">
            <p className="sutil">{f?.finalizada_em
              ? `Última compra finalizada em ${dataHora(f.finalizada_em)} por ${f.finalizada_por_nome}. Quebras a partir de ${dataBR(f.quebras_desde)} às 00:00 entram na próxima lista.`
              : 'Nenhuma compra finalizada ainda para este mercadinho. As quebras começam a contar depois da primeira.'}</p>
            {!confirmarFim
              ? <button onClick={() => setConfirmarFim(true)} disabled={ocupado}>Finalizar compra de {nome}</button>
              : (
                <div className="acoes" role="dialog" aria-label="Confirmar fim da compra">
                  <span>Finalizar a compra de <strong>{nome}</strong> agora?</span>
                  <button onClick={finalizarCompra} disabled={ocupado}>Sim, finalizar</button>
                  <button className="secundario" onClick={() => setConfirmarFim(false)}>Cancelar</button>
                </div>
              )}
          </div>
        )
      })()}
      {itens && itens.length > 0 && (
        <div className="abas nao-imprimir" role="tablist">
          {[['todos', `Todos (${daLista.length})`], ['a_comprar', `A comprar (${contagem('a_comprar')})`],
            ['nao_encontrado', `Não encontrados (${contagem('nao_encontrado')})`], ['indo_buscar', `Indo buscar (${contagem('indo_buscar')})`], ['comprado', `Comprados (${contagem('comprado')})`]].map(([k, t]) => (
            <button key={k} role="tab" aria-selected={filtro === k} className={filtro === k ? 'aba ativa' : 'aba'} onClick={() => setFiltro(k)}>{t}</button>
          ))}
        </div>
      )}
      {filtro === 'nao_encontrado' && visiveis.length > 0 && (
        <p className="sutil nao-imprimir">Itens que não foram achados. Em outro mercado, use "Vou buscar" ou "Peguei" normalmente.</p>
      )}
      {itens && itens.length > 0 && visiveis.length === 0 && <p className="sutil">Nenhum item nesta aba para os filtros escolhidos.</p>}
      <ul className="lista">
        {visiveis.map((i) => <Item key={`${i.id}-${i.situacao}`} item={i} executar={executar} ocupado={ocupado} mercadinho={mercadinho} categoriaDoItem={categoriaDe(i)} />)}
      </ul>

      <CompraCentral aoIncluir={(item) => { atualizarItem(item); setErro(''); setOk(`${item.produto_nome} incluído na lista, direto para o estoque central.`) }}
        aoErrar={(m) => { setOk(''); setErro(m) }} />
    </section>
  )
}
