import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import Validade from '../componentes/Validade'
import { dataHora, dataBR, real } from '../formatos'

function FormTransferir({ item, mercadinhos, aoConcluir, aoCancelar }) {
  const vencido = item.situacao_validade === 'vencido'
  const opcoes = [
    ...(item.local === 'mercadinho' ? [{ v: 'central', t: 'Estoque central (devolução)' }] : []),
    ...(vencido ? [] : mercadinhos.filter((m) => m.id !== item.mercadinho_id).map((m) => ({
      v: m.id, t: `${m.nome}${item.sugestao?.mercadinho_id === m.id ? ` ★ pede ${item.sugestao.pedido} no planograma` : ''}`,
    }))),
  ]
  const [destino, setDestino] = useState(vencido ? 'central' : (item.sugestao?.mercadinho_id || opcoes[0]?.v || ''))
  const [qtd, setQtd] = useState(String(item.quantidade))
  const [motivo, setMotivo] = useState('')
  const [custo, setCusto] = useState('')
  const [erro, setErro] = useState('')
  const id = item.id

  async function enviar(e) {
    e.preventDefault(); setErro('')
    const corpo = {
      origem: item.local === 'central' ? { tipo: 'central', lote_id: item.id } : { tipo: 'mercadinho', registro_id: item.id },
      destino: destino === 'central' ? { tipo: 'central' } : { tipo: 'mercadinho', mercadinho_id: destino },
      quantidade: parseInt(qtd, 10),
    }
    if (motivo.trim()) corpo.motivo = motivo.trim()
    if (custo) corpo.custo_unitario = parseFloat(custo.replace(',', '.'))
    try { aoConcluir(await api('/validade/transferir', { metodo: 'POST', corpo })) } catch (err) { setErro(err.message) }
  }

  return (
    <form className="form-comprado" onSubmit={enviar} aria-label={`Transferir ${item.produto_nome}`}>
      {vencido && <p className="aviso erro">Produto vencido: só pode voltar para o estoque central.</p>}
      <div className="linha-campos">
        <div>
          <label htmlFor={`dest-${id}`}>Para</label>
          <select id={`dest-${id}`} value={destino} onChange={(e) => setDestino(e.target.value)} required>
            {opcoes.map((o) => <option key={o.v} value={o.v}>{o.t}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`qtd-${id}`}>Quantidade</label>
          <input id={`qtd-${id}`} type="number" min="1" max={item.quantidade} value={qtd} onChange={(e) => setQtd(e.target.value)} required />
        </div>
        <div>
          <label htmlFor={`mot-${id}`}>Motivo (opcional)</label>
          <input id={`mot-${id}`} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
        </div>
        {!item.custo_unitario && (
          <div>
            <label htmlFor={`custo-${id}`}>Custo por unidade (R$)</label>
            <input id={`custo-${id}`} inputMode="decimal" value={custo} onChange={(e) => setCusto(e.target.value)} required />
          </div>
        )}
      </div>
      <Aviso erro={erro} />
      <div className="acoes">
        <button type="submit" disabled={!opcoes.length}>Confirmar transferência</button>
        <button type="button" className="secundario" onClick={aoCancelar}>Cancelar</button>
      </div>
    </form>
  )
}

export default function ValidadeTransferencias() {
  const [aba, setAba] = useState('validade')
  const [filtro, setFiltro] = useState({ situacao: 'atencao', local: 'todos', mercadinho_id: '' })
  const [dados, setDados] = useState(null)
  const [historico, setHistorico] = useState(null)
  const [aberto, setAberto] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  const carregar = useCallback(() => {
    const q = new URLSearchParams({ situacao: filtro.situacao, local: filtro.local })
    if (filtro.mercadinho_id) q.set('mercadinho_id', filtro.mercadinho_id)
    api(`/validade?${q}`).then(setDados).catch((e) => setErro(e.message))
  }, [filtro])
  useEffect(() => { carregar() }, [carregar])
  useEffect(() => { if (aba === 'historico') api('/validade/transferencias').then(setHistorico).catch((e) => setErro(e.message)) }, [aba])

  const f = (k) => (e) => setFiltro({ ...filtro, [k]: e.target.value })
  const r = dados?.resumo
  return (
    <section>
      <div className="cabecalho">
        <h2>Validade e transferências</h2>
        <button className="secundario nao-imprimir" onClick={() => window.print()}>Imprimir</button>
      </div>
      <div className="abas nao-imprimir" role="tablist">
        <button role="tab" aria-selected={aba === 'validade'} className={aba === 'validade' ? 'aba ativa' : 'aba'} onClick={() => setAba('validade')}>Validade</button>
        <button role="tab" aria-selected={aba === 'historico'} className={aba === 'historico' ? 'aba ativa' : 'aba'} onClick={() => setAba('historico')}>Histórico de transferências</button>
      </div>
      <Aviso erro={erro} ok={ok} />

      {aba === 'validade' && (
        <>
          <div className="filtros nao-imprimir">
            <div>
              <label htmlFor="f-sit">Situação</label>
              <select id="f-sit" value={filtro.situacao} onChange={f('situacao')}>
                <option value="atencao">Vencidos e vencendo</option>
                <option value="vencido">Só vencidos</option>
                <option value="alerta">Só vencendo</option>
                <option value="todos">Todos</option>
              </select>
            </div>
            <div>
              <label htmlFor="f-local">Onde</label>
              <select id="f-local" value={filtro.local} onChange={f('local')}>
                <option value="todos">Mercadinhos e central</option>
                <option value="mercadinhos">Só mercadinhos</option>
                <option value="central">Só estoque central</option>
              </select>
            </div>
            <div>
              <label htmlFor="f-merc">Mercadinho</label>
              <select id="f-merc" value={filtro.mercadinho_id} onChange={f('mercadinho_id')}>
                <option value="">Todos</option>
                {(dados?.mercadinhos || []).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
              </select>
            </div>
          </div>
          {r && (
            <div className="cartao nums" data-testid="resumo-validade">
              <div className="num"><strong>{r.vencidos}</strong><span>vencidos</span></div>
              <div className="num"><strong>{r.vencendo}</strong><span>vencendo em até {r.prazo_dias} dias</span></div>
              <div className="num"><strong>{real(r.valor)}</strong><span>valor pelo custo</span></div>
            </div>
          )}
          {dados && dados.itens.length === 0 && <p className="cartao">Nenhum produto nesta situação.</p>}
          <ul className="lista">
            {(dados?.itens || []).map((i) => (
              <li key={i.id} className={`cartao sep ${i.situacao_validade}`} data-testid="item-validade">
                <div className="item">
                  <span><strong>{i.produto_nome}</strong> <span className="sutil">· {i.produto_codigo}</span></span>
                  <strong>{i.quantidade} un</strong>
                </div>
                <div><span className="etiqueta cinza">{i.mercadinho_nome}</span> {i.categoria && <span className="sutil">{i.categoria}</span>}</div>
                <Validade s={i} />
                <div className="sutil">
                  {i.custo_unitario ? `Custo ${real(i.custo_unitario)} · valor ${real(i.valor)}` : 'Sem preço na tabela do mercadinho'}
                  {i.sugestao && i.situacao_validade !== 'vencido' && ` · Sugestão: ${i.sugestao.mercadinho_nome} (pede ${i.sugestao.pedido} no planograma)`}
                </div>
                {aberto === i.id ? (
                  <FormTransferir item={i} mercadinhos={dados.mercadinhos} aoCancelar={() => setAberto(null)}
                    aoConcluir={(t) => { setAberto(null); setOk(`Transferido: ${t.quantidade} un de ${t.produto_nome}, de ${t.origem_nome} para ${t.destino_nome}.`); carregar() }} />
                ) : (
                  <div className="acoes nao-imprimir">
                    <button onClick={() => { setOk(''); setErro(''); setAberto(i.id) }}>Transferir</button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </>
      )}

      {aba === 'historico' && (
        <>
          {historico && historico.length === 0 && <p className="cartao">Nenhuma transferência ainda.</p>}
          <ul className="lista">
            {(historico || []).map((t) => (
              <li key={t.id} className="cartao" data-testid="item-transferencia">
                <div className="item"><strong>{t.produto_nome}</strong><strong>{t.quantidade} un</strong></div>
                <div>{t.origem_nome} → {t.destino_nome}</div>
                <div className="sutil">
                  Validade {t.validade ? dataBR(t.validade) : 'sem validade'} · {real(t.valor)} pelo custo · {t.motivo}
                </div>
                <div className="sutil">{dataHora(t.data)} · {t.funcionario_nome}</div>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
