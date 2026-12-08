import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { duracao } from '../componentes/AgendaPesquisa'
import { dataBR, doisNomes } from '../formatos'

// Desempenho na pesquisa (07/12/2026): tempo de conferência das ocorrências por funcionário.
// Só o administrador vê. Conta o trabalhado a partir de 07/12 (data em que o funcionário trabalhou),
// sem o almoço e sem a pausa de fim/início do expediente.
const porOcorrencia = (m) => (m == null ? '—' : `${String(m).replace('.', ',')} min`)
const tempo = (m) => (m == null ? '—' : duracao(m))

function Ranking({ titulo, itens, testid }) {
  return (
    <div className="cartao" data-testid={testid}>
      <h3>{titulo}</h3>
      {itens.length === 0 ? <p className="sutil">Nenhuma conferência com ocorrência no período.</p> : (
        <ol className="lista-ranking">
          {itens.map((c) => (
            <li key={c.id}>
              <strong>{porOcorrencia(c.minutos_por_ocorrencia)} por ocorrência</strong> · {c.operador_nome}
              <div className="sutil">{dataBR(c.data)} · {c.mercadinho_nome} (dia {dataBR(c.dia_conferido)}) · {c.ocorrencias} ocorrência{c.ocorrencias === 1 ? '' : 's'} em {tempo(c.minutos)}</div>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}

export default function DesempenhoPesquisa() {
  const [f, setF] = useState({ de: '', ate: '', operador_id: '' })
  const [d, setD] = useState(null)
  const [erro, setErro] = useState('')

  const carregar = useCallback(() => {
    const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v)).toString()
    setErro('')
    api(`/pesquisa-desempenho${q ? `?${q}` : ''}`).then(setD).catch((e) => setErro(e.message))
  }, [f])
  useEffect(() => { carregar() }, [carregar])
  const campo = (k) => ({ value: f[k], onChange: (e) => setF({ ...f, [k]: e.target.value }) })

  return (
    <section>
      <div className="cabecalho">
        <h2>Desempenho na pesquisa</h2>
        <button className="secundario nao-imprimir" onClick={() => window.print()}>Imprimir</button>
      </div>
      <p className="sutil">
        Tempo de conferência das ocorrências por funcionário, a partir de 07/12/2026, pela data em que ele trabalhou.
        O almoço e a pausa de fim do expediente não contam. O ranking compara o tempo por ocorrência;
        conferência sem ocorrência aparece só no histórico.
      </p>
      <div className="filtros nao-imprimir">
        <div><label htmlFor="dp-de">De</label><input id="dp-de" type="date" min="2026-12-07" {...campo('de')} /></div>
        <div><label htmlFor="dp-ate">Até</label><input id="dp-ate" type="date" min="2026-12-07" {...campo('ate')} /></div>
        <div>
          <label htmlFor="dp-func">Funcionário</label>
          <select id="dp-func" {...campo('operador_id')}>
            <option value="">Todos</option>
            {(d?.operadores || []).map((o) => <option key={o.id} value={o.id}>{doisNomes(o.nome)}</option>)}
          </select>
        </div>
      </div>
      <Aviso erro={erro} />
      {d && (
        <>
          <h3>Por funcionário</h3>
          {d.funcionarios.length === 0 ? <p className="sutil">Nenhuma conferência terminada neste período.</p> : (
            <div className="tabela-rolagem">
              <table className="tabela" data-testid="tabela-funcionarios">
                <thead><tr><th>Funcionário</th><th>Conferências</th><th>Ocorrências</th><th>Dias</th><th>Média por dia</th><th>Média por conferência</th><th>Média por ocorrência</th><th>Almoço acima de 1 h</th></tr></thead>
                <tbody>
                  {d.funcionarios.map((x) => (
                    <tr key={x.operador_id}>
                      <td>{x.operador_nome}</td><td>{x.conferencias}</td><td>{x.ocorrencias}</td><td>{x.dias_trabalhados}</td>
                      <td>{tempo(x.media_por_dia)}</td><td>{tempo(x.media_por_conferencia)}</td><td>{porOcorrencia(x.media_por_ocorrencia)}</td>
                      <td>{x.dias_almoco_longo ? <span className="etiqueta vermelho">{x.dias_almoco_longo} dia{x.dias_almoco_longo === 1 ? '' : 's'}</span> : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          <div className="grade-ranking">
            <Ranking titulo="Mais rápidas" itens={d.mais_rapidas} testid="mais-rapidas" />
            <Ranking titulo="Mais demoradas" itens={d.mais_demoradas} testid="mais-demoradas" />
          </div>

          <h3>Histórico</h3>
          {d.conferencias.length === 0 ? <p className="sutil">Nenhuma conferência neste filtro.</p> : (
            <div className="tabela-rolagem">
              <table className="tabela" data-testid="tabela-historico">
                <thead><tr><th>Data</th><th>Funcionário</th><th>Mercadinho</th><th>Dia conferido</th><th>Ocorrências</th><th>Trabalhado</th><th>Por ocorrência</th><th>Almoço no dia</th></tr></thead>
                <tbody>
                  {d.conferencias.map((c) => (
                    <tr key={c.id} data-testid="linha-desempenho">
                      <td>{dataBR(c.data)}</td><td>{c.operador_nome}</td><td>{c.mercadinho_nome}</td><td>{dataBR(c.dia_conferido)}</td>
                      <td>{c.ocorrencias}{c.situacao === 'sem_quebra' && <> <span className="etiqueta azul">Não houve quebra</span></>}</td>
                      <td>{c.direto ? 'Marcado direto' : tempo(c.minutos)}</td>
                      <td>{porOcorrencia(c.minutos_por_ocorrencia)}</td>
                      <td>
                        {c.almoco_minutos_no_dia ? duracao(c.almoco_minutos_no_dia) : '—'}
                        {c.almoco_longo && <> <span className="etiqueta vermelho">Almoço acima de 1 h</span></>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  )
}
