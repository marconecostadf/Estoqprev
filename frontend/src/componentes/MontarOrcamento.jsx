import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import Aviso from './Aviso'
import { real } from '../formatos'
import CampoBusca from './CampoBusca'

// Orçamento: arrastar o produto para uma das caixas (PC) ou tocar nos botões (celular). Preço de venda do mercadinho.
// Duas caixas: "Levou sem pagar" (é cobrado) e "Pagou no caixa" (abate do valor não pago).
// 14/12/2026: "Pagou no caixa" também recebe o produto arrastado da lista (sem o campo de escolha dentro da caixa).
// No celular, que não arrasta, cada produto da lista tem o botão "Pagou" (só o que foi pago e NÃO foi levado).
// O acréscimo dos Parâmetros já entra no preço de cada produto levado (preco_cobrado); o pago no caixa abate pelo
// preço normal.
// 23/12/2026: em cada produto levado e no total, o valor original de venda (sem acréscimo) aparece antes do valor a
// cobrar. Só nesta tela interna: a Cobrança, a mensagem e o PDF continuam só com o valor a cobrar.
// Em montagem (situação "aberto"), cada toque grava na hora. Depois de fechado (pendente), as mudanças ficam num
// rascunho e só valem ao tocar "Salvar alterações" (com motivo opcional), entrando no histórico do orçamento.
// Na ocorrência, `aoFechar` troca o "Fechar orçamento" por "Concluir ocorrência".

const LIMITE = 100 // a lista do Estoque central é grande: mostra os 100 primeiros e a busca filtra o resto
const pago = (i) => i.tipo === 'pago'
const chave = (i) => `${i.tipo || 'retirado'}:${i.produto_codigo}`
const unit = (i) => (pago(i) ? (i.preco_venda || 0) : (i.preco_cobrado ?? i.preco_venda ?? 0))
const sub = (lista) => Math.round(lista.reduce((t, i) => t + i.quantidade * unit(i), 0) * 100) / 100
const subOriginal = (lista) => Math.round(lista.reduce((t, i) => t + i.quantidade * (i.preco_venda || 0), 0) * 100) / 100

/** Valor original de venda e, depois, o valor a cobrar. */
function Valores({ original, cobrar }) {
  return (
    <span className="orc-valores">
      <span className="sutil">Original <span>{real(original)}</span></span>
      <span>A cobrar <strong>{real(cobrar)}</strong></span>
    </span>
  )
}

function Caixa({ titulo, dica, tipo, itens, daConferencia = [], somar, excluir, testid, children }) {
  const [sobre, setSobre] = useState(false)
  return (
    <div className={`orc-caixa ${tipo === 'pago' ? 'pago' : ''} ${sobre ? 'sobre' : ''}`} data-testid={testid}
      onDragOver={(e) => { e.preventDefault(); setSobre(true) }} onDragLeave={() => setSobre(false)}
      onDrop={(e) => { e.preventDefault(); setSobre(false); const c = e.dataTransfer.getData('text/plain'); if (c) somar(c, 1, tipo) }}>
      <h4>{titulo}</h4>
      {children}
      {itens.length === 0 && daConferencia.length === 0 && <p className="sutil">{dica}</p>}
      <ul className="mini">
        {daConferencia.map((i, k) => (
          <li key={`c${k}`} className="orc-item"><span>{i.quantidade}x {i.produto_nome} <span className="etiqueta cinza">da conferência</span></span><Valores original={i.quantidade * (i.preco_venda || 0)} cobrar={i.quantidade * unit(i)} /></li>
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
              {tipo === 'pago' && <>−{real(i.quantidade * unit(i))}</>}
              <button type="button" className="pequeno link" aria-label={`Excluir ${i.produto_nome}${tipo === 'pago' ? ' pago' : ''}`} onClick={() => excluir(i.produto_codigo, tipo)}>Excluir</button>
            </span>
            {tipo !== 'pago' && <Valores original={i.quantidade * (i.preco_venda || 0)} cobrar={i.quantidade * unit(i)} />}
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

  const valorRetirado = sub(daConferencia) + sub(retirados)
  const valorAbatido = sub(pagos)
  const total = Math.max(Math.round((valorRetirado - valorAbatido) * 100) / 100, 0)
  const originalRetirado = subOriginal(daConferencia) + subOriginal(retirados)
  const totalOriginal = Math.max(Math.round((originalRetirado - valorAbatido) * 100) / 100, 0)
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
        <p className="sutil so-pc">Arraste o produto para "Levou sem pagar" ou para "Pagou no caixa".</p>
        <p className="sutil so-cel">Toque <strong>+</strong> no que a pessoa levou sem pagar e <strong>Pagou</strong> no que ela pagou no caixa e não levou.</p>
        <ul className="orc-lista">
          {mostrados.map((p) => {
            const semPreco = p.preco_venda == null
            return (
              <li key={p.produto_codigo} draggable={!semPreco} data-testid="produto-orcamento"
                onDragStart={semPreco ? undefined : (e) => { setEscolheu(true); e.dataTransfer.setData('text/plain', p.produto_codigo); e.dataTransfer.effectAllowed = 'copy' }}>
                <span><strong>{p.produto_nome}</strong> {semPreco ? <span className="sutil">sem preço</span> : <Valores original={p.preco_venda} cobrar={p.preco_cobrado ?? p.preco_venda} />}</span>
                <span className="acoes">
                  <button type="button" className="pequeno" disabled={semPreco} title={semPreco ? 'Sem preço no planograma do mercadinho nem no Estoque central' : undefined}
                    aria-label={`Adicionar ${p.produto_nome}`} onClick={() => { somar(p.produto_codigo, 1); setEscolheu(true) }}>+</button>
                  <button type="button" className="pequeno secundario so-cel" disabled={semPreco}
                    aria-label={`Pagou no caixa ${p.produto_nome}`} onClick={() => { somar(p.produto_codigo, 1, 'pago'); setEscolheu(true) }}>Pagou</button>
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
        <Caixa titulo="Pagou no caixa (desconta)" dica="Solte aqui só o produto que a pessoa pagou no caixa e NÃO levou. O valor é descontado." tipo="pago" testid="caixa-pago"
          itens={pagos} somar={somar} excluir={excluir} />
        <dl className="orc-resumo" data-testid="resumo-orcamento">
          <div className="orc-colunas sutil"><dt /><dd>Valor original</dd><dd>A cobrar</dd></div>
          <div className="orc-colunas"><dt>Levou ({unidades} un)</dt><dd>{real(originalRetirado)}</dd><dd>{real(valorRetirado)}</dd></div>
          {valorAbatido > 0 && <div className="orc-colunas"><dt>Pagou no caixa</dt><dd>−{real(valorAbatido)}</dd><dd>−{real(valorAbatido)}</dd></div>}
          <div className="orc-colunas orc-total" data-testid="total-orcamento"><dt>Total</dt><dd data-testid="total-original">{real(totalOriginal)}</dd><dd data-testid="total-cobrar">{real(total)}</dd></div>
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
