import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import Aviso from './Aviso'
import { real } from '../formatos'

// Orçamento: arrastar o produto para a caixa (PC) ou tocar em "+" (celular). Preço de venda do mercadinho.
// Na ocorrência, `aoFechar` troca o "Fechar orçamento" por "Concluir ocorrência".
export default function MontarOrcamento({ orcamento, aoMudar, aoFechar, rotuloFechar = 'Fechar orçamento', rotuloConfirmar = 'Confirmar e enviar para cobrança' }) {
  const [produtos, setProdutos] = useState([])
  const [busca, setBusca] = useState('')
  const [erro, setErro] = useState('')
  const [sobre, setSobre] = useState(false)
  const [confirmar, setConfirmar] = useState(false)
  const o = orcamento
  useEffect(() => { api(`/orcamentos/${o.id}/produtos`).then(setProdutos).catch((e) => setErro(e.message)) }, [o.id])

  const daConferencia = o.itens.filter((i) => i.origem === 'conferencia')
  const manuais = o.itens.filter((i) => i.origem !== 'conferencia')
  const filtrados = useMemo(() => {
    const t = busca.trim().toLowerCase()
    return t ? produtos.filter((p) => p.produto_nome.toLowerCase().includes(t) || p.produto_codigo === t) : produtos
  }, [busca, produtos])

  async function salvar(lista) {
    setErro('')
    try {
      aoMudar(await api(`/orcamentos/${o.id}/itens`, { metodo: 'PUT', corpo: { itens: lista.map((i) => ({ produto_codigo: i.produto_codigo, quantidade: i.quantidade })) } }))
    } catch (e) { setErro(e.message) }
  }
  function somar(codigo, delta) {
    const atual = manuais.find((i) => i.produto_codigo === codigo)
    let lista
    if (atual) lista = manuais.map((i) => (i.produto_codigo === codigo ? { ...i, quantidade: i.quantidade + delta } : i)).filter((i) => i.quantidade > 0)
    else if (delta > 0) lista = [...manuais, { produto_codigo: codigo, quantidade: delta }]
    else return
    salvar(lista)
  }
  async function fechar() {
    setErro('')
    try {
      if (aoFechar) await aoFechar()
      else aoMudar(await api(`/orcamentos/${o.id}/fechar`, { metodo: 'POST' }))
      setConfirmar(false)
    } catch (e) { setErro(e.message) }
  }

  return (
    <div className="orcamento">
      <div className="orc-produtos">
        <label htmlFor={`busca-orc-${o.id}`}>Produtos do mercadinho</label>
        <input id={`busca-orc-${o.id}`} placeholder="Buscar produto" value={busca} onChange={(e) => setBusca(e.target.value)} />
        <p className="sutil so-pc">Arraste o produto para a caixa ao lado, ou toque em +.</p>
        <ul className="orc-lista">
          {filtrados.map((p) => (
            <li key={p.produto_codigo} draggable data-testid="produto-orcamento"
              onDragStart={(e) => { e.dataTransfer.setData('text/plain', p.produto_codigo); e.dataTransfer.effectAllowed = 'copy' }}>
              <span><strong>{p.produto_nome}</strong> <span className="sutil">{real(p.preco_venda)}</span></span>
              <button type="button" className="pequeno" aria-label={`Adicionar ${p.produto_nome}`} onClick={() => somar(p.produto_codigo, 1)}>+</button>
            </li>
          ))}
          {produtos.length === 0 && <li className="sutil">Importe a tabela de preços deste mercadinho para ver os produtos.</li>}
        </ul>
      </div>
      <div className={`orc-caixa ${sobre ? 'sobre' : ''}`} data-testid="caixa-orcamento"
        onDragOver={(e) => { e.preventDefault(); setSobre(true) }} onDragLeave={() => setSobre(false)}
        onDrop={(e) => { e.preventDefault(); setSobre(false); const c = e.dataTransfer.getData('text/plain'); if (c) somar(c, 1) }}>
        <h4>Caixa do orçamento</h4>
        {o.itens.length === 0 && <p className="sutil">Solte aqui os produtos que a pessoa levou.</p>}
        <ul className="mini">
          {daConferencia.map((i, k) => (
            <li key={`c${k}`} className="orc-item"><span>{i.quantidade}x {i.produto_nome} <span className="etiqueta cinza">da conferência</span></span><span>{real(i.quantidade * i.preco_venda)}</span></li>
          ))}
          {manuais.map((i) => (
            <li key={i.produto_codigo} className="orc-item" data-testid="item-orcamento">
              <span className="acoes">
                <button type="button" className="pequeno secundario" aria-label={`Tirar um ${i.produto_nome}`} onClick={() => somar(i.produto_codigo, -1)}>−</button>
                <strong>{i.quantidade}</strong>
                <button type="button" className="pequeno secundario" aria-label={`Mais um ${i.produto_nome}`} onClick={() => somar(i.produto_codigo, 1)}>+</button>
                {i.produto_nome}
              </span>
              <span>{real(i.quantidade * i.preco_venda)}</span>
            </li>
          ))}
        </ul>
        <div className="orc-total" data-testid="total-orcamento">
          <span>{o.unidades} un</span><strong>{real(o.subtotal)}</strong>
        </div>
        <p className="sutil">Ao fechar, entra o acréscimo dos Parâmetros e a dívida vai para a Cobrança.</p>
        <Aviso erro={erro} />
        {!confirmar ? (
          <button type="button" disabled={!o.itens.length} onClick={() => setConfirmar(true)}>{rotuloFechar}</button>
        ) : (
          <div className="acoes">
            <button type="button" onClick={fechar}>{rotuloConfirmar}</button>
            <button type="button" className="secundario" onClick={() => setConfirmar(false)}>Voltar</button>
          </div>
        )}
      </div>
    </div>
  )
}
