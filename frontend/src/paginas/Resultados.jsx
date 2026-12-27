import { useCallback, useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { real } from '../formatos'
import BasePerdas from './BasePerdas'
import DesempenhoPesquisa from './DesempenhoPesquisa'

// Resultados, modelo novo (27/12/2026), só para o administrador: quanto foi levado e onde esse valor está.
const ABAS = [['resumo', 'Resumo'], ['produtos', 'Produtos levados'], ['equipe', 'Equipe']]

function Resumo() {
  const [f, setF] = useState({ de: '', ate: '', mercadinho_id: '' })
  const [d, setD] = useState(null)
  const [erro, setErro] = useState('')
  const carregar = useCallback(() => {
    const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString()
    setErro('')
    api(`/prevencao/resultados${q ? `?${q}` : ''}`).then(setD).catch((e) => setErro(e.message))
  }, [f])
  useEffect(() => { carregar() }, [carregar])
  const campo = (k) => ({ value: f[k], onChange: (e) => setF({ ...f, [k]: e.target.value }) })
  return (
    <>
      <div className="filtros nao-imprimir">
        <div><label htmlFor="rs-de">De</label><input id="rs-de" type="date" {...campo('de')} /></div>
        <div><label htmlFor="rs-ate">Até</label><input id="rs-ate" type="date" {...campo('ate')} /></div>
        <div><label htmlFor="rs-merc">Mercadinho</label>
          <select id="rs-merc" {...campo('mercadinho_id')}>
            <option value="">Todos</option>
            {(d?.mercadinhos || []).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
          </select></div>
      </div>
      <Aviso erro={erro} />
      {d && (
        <>
          <div className="cartao resultado-conta" data-testid="resultado-conta">
            <div className="num"><strong>{real(d.levado)}</strong><span>levado em {d.ocorrencias} {d.ocorrencias === 1 ? 'ocorrência' : 'ocorrências'}</span></div>
            <span className="sinal" aria-hidden="true">=</span>
            <div className="num"><strong className="verde-texto">{real(d.recebido)}</strong><span>recebido</span></div>
            <span className="sinal" aria-hidden="true">+</span>
            <div className="num"><strong>{real(d.a_receber)}</strong><span>a receber de {d.pessoas_devendo} {d.pessoas_devendo === 1 ? 'pessoa' : 'pessoas'}</span></div>
            <span className="sinal" aria-hidden="true">+</span>
            <div className="num"><strong className="vermelho-texto">{real(d.perda)}</strong><span>perda definitiva</span></div>
          </div>
          <p className="sutil">Valores com a taxa de serviço, pelo dia da ocorrência. Pagamentos que entraram {f.de || f.ate ? 'neste período' : 'até hoje'}, de qualquer ocorrência: <strong>{real(d.recebido_no_periodo)}</strong>.</p>
          <h3>Por mercadinho</h3>
          {d.por_mercadinho.length === 0 ? <p className="cartao">Nenhuma ocorrência neste filtro.</p> : (
            <div className="cartao tabela-rolagem">
              <table data-testid="por-mercadinho">
                <thead><tr><th>Mercadinho</th><th className="num-dir">Levado</th><th className="num-dir">Recebido</th><th className="num-dir">A receber</th><th className="num-dir">Perda</th></tr></thead>
                <tbody>{d.por_mercadinho.map((m) => (
                  <tr key={m.mercadinho_id}><td>{m.mercadinho_nome}</td><td className="num-dir">{real(m.levado)}</td><td className="num-dir">{real(m.recebido)}</td><td className="num-dir">{real(m.a_receber)}</td><td className="num-dir">{real(m.perda)}</td></tr>
                ))}</tbody>
              </table>
            </div>
          )}
          {d.produtos.length > 0 && (
            <>
              <h3>Mais levados</h3>
              <div className="cartao tabela-rolagem">
                <table data-testid="mais-levados">
                  <thead><tr><th>Produto</th><th className="num-dir">Unidades</th><th className="num-dir">Preço de venda</th></tr></thead>
                  <tbody>{d.produtos.map((p) => <tr key={p.produto_codigo}><td>{p.produto_nome}</td><td className="num-dir">{p.quantidade}</td><td className="num-dir">{real(p.valor)}</td></tr>)}</tbody>
                </table>
              </div>
            </>
          )}
        </>
      )}
    </>
  )
}

export default function Resultados() {
  const [params, setParams] = useSearchParams()
  const aba = ABAS.some(([k]) => k === params.get('aba')) ? params.get('aba') : 'resumo'
  return (
    <section>
      <div className="cabecalho"><h2>Resultados</h2></div>
      <div className="abas nao-imprimir" role="tablist">
        {ABAS.map(([k, nome]) => (
          <button key={k} type="button" role="tab" aria-selected={aba === k} className={aba === k ? 'aba ativa' : 'aba'} onClick={() => setParams(k === 'resumo' ? {} : { aba: k }, { replace: true })}>{nome}</button>
        ))}
      </div>
      {aba === 'resumo' && <Resumo />}
      {aba === 'produtos' && <BasePerdas titulo="Produtos levados" />}
      {aba === 'equipe' && <DesempenhoPesquisa />}
    </section>
  )
}
