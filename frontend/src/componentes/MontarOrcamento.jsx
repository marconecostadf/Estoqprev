import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import Aviso from './Aviso'
import { real } from '../formatos'
import CampoBusca from './CampoBusca'

// Orçamento: arrastar o produto para uma das caixas (PC) ou tocar nos botões (celular). Preço de venda do mercadinho.
// Duas caixas: "Levou sem pagar" (é cobrado) e "Pagou no caixa" (abate do valor não pago).
// "Pagou no caixa" não aceita arrastar: o produto é escolhido numa lista (só o que foi pago e NÃO foi levado).
// O acréscimo dos Parâmetros já entra no preço de cada produto levado (preco_cobrado); o pago no caixa abate pelo
// preço normal.
// Em montagem (situação "aberto"), cada toque grava na hora. Depois de fechado (pendente), as mudanças ficam num
// rascunho e só valem ao tocar "Salvar alterações" (com motivo opcional), entrando no histórico do orçamento.
// Na ocorrência, `aoFechar` troca o "Fechar orçamento" por "Concluir ocorrência".

const LIMITE = 100 // a lista do Estoque central é grande: mostra os 100 primeiros e a busca filtra o resto
const pago = (i) => i.tipo === 'pago'
const chave = (i) => `${i.tipo || 'retirado'}:${i.produto_codigo}`
const unit = (i) => (pago(i) ? (i.preco_venda || 0) : (i.preco_cobrado ?? i.preco_venda ?? 0))
const sub = (lista) => Math.round(lista.reduce((t, i) => t + i.quantidade * unit(i), 0) * 100) / 100

function Caixa({ titulo, dica, tipo, itens, daConferencia = [], somar, excluir, testid, children }) {
  const [sobre, setSobre] = useState(false)
  const soltar = tipo !== 'pago' // na caixa do pago, escolhe-se o produto na lista
  return (
    <div className={`orc-caixa ${tipo === 'pago' ? 'pago' : ''} ${sobre ? 'sobre' : ''}`} data-testid={testid}
      onDragOver={soltar ? (e) => { e.preventDefault(); setSobre(true) } : undefined} onDragLeave={soltar ? () => setSobre(false) : undefined}
      onDrop={soltar ? (e) => { e.preventDefault(); setSobre(false); const c = e.dataTransfer.getData('text/plain'); if (c) somar(c, 1, tipo) } : undefined}>
      <h4>{titulo}</h4>
      {children}
      {itens.length === 0 && daConferencia.length === 0 && <p className="sutil">{dica}</p>}
      <ul className="mini">
        {daConferencia.map((i, k) => (
          <li key={`c${k}`} className="orc-item"><span>{i.quantidade}x {i.produto_nome} <span className="etiqueta cinza">da conferência</span></span><span>{real(i.quantidade * unit(i))}</span></li>
        ))}
        {itens.map((i) => (
          <li key={chave(i)} className="orc-item com-qtd" data-testid={tipo === 'pago' ? 'item-pago' : 'item-orcamento'}>
            <span className="orc-qtd">
              <button type="button" className="pequeno secundario" aria-label={`Tirar um ${i.produto_nome}${tipo === 'pago' ? ' pago' : ''}`} onClick={() => somar(i.produto_codigo, -1, tipo)}>−</button>
              <strong>{i.quantidade}</strong>
              <button type="button" className="pequeno secundario" aria-label={`Mais um ${i.produto_nome}${tipo === 'pago' ? ' pago' : ''}`} onClick={() => somar(i.produto_codigo, 1, tipo)}>+</button>
            </span>
            <span className="orc-nome">{i.produto_nome}</span>
            <span className="orc-valor">
              {tipo === 'pago' ? '−' : ''}{real(i.quantidade * unit(i))}
              <button type="button" className="pequeno link" aria-label={`Excluir ${i.produto_nome}${tipo === 'pago' ? ' pago' : ''}`} onClick={() => excluir(i.produto_codigo, tipo)}>Excluir</button>
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function MontarOrcamento({ orcamento, aoMudar, aoFechar, aoCancelar, rotuloFechar = 'Fechar orçamento', rotuloConfirmar = 'Confirmar e enviar para cobrança' }) {
  const o = orcamento
  const rascunho = o.situacao === 'pendente'
  const [produtos, setProdutos] = useState([])
  const [busca, setBusca] = useState('')
  const [escolheu, setEscolheu] = useState(false) // depois de escolher um produto, tocar de novo na busca limpa o campo
  const limparSeEscolheu = () => { if (escolheu) { setBusca(''); setEscolheu(false) } }
  const [erro, setErro] = useState('')
  const [confirmar, setConfirmar] = useState(false)
  const [motivo, setMotivo] = useState('')
  const [salvando, setSalvando] = useState(false)
  const [escolhaPago, setEscolhaPago] = useState('')
  const [editados, setEditados] = useState(null) // rascunho (orçamento já fechado)
  // 14/12/2026: em montagem, o + / − / Excluir mudam a tela na hora; a gravação vai por trás, uma de cada vez,
  // sempre com a lista mais recente (vários toques rápidos viram uma gravação só no fim).
  const [otimista, setOtimista] = useState(null)
  const fila = useRef(null)
  const gravando = useRef(false)
  useEffect(() => { api(`/orcamentos/${o.id}/produtos`).then(setProdutos).catch((e) => setErro(e.message)) }, [o.id])

  const daConferencia = o.itens.filter((i) => i.origem === 'conferencia')
  const manuais = editados || otimista || o.itens.filter((i) => i.origem !== 'conferencia')
  const retirados = manuais.filter((i) => !pago(i))
  const pagos = manuais.filter(pago)
  const filtrados = useMemo(() => {
    const t = busca.trim().toLowerCase()
    return t ? produtos.filter((p) => (p.produto_nome || '').toLowerCase().includes(t) || p.produto_codigo.includes(t)) : produtos
  }, [busca, produtos])
  const mostrados = filtrados.slice(0, LIMITE)
  const comPreco = useMemo(() => produtos.filter((p) => p.preco_venda != null), [produtos])

  const valorRetirado = sub(daConferencia) + sub(retirados)
  const valorAbatido = sub(pagos)
  const total = Math.max(Math.round((valorRetirado - valorAbatido) * 100) / 100, 0)
  const unidades = [...daConferencia, ...retirados].reduce((t, i) => t + i.quantidade, 0)
  const mudou = !!editados

  async function enviar() {
    gravando.current = true
    let ultimaResposta = null
    while (fila.current) {
      const lista = fila.current
      fila.current = null
      try {
        ultimaResposta = await api(`/orcamentos/${o.id}/itens`, { metodo: 'PUT', corpo: { itens: lista.map((i) => ({ produto_codigo: i.produto_codigo, quantidade: i.quantidade, tipo: i.tipo || 'retirado' })) } })
      } catch (e) {
        setErro(e.message)
        fila.current = null // volta para o que está gravado
      }
    }
    gravando.current = false
    if (ultimaResposta) aoMudar(ultimaResposta)
    setOtimista(null)
  }
  function gravar(lista) {
    setErro('')
    if (rascunho) { setEditados(lista); return }
    setOtimista(lista)
    fila.current = lista
    if (!gravando.current) enviar()
  }
  function somar(codigo, delta, tipo = 'retirado') {
    const atual = manuais.find((i) => i.produto_codigo === codigo && (i.tipo || 'retirado') === tipo)
    let lista
    if (atual) lista = manuais.map((i) => (i === atual ? { ...i, quantidade: i.quantidade + delta } : i)).filter((i) => i.quantidade > 0)
    else if (delta > 0) {
      const p = produtos.find((x) => x.produto_codigo === codigo) || {}
      lista = [...manuais, { produto_codigo: codigo, produto_nome: p.produto_nome || codigo, preco_venda: p.preco_venda || 0, preco_cobrado: tipo === 'pago' ? (p.preco_venda || 0) : (p.preco_cobrado ?? p.preco_venda ?? 0), quantidade: delta, tipo }]
    } else return
    gravar(lista)
  }
  const excluir = (codigo, tipo) => gravar(manuais.filter((i) => !(i.produto_codigo === codigo && (i.tipo || 'retirado') === tipo)))

  async function fechar() {
    setErro('')
    try {
      if (aoFechar) await aoFechar()
      else aoMudar(await api(`/orcamentos/${o.id}/fechar`, { metodo: 'POST' }))
      setConfirmar(false)
    } catch (e) { setErro(e.message) }
  }
  async function salvarAlteracoes() {
    setErro(''); setSalvando(true)
    try {
      const r = await api(`/orcamentos/${o.id}/itens`, { metodo: 'PUT', corpo: { motivo: motivo.trim() || null, itens: manuais.map((i) => ({ produto_codigo: i.produto_codigo, quantidade: i.quantidade, tipo: i.tipo || 'retirado' })) } })
      setEditados(null); setMotivo('')
      aoMudar(r)
    } catch (e) { setErro(e.message) } finally { setSalvando(false) }
  }

  return (
    <div className="orcamento">
      <div className="orc-produtos">
        <label htmlFor={`busca-orc-${o.id}`}>Produtos do Estoque central</label>
        <CampoBusca id={`busca-orc-${o.id}`} placeholder="Buscar pelo nome ou código" value={busca} autoComplete="off"
          onChange={(e) => { setBusca(e.target.value); setEscolheu(false) }} onFocus={limparSeEscolheu} onClick={limparSeEscolheu}
          aoLimpar={() => { setBusca(''); setEscolheu(false) }} />
        <p className="sutil so-pc">Arraste o produto para a caixa "Levou sem pagar", ou toque em +.</p>
        <p className="sutil">Toque <strong>+</strong> no que a pessoa levou sem pagar.</p>
        <ul className="orc-lista">
          {mostrados.map((p) => {
            const semPreco = p.preco_venda == null
            return (
              <li key={p.produto_codigo} draggable={!semPreco} data-testid="produto-orcamento"
                onDragStart={semPreco ? undefined : (e) => { setEscolheu(true); e.dataTransfer.setData('text/plain', p.produto_codigo); e.dataTransfer.effectAllowed = 'copy' }}>
                <span><strong>{p.produto_nome}</strong> <span className="sutil">{semPreco ? 'sem preço' : real(p.preco_cobrado ?? p.preco_venda)}</span></span>
                <span className="acoes">
                  <button type="button" className="pequeno" disabled={semPreco} title={semPreco ? 'Sem preço no planograma do mercadinho nem no Estoque central' : undefined}
                    aria-label={`Adicionar ${p.produto_nome}`} onClick={() => { somar(p.produto_codigo, 1); setEscolheu(true) }}>+</button>
                </span>
              </li>
            )
          })}
          {filtrados.length > LIMITE && <li className="sutil">Mostrando {LIMITE} de {filtrados.length}. Digite na busca para achar o produto.</li>}
          {produtos.length > 0 && filtrados.length === 0 && <li className="sutil">Nenhum produto com “{busca.trim()}”.</li>}
          {produtos.length === 0 && <li className="sutil">O Estoque central ainda não tem produtos. Envie os planogramas dos mercadinhos.</li>}
        </ul>
      </div>
      <div className="orc-caixas">
        <Caixa titulo="Levou sem pagar" dica="Solte aqui os produtos que a pessoa levou." tipo="retirado" testid="caixa-orcamento"
          itens={retirados} daConferencia={daConferencia} somar={somar} excluir={excluir} />
        <Caixa titulo="Pagou no caixa (desconta)" dica="Só o produto que a pessoa pagou no caixa e NÃO levou. O valor é descontado." tipo="pago" testid="caixa-pago"
          itens={pagos} somar={somar} excluir={excluir}>
          <div className="acoes escolher-pago">
            <select aria-label="Produto pago no caixa" value={escolhaPago} onChange={(e) => setEscolhaPago(e.target.value)}>
              <option value="">Escolha o produto pago…</option>
              {comPreco.map((p) => <option key={p.produto_codigo} value={p.produto_codigo}>{p.produto_nome} · {real(p.preco_venda)}</option>)}
            </select>
            <button type="button" className="pequeno" disabled={!escolhaPago} onClick={() => { somar(escolhaPago, 1, 'pago'); setEscolhaPago('') }}>Lançar pago</button>
          </div>
        </Caixa>
        <dl className="orc-resumo" data-testid="resumo-orcamento">
          <div><dt>Levou ({unidades} un)</dt><dd>{real(valorRetirado)}</dd></div>
          {valorAbatido > 0 && <div><dt>Pagou no caixa</dt><dd>−{real(valorAbatido)}</dd></div>}
          <div className="orc-total" data-testid="total-orcamento"><dt>Total a cobrar</dt><dd>{real(total)}</dd></div>
          {rascunho && o.pago > 0 && (
            <>
              <div><dt>Já pago</dt><dd>{real(o.pago)}</dd></div>
              <div><dt>Falta</dt><dd>{real(Math.max(total - o.pago, 0))}</dd></div>
            </>
          )}
        </dl>
        <Aviso erro={erro} />
        {rascunho ? (
          <div className="formulario">
            {mudou && <label>Motivo da alteração (opcional)<input value={motivo} onChange={(e) => setMotivo(e.target.value)} placeholder="ex.: a pipoca foi devolvida" /></label>}
            <div className="acoes">
              <button type="button" disabled={!mudou || salvando} onClick={salvarAlteracoes}>{salvando ? 'Salvando…' : 'Salvar alterações'}</button>
              <button type="button" className="secundario" onClick={() => { setEditados(null); setErro(''); aoCancelar?.() }}>Cancelar</button>
            </div>
            <p className="sutil">A Cobrança e a mensagem do WhatsApp se atualizam.</p>
          </div>
        ) : (
          <>
            <p className="sutil">Ao fechar, a dívida vai para a Cobrança.</p>
            {!confirmar ? (
              <button type="button" disabled={(!retirados.length && !daConferencia.length) || !!otimista} onClick={() => setConfirmar(true)}>{rotuloFechar}</button>
            ) : (
              <div className="acoes">
                <button type="button" disabled={!!otimista} onClick={fechar}>{rotuloConfirmar}</button>
                <button type="button" className="secundario" onClick={() => setConfirmar(false)}>Voltar</button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  )
}
