import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { dataHora, real } from '../formatos'

const MOTIVOS = { quebra: 'Quebra', furto: 'Evento', furto_pendente: 'Evento/pendente', recuperado: 'Recuperado', perda: 'Perda', sobra: 'Sobra', troca: 'Troca' }
const sinal = (n) => (n > 0 ? `+${n}` : String(n))

export default function CriticaPerdas() {
  const [f, setF] = useState({ onde: 'todos', de: '', ate: '', motivo: '', direcao: '', funcionario_id: '' })
  const [d, setD] = useState(null)
  const [erro, setErro] = useState('')

  const carregar = useCallback(() => {
    const q = new URLSearchParams()
    if (f.onde === 'central' || f.onde === 'mercadinhos') q.set('local', f.onde)
    else if (f.onde !== 'todos') { q.set('local', 'mercadinhos'); q.set('mercadinho_id', f.onde) }
    for (const k of ['de', 'ate', 'motivo', 'direcao', 'funcionario_id']) if (f[k]) q.set(k, f[k])
    const s = q.toString()
    api(`/critica${s ? `?${s}` : ''}`).then(setD).catch((e) => setErro(e.message))
  }, [f])
  useEffect(() => { carregar() }, [carregar])

  const campo = (k) => (e) => setF({ ...f, [k]: e.target.value })
  const r = d?.resumo
  return (
    <section>
      <div className="cabecalho">
        <h2>Crítica de quebra e divergência</h2>
        <button className="secundario nao-imprimir" onClick={() => window.print()}>Imprimir</button>
      </div>
      <div className="filtros nao-imprimir">
        <div>
          <label htmlFor="c-onde">Onde</label>
          <select id="c-onde" value={f.onde} onChange={campo('onde')}>
            <option value="todos">Mercadinhos e central</option>
            <option value="mercadinhos">Só mercadinhos</option>
            <option value="central">Só estoque central</option>
            {(d?.mercadinhos || []).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
          </select>
        </div>
        <div><label htmlFor="c-de">De</label><input id="c-de" type="date" value={f.de} onChange={campo('de')} /></div>
        <div><label htmlFor="c-ate">Até</label><input id="c-ate" type="date" value={f.ate} onChange={campo('ate')} /></div>
        <div>
          <label htmlFor="c-motivo">Motivo</label>
          <select id="c-motivo" value={f.motivo} onChange={campo('motivo')}>
            <option value="">Todos</option>
            {Object.entries(MOTIVOS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="c-dir">Divergência</label>
          <select id="c-dir" value={f.direcao} onChange={campo('direcao')}>
            <option value="">Para mais e para menos</option>
            <option value="falta">Só para menos (faltou)</option>
            <option value="sobra">Só para mais (sobrou)</option>
          </select>
        </div>
        <div>
          <label htmlFor="c-func">Funcionário</label>
          <select id="c-func" value={f.funcionario_id} onChange={campo('funcionario_id')}>
            <option value="">Todos</option>
            {(d?.funcionarios || []).map((x) => <option key={x.id} value={x.id}>{x.nome}</option>)}
          </select>
        </div>
      </div>
      <Aviso erro={erro} />
      {r && (
        <div className="cartao nums" data-testid="resumo-critica">
          <div className="num"><strong>{r.unidades_perdidas}</strong><span>un perdidas</span></div>
          <div className="num"><strong>{real(r.valor_perdido)}</strong><span>perdido pelo custo</span></div>
          {['quebra', 'furto', 'furto_pendente', 'recuperado', 'perda'].filter((m) => d.totais[m]).map((m) => (
            <div className="num" key={m}><strong>{real(d.totais[m].valor)}</strong><span>{MOTIVOS[m]} ({d.totais[m].unidades} un)</span></div>
          ))}
          <div className="num"><strong>{r.unidades_sobra}</strong><span>un sobrando ({real(r.valor_sobra)})</span></div>
          <div className="num"><strong>{real(r.diferenca_trocas)}</strong><span>diferença nas trocas</span></div>
        </div>
      )}
      {d && d.linhas.length === 0 && <p className="cartao">Nenhuma divergência com estes filtros.</p>}
      {d && d.linhas.length > 0 && (
        <div className="cartao tabela-rolagem">
          <table>
            <thead>
              <tr><th>Data</th><th>Onde</th><th>Produto</th><th>Motivo</th><th>Qtd</th><th>Valor (custo)</th><th>Sistema / contado</th><th>Contou</th></tr>
            </thead>
            <tbody>
              {d.linhas.map((l) => (
                <tr key={l.id} data-testid="linha-critica">
                  <td>{dataHora(l.finalizada_em)}</td>
                  <td>{l.local_nome}</td>
                  <td>{l.produto_nome}</td>
                  <td>{l.motivo_nome}</td>
                  <td className={`num-dir ${l.quantidade < 0 ? 'negativo' : ''}`}>{sinal(l.quantidade)}</td>
                  <td className={`num-dir ${l.valor < 0 ? 'negativo' : ''}`}>{real(l.valor)}</td>
                  <td className="num-dir">{l.quantidade_sistema} / {l.quantidade_contada}</td>
                  <td>{l.contado_por_nome}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {d?.trocas?.length > 0 && (
        <div className="cartao">
          <h3>Trocas</h3>
          <ul className="mini">
            {d.trocas.map((t) => (
              <li key={t.id} data-testid="troca-critica">
                {t.mercadinho_nome || 'Estoque central'}: {t.quantidade} un de <strong>{t.falta_produto_nome}</strong> trocado por <strong>{t.sobra_produto_nome}</strong>
                <span className="sutil"> · diferença {real(t.diferenca_valor)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
