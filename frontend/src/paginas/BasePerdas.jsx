import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { dataHora, real } from '../formatos'
import CampoBusca from '../componentes/CampoBusca'
import Verificacao from '../componentes/Verificacao'

// Base de perdas (05/12/2026): os produtos levados sem pagar nas ocorrências concluídas.
// Ficam na base até a dívida ser quitada inteira; orçamento cancelado vira perda definitiva.
const ABAS = [
  { chave: 'base', nome: 'Na base', dica: 'Produtos de ocorrências com dívida ainda em aberto.' },
  { chave: 'definitiva', nome: 'Perda definitiva', dica: 'Orçamento cancelado: a cobrança foi desistida.' },
  { chave: 'saiu', nome: 'Recebidos', dica: 'A dívida foi paga na totalidade e os produtos saíram da base.' },
]

function lembrado(chave, padrao) {
  try {
    const v = sessionStorage.getItem(`basePerdas.${chave}`)
    if (!v) return padrao
    const x = JSON.parse(v)
    return typeof padrao === 'object' ? { ...padrao, ...x } : x
  } catch { return padrao }
}
function guardar(chave, valor) {
  try { sessionStorage.setItem(`basePerdas.${chave}`, JSON.stringify(valor)) } catch { /* sem sessão */ }
}

export default function BasePerdas({ titulo = 'Base de perdas' }) {
  // 14/12/2026: filtros guardados na sessão, para voltar da ocorrência no mesmo ponto
  const [f, setF] = useState(() => lembrado('filtro', { situacao: 'base', mercadinho_id: '', verificacao: '', de: '', ate: '', busca: '' }))
  const [ver, setVer] = useState(() => lembrado('ver', 'ocorrencias'))
  useEffect(() => { guardar('filtro', f); guardar('ver', ver) }, [f, ver])
  const [d, setD] = useState(null)
  const [erro, setErro] = useState('')

  const carregar = useCallback(() => {
    const q = new URLSearchParams()
    for (const k of ['situacao', 'mercadinho_id', 'verificacao', 'de', 'ate']) if (f[k]) q.set(k, f[k])
    if (f.busca.trim()) q.set('busca', f.busca.trim())
    setErro('')
    api(`/perdas?${q}`).then(setD).catch((e) => setErro(e.message))
  }, [f])
  useEffect(() => { carregar() }, [carregar])

  const campo = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const aba = ABAS.find((a) => a.chave === f.situacao)
  return (
    <section>
      <div className="cabecalho">
        <h2>{titulo}</h2>
        <button className="secundario nao-imprimir" onClick={() => window.print()}>Imprimir</button>
      </div>
      <div className="abas nao-imprimir" role="tablist">
        {ABAS.map((a) => {
          const t = d?.totais?.[a.chave]
          return (
            <button key={a.chave} type="button" role="tab" aria-selected={f.situacao === a.chave}
              className={f.situacao === a.chave ? 'aba ativa' : 'aba'} onClick={() => setF({ ...f, situacao: a.chave })}>
              {a.nome}{t ? ` · ${t.unidades} un · ${real(t.valor)}` : ''}
            </button>
          )
        })}
      </div>
      <p className="sutil">{aba.dica} O valor é pelo preço de venda, sem o acréscimo da cobrança.</p>
      <div className="filtros nao-imprimir">
        <div>
          <label htmlFor="bp-merc">Mercadinho</label>
          <select id="bp-merc" value={f.mercadinho_id} onChange={campo('mercadinho_id')}>
            <option value="">Todos</option>
            {(d?.mercadinhos || []).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="bp-verif">Verificação</label>
          <select id="bp-verif" value={f.verificacao} onChange={campo('verificacao')}>
            <option value="">Todos</option>
            <option value="verificado">Verificado</option>
            <option value="a_verificar">A verificar</option>
            <option value="parcial">Verificado em parte</option>
          </select>
        </div>
        <div><label htmlFor="bp-de">De</label><input id="bp-de" type="date" value={f.de} onChange={campo('de')} /></div>
        <div><label htmlFor="bp-ate">Até</label><input id="bp-ate" type="date" value={f.ate} onChange={campo('ate')} /></div>
        <div><label htmlFor="bp-busca">Produto</label><CampoBusca id="bp-busca" placeholder="Nome ou código" value={f.busca} onChange={campo('busca')} /></div>
        <div>
          <label htmlFor="bp-ver">Ver</label>
          <select id="bp-ver" value={ver} onChange={(e) => setVer(e.target.value)}>
            <option value="ocorrencias">Por ocorrência</option>
            <option value="produtos">Somado por produto</option>
          </select>
        </div>
      </div>
      <Aviso erro={erro} />
      {d && (d.linhas.length === 0 ? <p className="sutil" data-testid="perdas-vazia">Nenhum produto aqui.</p> : ver === 'produtos' ? (
        <table data-testid="perdas-produtos">
          <thead><tr><th>Produto</th><th>Quantidade</th><th>Valor</th></tr></thead>
          <tbody>
            {d.produtos.map((p) => (
              <tr key={p.produto_codigo}><td>{p.produto_nome} <span className="sutil">{p.produto_codigo}</span></td><td>{p.quantidade}</td><td>{real(p.valor)}</td></tr>
            ))}
          </tbody>
        </table>
      ) : (
        <table data-testid="perdas-linhas">
          <thead><tr><th>Ocorrência</th><th>Mercadinho</th><th>Quem</th><th>Produto</th><th>Qtd</th><th>Valor</th><th>{f.situacao === 'base' ? 'Falta pagar' : f.situacao === 'saiu' ? 'Recebido em' : 'Saiu em'}</th></tr></thead>
          <tbody>
            {d.linhas.map((l, k) => (
              <tr key={k}>
                <td><Link to={`/ocorrencias?id=${l.ocorrencia_id}`} state={{ voltar: true, rotulo: `Voltar para ${titulo === 'Base de perdas' ? 'a Base de perdas' : 'Resultados'}` }}>#{l.numero}</Link> <span className="sutil">{dataHora(l.data_hora)}</span></td>
                <td>{l.mercadinho_nome}</td>
                <td>{l.pessoa_rotulo}</td>
                <td>{l.produto_nome} <Verificacao situacao={l.verificacao} verificado={l.verificado} quantidade={l.quantidade} /></td>
                <td>{l.quantidade}</td>
                <td>{real(l.valor)}</td>
                <td>{f.situacao === 'base' ? real(l.saldo) : (l.saiu_em ? dataHora(l.saiu_em) : '')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
    </section>
  )
}
