import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import Validade from '../componentes/Validade'
import { dataHora, real } from '../formatos'

const ABAS = [
  ['reservada', 'A separar'],
  ['separada', 'Separadas (a enviar)'],
  ['enviada', 'Em trânsito'],
]

function quem(s) {
  if (s.situacao === 'enviada') return `Enviado por ${s.enviado_por_nome} em ${dataHora(s.enviado_em)}`
  if (s.situacao === 'separada') return `Separado por ${s.separado_por_nome} em ${dataHora(s.separado_em)}`
  return null
}

export default function Separacao() {
  const [aba, setAba] = useState('reservada')
  const [dados, setDados] = useState(null)
  const [transito, setTransito] = useState(null)
  const [marcados, setMarcados] = useState(new Set())
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [ocupado, setOcupado] = useState(false)
  // filtro por categorias: vazio = Todas; marcando uma ou mais, só os produtos delas aparecem
  const [cats, setCats] = useState(new Set())

  const carregar = useCallback(async () => {
    try {
      if (aba === 'enviada') {
        const t = await api('/separacao/transito')
        setTransito(t.total)
        setDados({ mercadinhos: t.mercadinhos, contagem: (await api('/separacao?situacao=enviada')).contagem })
      } else {
        setDados(await api(`/separacao?situacao=${aba}`))
      }
    } catch (e) { setErro(e.message) }
  }, [aba])
  useEffect(() => { setMarcados(new Set()); carregar() }, [carregar])

  const todasCategorias = [...new Set((dados?.mercadinhos || []).flatMap((g) => g.itens.map((i) => i.categoria || 'Sem categoria')))]
    .sort((a, b) => (a === 'Sem categoria') - (b === 'Sem categoria') || a.localeCompare(b))
  const daCategoria = (i) => !cats.size || cats.has(i.categoria || 'Sem categoria')
  const grupos = (dados?.mercadinhos || []).map((g) => ({ ...g, itens: g.itens.filter(daCategoria) })).filter((g) => g.itens.length)
  const itens = grupos.flatMap((g) => g.itens)
  // 13/12/2026: trocar o filtro NÃO desmarca; os checks feitos ficam até separar/enviar ou trocar de aba
  const alternarCategoria = (c) => setCats((atual) => { const n = new Set(atual); n.has(c) ? n.delete(c) : n.add(c); return n })
  const visiveis = new Set(itens.map((i) => i.id))
  const foraDoFiltro = [...marcados].filter((id) => !visiveis.has(id)).length
  const alternar = (id) => setMarcados((m) => { const n = new Set(m); n.has(id) ? n.delete(id) : n.add(id); return n })
  const marcarGrupo = (g) => setMarcados((m) => {
    const n = new Set(m)
    const todos = g.itens.every((i) => n.has(i.id))
    g.itens.forEach((i) => (todos ? n.delete(i.id) : n.add(i.id)))
    return n
  })

  async function executar(acao) {
    setErro(''); setOk(''); setOcupado(true)
    try {
      const r = await api(`/separacao/${acao}`, { metodo: 'POST', corpo: { ids: [...marcados] } })
      const verbo = acao === 'separar' ? 'separado(s)' : 'enviado(s)'
      if (r.feitos.length) setOk(`${r.feitos.length} item(ns) ${verbo}.`)
      if (r.erros.length) setErro(r.erros.map((e) => e.erro).join(' '))
      setMarcados(new Set())
      await carregar()
    } catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }

  async function desfazer(id) {
    setErro(''); setOk('')
    try { await api(`/separacao/${id}/desfazer-separacao`, { metodo: 'POST' }); await carregar() } catch (e) { setErro(e.message) }
  }

  // 27/12/2026: a transferência pedida no central fica na fila até ser enviada ou cancelada aqui
  async function cancelarTransferencia(s) {
    setErro(''); setOk('')
    try {
      await api(`/separacao/${s.id}/cancelar-transferencia`, { metodo: 'POST' })
      setOk(`Transferência cancelada: ${s.quantidade} un de ${s.produto_nome} continuam no estoque central.`)
      setMarcados((m) => { const n = new Set(m); n.delete(s.id); return n })
      await carregar()
    } catch (e) { setErro(e.message) }
  }

  const c = dados?.contagem || {}
  return (
    <section className="tela-separacao">
      <div className="cabecalho">
        <h2>Separação e envio</h2>
        <button className="secundario nao-imprimir" onClick={() => window.print()}>Imprimir</button>
      </div>
      <div className="abas nao-imprimir" role="tablist">
        {ABAS.map(([k, t]) => (
          <button key={k} role="tab" aria-selected={aba === k} className={aba === k ? 'aba ativa' : 'aba'} onClick={() => setAba(k)}>
            {t} ({c[k] ?? 0})
          </button>
        ))}
      </div>
      <Aviso erro={erro} ok={ok} />
      {todasCategorias.length > 0 && (
        <fieldset className="filtro-categorias nao-imprimir" data-testid="filtro-categorias">
          <legend>Categorias</legend>
          <label className="caixa"><input type="checkbox" checked={!cats.size} onChange={() => setCats(new Set())} /> Todas</label>
          {todasCategorias.map((c) => (
            <label key={c} className="caixa"><input type="checkbox" checked={cats.has(c)} onChange={() => alternarCategoria(c)} /> {c}</label>
          ))}
        </fieldset>
      )}
      {aba === 'enviada' && transito && (
        <div className="cartao nums" data-testid="transito">
          <div className="num"><strong>{transito.unidades}</strong><span>un em trânsito</span></div>
          <div className="num"><strong>{real(transito.valor)}</strong><span>valor pelo custo</span></div>
          <div className="num"><strong>{transito.do_central}</strong><span>do central</span></div>
          <div className="num"><strong>{transito.de_compras}</strong><span>de compras</span></div>
        </div>
      )}
      {aba !== 'enviada' && itens.length > 0 && (
        <div className="acoes nao-imprimir barra-acao">
          <span>{marcados.size} marcado(s){foraDoFiltro > 0 && <span className="sutil" data-testid="fora-filtro"> · {foraDoFiltro} em outras categorias</span>}</span>
          {aba === 'reservada' && <button disabled={!marcados.size || ocupado} onClick={() => executar('separar')}>Marcar como separado</button>}
          {aba === 'separada' && <button disabled={!marcados.size || ocupado} onClick={() => executar('enviar')}>Enviar (sai do central)</button>}
        </div>
      )}
      {dados && itens.length === 0 && <p className="cartao">Nada nesta situação.</p>}
      {grupos.map((g) => (
        <div key={g.mercadinho_id} className="cartao grupo-sep" data-testid="grupo-separacao">
          <h3>
            {aba !== 'enviada' && (
              <input type="checkbox" className="nao-imprimir" aria-label={`Marcar tudo de ${g.mercadinho_nome}`}
                checked={g.itens.every((i) => marcados.has(i.id))} onChange={() => marcarGrupo(g)} />
            )}{' '}
            {g.mercadinho_nome} {g.prioritario && <span className="etiqueta destaque">Prioritário</span>}
          </h3>
          <ul className="lista">
            {g.itens.map((s) => (
              <li key={s.id} className={`sep ${s.situacao_validade || ''}`} data-testid="item-separacao">
                <div className="item">
                  <label className="caixa">
                    {aba !== 'enviada' && (
                      <input type="checkbox" className="nao-imprimir" aria-label={`Marcar ${s.produto_nome} para ${g.mercadinho_nome}`}
                        checked={marcados.has(s.id)} onChange={() => alternar(s.id)} />
                    )}
                    <span><strong>{s.produto_nome}</strong> {s.codigo_barras && <span className="sutil">· {s.codigo_barras}</span>}</span>
                  </label>
                  <strong>{s.quantidade} un</strong>
                </div>
                <Validade s={s} />
                {s.situacao_validade === 'vencido' && (
                  <div className="aviso erro" data-testid="vencido-sep">
                    <strong>PRODUTO VENCIDO</strong> · sai do estoque central vencido
                  </div>
                )}
                {s.lote_numero && <span className="sutil" data-testid="lote-sep">Lote {s.lote_numero}</span>}
                {s.origem === 'compra' && <span className="etiqueta cinza">Compra no mercado</span>}
                {s.origem === 'transferencia' && (
                  <div className="aviso" data-testid="transferencia-sep">
                    Transferência pedida por {s.criado_por_nome} em {dataHora(s.criado_em)}
                    {s.situacao === 'reservada' && (
                      <> · <button className="link nao-imprimir" onClick={() => cancelarTransferencia(s)}>Cancelar transferência</button></>
                    )}
                  </div>
                )}
                {s.origem === 'pausa' && (
                  <div className="aviso" data-testid="pausa-sep">
                    Pausa no central: envio obrigatório · Levar {s.quantidade} un
                    {s.troca > 0 && <> · <strong>Trazer {s.troca} un de volta</strong> para o central (troca)</>}
                  </div>
                )}
                {quem(s) && <div className="sutil">{quem(s)}</div>}
                {aba === 'enviada' && <div className="sutil">Valor {real(s.valor)}</div>}
                {s.situacao === 'separada' && (
                  <button className="link nao-imprimir" onClick={() => desfazer(s.id)}>Desfazer separação</button>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  )
}
