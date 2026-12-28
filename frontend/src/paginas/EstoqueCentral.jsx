import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import AlertaValidade from '../componentes/AlertaValidade'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import CampoData from '../componentes/CampoData'
import CampoBusca from '../componentes/CampoBusca'
import JanelaAncorada from '../componentes/JanelaAncorada'
import { avisoTransferencia, dataBR, dataHora, numeroBR, real } from '../formatos'

const SITUACAO = {
  vencido: { rotulo: 'Vencido', classe: 'vermelho' },
  alerta: { rotulo: 'Vence em breve', classe: 'destaque' },
  ok: { rotulo: 'No prazo', classe: 'verde' },
  sem_validade: { rotulo: 'Sem validade', classe: 'cinza' },
  sem_saldo: { rotulo: 'Sem saldo', classe: 'cinza' },
}

// 08/12/2026: produto vencido ou perto de vencer mostra na própria linha a validade (a mais antiga nessa situação)
function validadeDaLinha(p) {
  if (p.situacao !== 'vencido' && p.situacao !== 'alerta') return null
  const datas = (p.lotes || []).filter((l) => l.situacao === p.situacao && l.validade).map((l) => l.validade).sort()
  return datas[0] || null
}

function Validade({ lote }) {
  const s = SITUACAO[lote.situacao]
  const dias = lote.dias_para_vencer
  const extra = dias == null ? '' : dias < 0 ? ` (venceu há ${-dias} dia${dias === -1 ? '' : 's'})` : ` (${dias} dia${dias === 1 ? '' : 's'})`
  return (
    <span className={`validade ${lote.situacao}`}>
      {lote.validade ? dataBR(lote.validade) : 'Sem validade'}{extra}{' '}
      <span className={`etiqueta ${s.classe}`}>{s.rotulo}</span>
    </span>
  )
}

// Os 6 últimos dígitos do código do produto, mostrados na frente do nome (pedido de 04/12/2026).
export const fimCodigo = (codigo) => String(codigo ?? '').slice(-6)

// Janela de pesquisa: tem a altura de 5 produtos e rola para ver os demais encontrados.
const MAX_SUGESTOES = 50
function JanelaPesquisa({ itens, escolher, rotulo }) {
  if (!itens.length) return null
  return (
    <ul className="janela-pesquisa" role="listbox" aria-label={rotulo}>
      {itens.slice(0, MAX_SUGESTOES).map((p) => (
        <li key={p.codigo} role="option" aria-selected="false">
          <button type="button" onMouseDown={(e) => e.preventDefault()} onClick={() => escolher(p)}>
            <span className="codigo-curto">{fimCodigo(p.codigo)}</span> <strong>{p.nome}</strong>{p.detalhe ? <span className="sutil"> · {p.detalhe}</span> : null}
          </button>
        </li>
      ))}
    </ul>
  )
}

// Prazo de transferência próprio do produto: quantos dias antes de vencer ele entra no alerta (vazio = prazo geral).
function PrazoTransferencia({ p, prazoGeral, salvo, setErro }) {
  const [editando, setEditando] = useState(false)
  const [dias, setDias] = useState(p.prazo_transferencia_dias ?? '')
  async function salvar(e) {
    e.preventDefault()
    try {
      await api(`/central/produtos/${encodeURIComponent(p.produto_codigo)}/prazo-transferencia`, { metodo: 'PUT',
        corpo: { dias: dias === '' ? null : parseInt(dias, 10) } })
      setEditando(false)
      salvo(dias === '' ? `${p.produto_nome}: prazo de transferência volta ao geral (${prazoGeral} dias).`
        : `${p.produto_nome}: prazo de transferência de ${dias} dias.`)
    } catch (err) { setErro(err.message) }
  }
  if (!editando) {
    return (
      <p className="sutil prazo-transferencia" data-testid="prazo-transferencia">
        Prazo de transferência: <strong>{p.prazo_transferencia_dias != null ? `${p.prazo_transferencia_dias} dias (deste produto)` : `${prazoGeral} dias (geral)`}</strong>{' '}
        <button type="button" className="link" onClick={() => { setDias(p.prazo_transferencia_dias ?? ''); setEditando(true) }}>alterar</button>
      </p>
    )
  }
  return (
    <form className="acoes" onSubmit={salvar} aria-label={`Prazo de transferência de ${p.produto_nome}`}>
      <label htmlFor={`prazo-${p.produto_codigo}`}>Prazo de transferência (dias antes de vencer)</label>
      <input id={`prazo-${p.produto_codigo}`} type="text" inputMode="numeric" placeholder={`geral: ${prazoGeral}`} style={{ maxWidth: '7rem' }}
        value={dias} onChange={(e) => setDias(e.target.value.replace(/\D/g, '').slice(0, 3))} />
      <button type="submit">Salvar</button>
      <button type="button" className="secundario" onClick={() => setEditando(false)}>Cancelar</button>
      <span className="sutil">Vazio usa o prazo geral dos Parâmetros.</span>
    </form>
  )
}

function Saldo({ aviso, alertaInicial }) {
  const [dados, setDados] = useState(null)
  const [busca, setBusca] = useState('')
  // filtro: com saldo (padrão), todos os produtos cadastrados no central, ou só vencidos e vencendo
  const [mostrar, setMostrar] = useState(alertaInicial ? 'alerta' : 'saldo')
  const [novaVal, setNovaVal] = useState(null) // { lote, produto, validade, semValidade, motivo, conferido }
  const [aberto, setAberto] = useState({})
  const [ajuste, setAjuste] = useState(null) // { lote, quantidade, motivo, sentido }
  const [erro, setErro] = useState('')
  // lote vencido (07/12/2026): Retirar (baixa por vencimento) ou Transferir (para um mercadinho)
  const [vencido, setVencido] = useState(null) // { tipo, lote, produto, quantidade, mercadinho, ancora }
  const [erroVencido, setErroVencido] = useState('')
  const fecharVencido = useCallback(() => { setVencido(null); setErroVencido('') }, [])
  // 27/12/2026: abre em janela sobreposta logo abaixo do botão tocado, como o Ajustar
  const abrirVencido = (tipo, lote, produto, ev) => {
    setAjuste(null); setNovaVal(null); setErroVencido('')
    setVencido({ tipo, lote, produto, quantidade: String(lote.quantidade - (lote.em_transferencia || 0)), mercadinho: '', ancora: ev.currentTarget.getBoundingClientRect() })
  }
  const [mercadinhos, setMercadinhos] = useState([])
  useEffect(() => { api('/central/mercadinhos').then(setMercadinhos).catch(() => {}) }, [])

  async function salvarVencido(e) {
    e.preventDefault()
    setErroVencido('')
    const q = parseInt(vencido.quantidade, 10)
    if (!q) { setErroVencido('Informe a quantidade.'); return }
    try {
      if (vencido.tipo === 'retirar') {
        await api(`/central/lotes/${vencido.lote.id}/retirar`, { metodo: 'POST', corpo: { quantidade: q } })
        aviso(`${vencido.produto.produto_nome}: ${q} un retiradas por vencimento (Lote ${vencido.lote.numero}).`)
      } else {
        if (!vencido.mercadinho) { setErroVencido('Escolha o mercadinho.'); return }
        const t = await api(`/central/lotes/${vencido.lote.id}/transferir`, { metodo: 'POST', corpo: { mercadinho_id: vencido.mercadinho, quantidade: q } })
        aviso(avisoTransferencia(t))
      }
      setVencido(null)
      carregar()
    } catch (err) { setErroVencido(err.message) }
  }

  async function carregar() {
    const q = new URLSearchParams()
    if (busca.trim()) q.set('busca', busca.trim())
    if (mostrar === 'alerta') q.set('so_alerta', 'true')
    if (mostrar === 'todos') q.set('todos', 'true')
    try { setDados(await api(`/central/saldo?${q}`)) } catch (e) { setErro(e.message) }
  }
  // pesquisa dinâmica: filtra a cada letra digitada (espera um instante para não chamar o servidor a cada tecla)
  useEffect(() => {
    const t = setTimeout(carregar, busca ? 250 : 0)
    return () => clearTimeout(t)
  }, [busca, mostrar]) // eslint-disable-line

  const [erroAjuste, setErroAjuste] = useState('')
  const fecharAjuste = useCallback(() => { setAjuste(null); setErroAjuste('') }, [])

  async function salvarAjuste(e) {
    e.preventDefault()
    setErroAjuste('')
    // 13/12/2026: o ajuste também troca o preço de compra do lote (pode ser só o preço)
    const custoAtual = Math.round(ajuste.lote.custo_unitario * 100) / 100
    const custo = ajuste.custo === '' ? custoAtual : numeroBR(ajuste.custo)
    if (!Number.isFinite(custo) || custo <= 0) { setErroAjuste('Informe um preço de compra maior que zero.'); return }
    const mudaCusto = Math.abs(custo - custoAtual) >= 0.005
    if (ajuste.quantidade === '' && !mudaCusto) { setErroAjuste('Informe quantas unidades ficaram no lote (pode ser 0) ou um novo preço de compra.'); return }
    const n = ajuste.quantidade === '' ? ajuste.lote.quantidade : parseInt(ajuste.quantidade, 10)
    const dif = n - ajuste.lote.quantidade
    if (dif === 0 && !mudaCusto) { setErroAjuste(`O lote já tem ${n} unidade(s). Informe uma quantidade ou um preço de compra diferente.`); return }
    try {
      const corpo = { lote_id: ajuste.lote.id, quantidade_final: n, motivo: ajuste.motivo }
      if (mudaCusto) corpo.custo_unitario = custo
      const r = await api('/central/ajustes', { metodo: 'POST', corpo })
      const sep = (r?.separacao_ajustada || []).map((m) => `${m.mercadinho_nome}: separação ${m.de} → ${m.para}, ${m.para_compra ? `+${m.para_compra} a comprar` : 'transferência reduzida'}`)
      const partes = []
      if (dif !== 0) partes.push(`${dif > 0 ? '+' : ''}${dif} unidade(s). O lote ficou com ${n}.`)
      if (mudaCusto) partes.push(`Preço de compra: ${real(custoAtual)} → ${real(custo)}.`)
      aviso(`Ajuste registrado: ${partes.join(' ')}${sep.length ? ` ${sep.join('; ')}.` : ''}`)
      setAjuste(null)
      carregar()
    } catch (e) { setErroAjuste(e.message) }
  }

  async function salvarValidade(e) {
    e.preventDefault()
    setErro('')
    if (!novaVal.conferido) { setErro('Confirme que conferiu e não há mais produto vencido deste item.'); return }
    if (!novaVal.semValidade && !novaVal.validade) { setErro('Informe a nova validade.'); return }
    try {
      await api(`/central/lotes/${novaVal.lote.id}/validade`, {
        metodo: 'PUT',
        corpo: { validade: novaVal.semValidade ? null : novaVal.validade, motivo: novaVal.motivo, conferido_sem_vencidos: true },
      })
      aviso(`Validade de ${novaVal.produto.produto_nome} alterada para ${novaVal.semValidade ? 'sem validade' : dataBR(novaVal.validade)}.`)
      setNovaVal(null)
      carregar()
    } catch (e) { setErro(e.message) }
  }

  return (
    <div>
      <form className="acoes" onSubmit={(e) => { e.preventDefault(); carregar() }}>
        {/* a própria lista filtra a cada letra; sem lista suspensa por cima dos produtos (pedido 05/12/2026) */}
        <div className="busca-saldo">
          <CampoBusca aria-label="Buscar produto" placeholder="Digite o código ou o nome" value={busca} autoComplete="off"
            onChange={(e) => setBusca(e.target.value)} aoLimpar={() => setBusca('')} />
        </div>
        <label className="linha">Mostrar
          <select aria-label="Mostrar" value={mostrar} onChange={(e) => setMostrar(e.target.value)}>
            <option value="saldo">Com saldo</option>
            <option value="todos">Todos</option>
            <option value="alerta">Só vencidos e vencendo</option>
          </select>
        </label>
      </form>
      <Aviso erro={erro} />
      {dados && (
        <p className="sutil">
          {dados.produtos.length} produto(s), {dados.total_unidades} unidade(s), {real(dados.valor_total)} pelo custo de compra.
          Alerta de validade: {dados.prazo_alerta_dias} dias.
        </p>
      )}
      {dados?.produtos.length === 0 && <p className="cartao">{mostrar === 'todos' ? 'Nenhum produto cadastrado no estoque central.' : 'Nenhum produto com saldo no estoque central.'}</p>}
      <ul className="lista">
        {dados?.produtos.map((p) => (
          <li key={p.produto_codigo} className={`cartao borda-${p.situacao}`}>
            <button className="linha-produto" aria-expanded={!!aberto[p.produto_codigo]}
              onClick={() => setAberto({ ...aberto, [p.produto_codigo]: !aberto[p.produto_codigo] })}>
              <span><span className="codigo-curto">{fimCodigo(p.produto_codigo)}</span> <strong>{p.produto_nome}</strong></span>
              <span><strong>{p.quantidade}</strong> un · {real(p.valor_total)}
                {p.situacao !== 'ok' && p.situacao !== 'sem_validade' && <> <span className={`etiqueta ${SITUACAO[p.situacao].classe}`}>{SITUACAO[p.situacao].rotulo}</span></>}
                {validadeDaLinha(p) && <> <span className={`validade-linha ${p.situacao}`} data-testid="validade-linha">{p.situacao === 'vencido' ? 'venceu em' : 'vence em'} <strong>{dataBR(validadeDaLinha(p))}</strong></span></>}
              </span>
            </button>
            {aberto[p.produto_codigo] && (
              <PrazoTransferencia key={p.prazo_transferencia_dias ?? 'geral'} p={p} prazoGeral={dados.prazo_alerta_dias} setErro={setErro}
                salvo={(m) => { aviso(m); carregar() }} />
            )}
            {aberto[p.produto_codigo] && p.lotes.length === 0 && (
              <p className="sutil">Sem saldo no estoque central. Para dar entrada, use a aba Nova entrada.</p>
            )}
            {aberto[p.produto_codigo] && p.lotes.length > 0 && (
              <table className="lotes">
                <thead><tr><th>Lote</th><th>Validade</th><th>Qtd.</th><th>Custo un.</th><th></th></tr></thead>
                <tbody>
                  {p.lotes.map((l) => (
                    <tr key={l.id} className={l.situacao}>
                      <td>Lote {l.numero}</td>
                      <td><Validade lote={l} /></td>
                      <td>{l.quantidade}{l.em_transferencia > 0 && <div className="sutil" data-testid="em-transferencia">{l.em_transferencia} em transferência</div>}</td>
                      <td>{real(l.custo_unitario)}</td>
                      <td className="acoes-lote">
                        <button className="secundario pequeno" onClick={(ev) => { setNovaVal(null); setErroAjuste(''); setAjuste({ lote: l, produto: p, quantidade: '', custo: real(l.custo_unitario).replace(/[^\d,]/g, ''), motivo: '', ancora: ev.currentTarget.getBoundingClientRect() }) }}>Ajustar</button>
                        <button className="secundario pequeno" onClick={() => { setAjuste(null); setNovaVal({ lote: l, produto: p, validade: l.validades_posteriores?.[0] || '', semValidade: false, motivo: '', conferido: false }) }}>Alterar validade</button>
                        {l.situacao === 'vencido' && l.quantidade > (l.em_transferencia || 0) && (
                          <>
                            <button className="pequeno" onClick={(ev) => abrirVencido('retirar', l, p, ev)}>Retirar</button>
                            <button className="pequeno" onClick={(ev) => abrirVencido('transferir', l, p, ev)}>Transferir</button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </li>
        ))}
      </ul>
      {vencido && (
        <JanelaAncorada ancora={vencido.ancora} aoFechar={fecharVencido} className="janela-ajuste">
          <form onSubmit={salvarVencido} aria-label={vencido.tipo === 'retirar' ? 'Retirar lote vencido' : 'Transferir lote vencido'}>
            <h3>{vencido.tipo === 'retirar' ? 'Retirar lote vencido' : 'Transferir lote vencido'}</h3>
            {vencido.tipo === 'transferir' && <p className="sutil">Entra na Separação e envio agora. Só sai do central quando for enviado.</p>}
            <Aviso erro={erroVencido} />
            <p className="janela-alvo">{vencido.produto.produto_nome} · Lote {vencido.lote.numero} · venceu em <strong>{dataBR(vencido.lote.validade)}</strong> · saldo {vencido.lote.quantidade} un</p>
            {vencido.tipo === 'retirar'
              ? <p className="sutil">Baixa por vencimento: o produto sai do saldo do estoque central.</p>
              : (
                <label>Mercadinho
                  <select value={vencido.mercadinho} onChange={(e) => setVencido({ ...vencido, mercadinho: e.target.value })} required>
                    <option value="">Escolha…</option>
                    {mercadinhos.map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
                  </select>
                </label>
              )}
            <label>Quantidade<input autoFocus inputMode="numeric" value={vencido.quantidade} onChange={(e) => setVencido({ ...vencido, quantidade: e.target.value.replace(/\D/g, '') })} /></label>
            <div className="acoes">
              <button type="submit">{vencido.tipo === 'retirar' ? 'Confirmar retirada' : 'Confirmar transferência'}</button>
              <button type="button" className="secundario" onClick={fecharVencido}>Cancelar</button>
            </div>
          </form>
        </JanelaAncorada>
      )}
      {novaVal && (
        <form className="cartao formulario" onSubmit={salvarValidade} aria-label="Alterar validade">
          <h3>Alterar validade</h3>
          <p>{novaVal.produto.produto_nome} · saldo {novaVal.lote.quantidade} un · validade atual <strong>{dataBR(novaVal.lote.validade)}</strong></p>
          {novaVal.lote.validades_posteriores?.length > 0 && (
            <p className="sutil">Validades que já entraram depois: {novaVal.lote.validades_posteriores.map(dataBR).join(', ')}</p>
          )}
          <label htmlFor="nova-validade">Nova validade</label>
          <CampoData id="nova-validade" value={novaVal.validade} disabled={novaVal.semValidade} onChange={(v) => setNovaVal((x) => ({ ...x, validade: v }))} />
          <label className="linha"><input type="checkbox" checked={novaVal.semValidade} onChange={(e) => setNovaVal({ ...novaVal, semValidade: e.target.checked })} /> Produto sem validade</label>
          <label>Motivo<input value={novaVal.motivo} onChange={(e) => setNovaVal({ ...novaVal, motivo: e.target.value })} placeholder="Ex.: vencidos retirados na conferência (opcional)" /></label>
          <label className="linha"><input type="checkbox" checked={novaVal.conferido} onChange={(e) => setNovaVal({ ...novaVal, conferido: e.target.checked })} /> Conferi o estoque central e não há mais produto vencido deste item</label>
          <div className="acoes">
            <button type="submit">Salvar validade</button>
            <button type="button" className="secundario" onClick={() => setNovaVal(null)}>Cancelar</button>
          </div>
        </form>
      )}
      {ajuste && (
        <JanelaAncorada ancora={ajuste.ancora} aoFechar={fecharAjuste} className="janela-ajuste">
          <form onSubmit={salvarAjuste} aria-label="Ajuste de lote">
            <h3>Ajustar lote</h3>
            <Aviso erro={erroAjuste} />
            <p className="janela-alvo">{ajuste.produto.produto_nome} · validade {dataBR(ajuste.lote.validade)} · saldo {ajuste.lote.quantidade}</p>
            <label>Quantidade que ficou no lote (0 zera o lote)<input autoFocus inputMode="numeric" value={ajuste.quantidade} placeholder={`Vazio mantém ${ajuste.lote.quantidade}`} onChange={(e) => setAjuste({ ...ajuste, quantidade: e.target.value.replace(/\D/g, '') })} /></label>
            <label>Preço de compra (un.)<input inputMode="decimal" value={ajuste.custo} onChange={(e) => setAjuste({ ...ajuste, custo: e.target.value.replace(/[^\d,.]/g, '') })} /></label>
            <label>Motivo<input value={ajuste.motivo} onChange={(e) => setAjuste({ ...ajuste, motivo: e.target.value })} placeholder="Opcional" /></label>
            <div className="acoes">
              <button type="submit">Salvar ajuste</button>
              <button type="button" className="secundario" onClick={fecharAjuste}>Cancelar</button>
            </div>
          </form>
        </JanelaAncorada>
      )}
    </div>
  )
}

function NovaEntrada({ aviso }) {
  const [busca, setBusca] = useState('')
  const [achados, setAchados] = useState([])
  const [produto, setProduto] = useState(null)
  const [f, setF] = useState({ quantidade: '', validade: '', semValidade: false, custo: '', motivo: '' })
  const [erro, setErro] = useState('')

  // pesquisa dinâmica: procura a cada letra digitada
  useEffect(() => {
    const termo = busca.trim()
    setErro('')
    if (!termo || produto) { setAchados([]); return }
    let valido = true
    const t = setTimeout(async () => {
      try {
        const r = await api(`/central/produtos?busca=${encodeURIComponent(termo)}`)
        if (!valido) return
        setAchados(r)
        if (r.length === 0) setErro('Nenhum produto encontrado no cadastro geral.')
      } catch (e) { if (valido) setErro(e.message) }
    }, 250)
    return () => { valido = false; clearTimeout(t) }
  }, [busca, produto])

  function escolher(p) {
    setProduto(p)
    setAchados([])
    setF({ ...f, custo: p.custo_sugerido != null ? String(p.custo_sugerido).replace('.', ',') : '' })
  }

  async function salvar(e) {
    e.preventDefault()
    setErro('')
    const qtd = parseInt(f.quantidade, 10)
    const custo = numeroBR(f.custo)
    if (!qtd || qtd <= 0) { setErro('Informe uma quantidade inteira maior que zero.'); return }
    if (!(custo > 0)) { setErro('O custo de compra é obrigatório.'); return }
    if (!f.semValidade && !f.validade) { setErro('Informe a validade ou marque "Produto sem validade".'); return }
    try {
      const r = await api('/central/entradas', {
        metodo: 'POST',
        corpo: { produto_codigo: produto.codigo, quantidade: qtd, custo_unitario: custo, motivo: f.motivo, validade: f.semValidade ? null : f.validade },
      })
      aviso(r.somou_em_lote_existente
        ? `Entrada registrada: ${qtd} un somadas ao lote do produto (agora ${r.lote.quantidade} un, validade ${dataBR(r.lote.validade)}).`
        : `Entrada registrada: novo lote com ${qtd} un.`)
      setProduto(null); setBusca('')
      setF({ quantidade: '', validade: '', semValidade: false, custo: '', motivo: '' })
    } catch (e) { setErro(e.message) }
  }

  const campo = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  return (
    <div>
      <Aviso erro={erro} />
      {!produto && (
        <>
          <form className="acoes" onSubmit={(e) => e.preventDefault()}>
            <div className="com-janela" style={{ maxWidth: 340, width: '100%' }}>
              <CampoBusca aria-label="Produto" placeholder="Digite o código, código de barras ou nome" value={busca} autoComplete="off" onChange={(e) => setBusca(e.target.value)} />
              <JanelaPesquisa rotulo="Produtos encontrados" escolher={(p) => escolher(achados.find((a) => a.codigo === p.codigo))}
                itens={achados.map((p) => ({ codigo: p.codigo, nome: p.nome,
                  detalhe: [p.codigo_barras && p.codigo_barras !== p.codigo ? p.codigo_barras : null, `venda ${real(p.preco_venda)}`].filter(Boolean).join(' · ') }))} />
            </div>
          </form>
        </>
      )}
      {produto && (
        <form className="cartao formulario" onSubmit={salvar} aria-label="Nova entrada">
          <h3>{produto.nome}</h3>
          <p className="sutil">{produto.codigo}{produto.codigo_barras ? ` · ${produto.codigo_barras}` : ''} · <button type="button" className="link" onClick={() => setProduto(null)}>trocar produto</button></p>
          <label>Quantidade (unidades)<input inputMode="numeric" value={f.quantidade} onChange={(e) => setF({ ...f, quantidade: e.target.value.replace(/\D/g, '') })} required /></label>
          <label htmlFor="entrada-validade">Validade</label>
          <CampoData id="entrada-validade" value={f.validade} onChange={(v) => setF((x) => ({ ...x, validade: v }))} disabled={f.semValidade} />
          <label className="linha"><input type="checkbox" checked={f.semValidade} onChange={campo('semValidade')} /> Produto sem validade</label>
          <label>Custo de compra por unidade (R$)<input inputMode="decimal" value={f.custo} onChange={campo('custo')} required /></label>
          {produto.origem_custo === 'percentual' && <p className="sutil">Sugestão pelo percentual dos parâmetros sobre o preço de venda ({real(produto.preco_venda)}). Troque pelo custo real se souber.</p>}
          {produto.origem_custo === 'registrado' && <p className="sutil">Sugestão: custo do cadastro geral.</p>}
          <label>Motivo<input value={f.motivo} onChange={campo('motivo')} placeholder="Ex.: saldo inicial (opcional)" /></label>
          <button type="submit">Registrar entrada</button>
        </form>
      )}
    </div>
  )
}

function Historico() {
  const [dados, setDados] = useState({ total: 0, itens: [], tipos: {} })
  const [filtro, setFiltro] = useState({ tipo: '', produto_codigo: '', de: '', ate: '' })
  const [pagina, setPagina] = useState(1)
  const [erro, setErro] = useState('')
  const POR = 50

  async function carregar(p = pagina) {
    const q = new URLSearchParams({ pagina: p, por_pagina: POR })
    Object.entries(filtro).forEach(([k, v]) => { if (v) q.set(k, v) })
    try { setDados(await api(`/central/historico?${q}`)) } catch (e) { setErro(e.message) }
  }
  useEffect(() => { carregar() }, [pagina]) // eslint-disable-line

  const paginas = Math.max(1, Math.ceil(dados.total / POR))
  const sinal = (m) => (m.tipo === 'ajuste_saida' ? '-' : '+')
  const resumo = (m) => {
    if (m.tipo === 'validade_alterada') return `${dataBR(m.validade_anterior)} → ${dataBR(m.validade)}`
    if (m.tipo === 'custo_alterado') return `${real(m.custo_anterior)} → ${real(m.custo_unitario)}`
    return `${sinal(m)}${m.quantidade} un · ${real(m.valor_total)}`
  }
  return (
    <div>
      <form className="filtros" onSubmit={(e) => { e.preventDefault(); setPagina(1); carregar(1) }}>
        <label>Tipo
          <select value={filtro.tipo} onChange={(e) => setFiltro({ ...filtro, tipo: e.target.value })}>
            <option value="">Todos</option>
            {Object.entries(dados.tipos).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label>Código do produto<CampoBusca value={filtro.produto_codigo} onChange={(e) => setFiltro({ ...filtro, produto_codigo: e.target.value })} /></label>
        <label>De<input type="date" value={filtro.de} onChange={(e) => setFiltro({ ...filtro, de: e.target.value })} /></label>
        <label>Até<input type="date" value={filtro.ate} onChange={(e) => setFiltro({ ...filtro, ate: e.target.value })} /></label>
        <button type="submit" className="secundario">Filtrar</button>
      </form>
      <Aviso erro={erro} />
      {dados.itens.length === 0 && <p className="sutil">Nenhuma movimentação.</p>}
      <ul className="lista">
        {dados.itens.map((m) => (
          <li key={m.id} className="cartao" data-testid="movimentacao">
            <div className="item">
              <strong>{dados.tipos[m.tipo] || m.tipo}</strong>
              <strong>{resumo(m)}</strong>
            </div>
            <div>{m.produto_nome} <span className="sutil">· {m.produto_codigo} · validade {dataBR(m.validade)} · custo {real(m.custo_unitario)}</span></div>
            <div className="sutil">{m.origem} → {m.destino}{m.motivo ? ` · ${m.motivo}` : ''}</div>
            <div className="sutil">{dataHora(m.data)} · {m.funcionario_nome}</div>
          </li>
        ))}
      </ul>
      <div className="acoes">
        <button className="secundario" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>Anterior</button>
        <span>Página {pagina} de {paginas}</span>
        <button className="secundario" disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>Próxima</button>
      </div>
    </div>
  )
}

// Estoque crítico e ideal de cada produto do central (05/12/2026). Com crítico zero o produto não entra na compra.
// A sugestão soma o Mínimo crítico e a Capacidade de mola (sem ela, o Nível de par) dos mercadinhos ativos.
function LinhaNivel({ p, salvo }) {
  const [critico, setCritico] = useState(String(p.estoque_critico || ''))
  const [ideal, setIdeal] = useState(String(p.estoque_ideal || ''))
  const [erro, setErro] = useState('')
  const [salvando, setSalvando] = useState(false)
  const mudou = Number(critico || 0) !== (p.estoque_critico || 0) || Number(ideal || 0) !== (p.estoque_ideal || 0)
  async function salvar() {
    setErro(''); setSalvando(true)
    try {
      await api(`/central/niveis/${p.produto_codigo}`, { metodo: 'PUT', corpo: { estoque_critico: Number(critico || 0), estoque_ideal: Number(ideal || 0) } })
      salvo(p.nome)
    } catch (e) { setErro(e.message) } finally { setSalvando(false) }
  }
  const usarSugestao = () => { setCritico(String(p.sugestao_critico)); setIdeal(String(Math.max(p.sugestao_ideal, p.sugestao_critico + 1))) }
  return (
    <li className={`cartao nivel-central${p.abaixo ? ' abaixo' : ''}`} data-testid="nivel-central">
      <div className="item"><strong>{p.nome}</strong><span className="saldo-nivel">{p.abaixo && <span className="etiqueta vermelho">Comprar</span>} Saldo <strong>{p.saldo}</strong></span></div>
      <div className="campos-nivel">
        <label>Estoque crítico<input inputMode="numeric" value={critico} onChange={(e) => setCritico(e.target.value.replace(/\D/g, ''))} aria-label={`Estoque crítico de ${p.nome}`} /></label>
        <label>Estoque ideal<input inputMode="numeric" value={ideal} onChange={(e) => setIdeal(e.target.value.replace(/\D/g, ''))} aria-label={`Estoque ideal de ${p.nome}`} /></label>
        <button onClick={salvar} disabled={!mudou || salvando}>Salvar</button>
      </div>
      {p.mercadinhos > 0 && (
        <p className="sutil">Sugestão pelos {p.mercadinhos} mercadinho(s): crítico {p.sugestao_critico} · ideal {p.sugestao_ideal}{' '}
          <button className="link" onClick={usarSugestao}>Usar sugestão</button></p>
      )}
      {erro && <p className="aviso erro">{erro}</p>}
    </li>
  )
}

function NiveisCentral({ aviso }) {
  const [itens, setItens] = useState(null)
  const [busca, setBusca] = useState('')
  const [soAbaixo, setSoAbaixo] = useState(false)
  const [erro, setErro] = useState('')
  const carregar = () => api('/central/niveis').then(setItens).catch((e) => setErro(e.message))
  useEffect(() => { carregar() }, [])
  const t = busca.trim().toLowerCase()
  const visiveis = (itens || []).filter((p) => (!soAbaixo || p.abaixo) && (!t || (p.nome || '').toLowerCase().includes(t) || p.produto_codigo.includes(t)))
  return (
    <div>
      <Aviso erro={erro} />
      <p className="sutil">Quando o saldo chega no estoque crítico ou abaixo, o produto entra na lista de compra direto para o estoque central, comprando até o estoque ideal. Com crítico zero, o produto não entra.</p>
      <div className="filtros-compra">
        <div><label htmlFor="busca-nivel">Produto</label><CampoBusca id="busca-nivel" value={busca} onChange={(e) => setBusca(e.target.value)} placeholder="Nome ou código de barras" /></div>
        <label className="opcao"><input type="checkbox" checked={soAbaixo} onChange={(e) => setSoAbaixo(e.target.checked)} /> Só os que precisam comprar</label>
      </div>
      {itens && visiveis.length === 0 && <p className="sutil">Nenhum produto.</p>}
      <ul className="lista">
        {visiveis.slice(0, 200).map((p) => <LinhaNivel key={`${p.produto_codigo}-${p.estoque_critico}-${p.estoque_ideal}`} p={p} salvo={(nome) => { aviso(`Níveis de ${nome} salvos.`); carregar() }} />)}
      </ul>
    </div>
  )
}

const ABAS = [['saldo', 'Saldo'], ['entrada', 'Nova entrada'], ['niveis', 'Estoque crítico'], ['historico', 'Histórico']]

export default function EstoqueCentral() {
  const [params] = useSearchParams()
  const [aba, setAba] = useState('saldo')
  const [ok, setOk] = useState('')
  const [chave, setChave] = useState(0)
  const [alerta, setAlerta] = useState(params.get('alerta') === '1')
  return (
    <section>
      <h2>Estoque central</h2>
      <AlertaValidade key={`a${chave}`} aoVer={() => { setAba('saldo'); setAlerta(true); setChave(chave + 1) }} />
      <div className="abas" role="tablist">
        {ABAS.map(([k, n]) => (
          <button key={k} role="tab" aria-selected={aba === k} className={aba === k ? 'aba ativa' : 'aba'} onClick={() => { setAba(k); setOk('') }}>{n}</button>
        ))}
      </div>
      <Aviso ok={ok} />
      {aba === 'saldo' && <Saldo key={chave} alertaInicial={alerta} aviso={(t) => { setOk(t); setChave(chave + 1) }} />}
      {aba === 'entrada' && <NovaEntrada aviso={setOk} />}
      {aba === 'niveis' && <NiveisCentral aviso={setOk} />}
      {aba === 'historico' && <Historico />}
    </section>
  )
}
