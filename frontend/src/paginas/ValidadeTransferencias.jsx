import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import Validade from '../componentes/Validade'
import { avisoTransferencia, dataHora, dataBR, real } from '../formatos'

// 27/12/2026: do central, o que já está em transferência na Separação e envio não pode ser transferido de novo
const livreDe = (item) => Math.max(0, item.quantidade - (item.em_transferencia || 0))

function FormTransferir({ item, mercadinhos, aoConcluir, aoCancelar }) {
  const vencido = item.situacao_validade === 'vencido'
  // vencido do mercadinho só volta para o central; vencido do central pode ir para qualquer mercadinho
  const soCentral = vencido && item.local === 'mercadinho'
  const opcoes = [
    ...(item.local === 'mercadinho' ? [{ v: 'central', t: 'Estoque central (devolução)' }] : []),
    ...(soCentral ? [] : mercadinhos.filter((m) => m.id !== item.mercadinho_id).map((m) => ({
      v: m.id, t: `${m.nome}${item.sugestao?.mercadinho_id === m.id ? ` ★ pede ${item.sugestao.pedido} no planograma` : ''}`,
    }))),
  ]
  const [destino, setDestino] = useState(soCentral ? 'central' : (item.sugestao?.mercadinho_id || opcoes[0]?.v || ''))
  const livre = livreDe(item)
  const [qtd, setQtd] = useState(String(livre))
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
      {vencido && (
        <p className="aviso erro">
          {soCentral ? 'Produto vencido: só pode voltar para o estoque central.' : `Atenção: este lote venceu em ${dataBR(item.validade)}.`}
        </p>
      )}
      {item.local === 'central' && (
        <p className="sutil">Entra na Separação e envio agora. Só sai do central e conta como transferido quando for enviado.</p>
      )}
      <div className="linha-campos">
        <div>
          <label htmlFor={`dest-${id}`}>Para</label>
          <select id={`dest-${id}`} value={destino} onChange={(e) => setDestino(e.target.value)} required>
            {opcoes.map((o) => <option key={o.v} value={o.v}>{o.t}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor={`qtd-${id}`}>Quantidade</label>
          <input id={`qtd-${id}`} type="number" min="1" max={livre} value={qtd} onChange={(e) => setQtd(e.target.value)} required />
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

function FormPausa({ item, prioritario, aoConcluir, aoCancelar }) {
  const livre = livreDe(item)
  const [qtd, setQtd] = useState(String(livre))
  const [motivo, setMotivo] = useState('')
  const [custo, setCusto] = useState('')
  const [erro, setErro] = useState('')
  const id = item.id

  async function enviar(e) {
    e.preventDefault(); setErro('')
    const corpo = {
      origem: item.local === 'central' ? { tipo: 'central', lote_id: item.id } : { tipo: 'mercadinho', registro_id: item.id },
      quantidade: parseInt(qtd, 10),
    }
    if (motivo.trim()) corpo.motivo = motivo.trim()
    if (custo) corpo.custo_unitario = parseFloat(custo.replace(',', '.'))
    try { aoConcluir(await api('/validade/pausa', { metodo: 'POST', corpo })) } catch (err) { setErro(err.message) }
  }

  return (
    <form className="form-comprado" onSubmit={enviar} aria-label={`Pausa no central ${item.produto_nome}`}>
      <p className="sutil">
        Fica em pausa no estoque central e vai <strong>obrigatoriamente para {prioritario.nome}</strong> na próxima lista
        de compra. Se {prioritario.nome} não precisar de tudo, o app monta a troca: leva estes e traz de lá o mesmo produto
        para o central.
      </p>
      <div className="linha-campos">
        <div>
          <label htmlFor={`pqtd-${id}`}>Quantidade</label>
          <input id={`pqtd-${id}`} type="number" min="1" max={livre} value={qtd} onChange={(e) => setQtd(e.target.value)} required />
        </div>
        <div>
          <label htmlFor={`pmot-${id}`}>Motivo (opcional)</label>
          <input id={`pmot-${id}`} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
        </div>
        {!item.custo_unitario && (
          <div>
            <label htmlFor={`pcusto-${id}`}>Custo por unidade (R$)</label>
            <input id={`pcusto-${id}`} inputMode="decimal" value={custo} onChange={(e) => setCusto(e.target.value)} required />
          </div>
        )}
      </div>
      <Aviso erro={erro} />
      <div className="acoes">
        <button type="submit">Confirmar pausa</button>
        <button type="button" className="secundario" onClick={aoCancelar}>Cancelar</button>
      </div>
    </form>
  )
}

const SITUACAO_PENDENTE = { reservada: 'A separar', separada: 'Separada (a enviar)' }

const SITUACAO_PAUSA = { reservada: 'Na lista de compra (a separar)', separada: 'Separada (a enviar)' }

export default function ValidadeTransferencias() {
  const [aba, setAba] = useState('validade')
  const [filtro, setFiltro] = useState({ situacao: 'atencao', local: 'todos', mercadinho_id: '' })
  const [dados, setDados] = useState(null)
  const [historico, setHistorico] = useState(null)
  const [pendentes, setPendentes] = useState([])
  const [aberto, setAberto] = useState(null)
  const [pausas, setPausas] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  const carregar = useCallback(() => {
    const q = new URLSearchParams({ situacao: filtro.situacao, local: filtro.local })
    if (filtro.mercadinho_id) q.set('mercadinho_id', filtro.mercadinho_id)
    api(`/validade?${q}`).then(setDados).catch((e) => setErro(e.message))
  }, [filtro])
  useEffect(() => { carregar() }, [carregar])
  const carregarHistorico = useCallback(() => {
    api('/validade/transferencias').then(setHistorico).catch((e) => setErro(e.message))
    api('/validade/transferencias/pendentes').then(setPendentes).catch((e) => setErro(e.message))
  }, [])
  useEffect(() => { if (aba === 'historico') carregarHistorico() }, [aba, carregarHistorico])
  const carregarPausas = useCallback(() => { api('/validade/pausas').then(setPausas).catch((e) => setErro(e.message)) }, [])
  useEffect(() => { if (aba === 'pausas') carregarPausas() }, [aba, carregarPausas])

  async function cancelarTransferencia(t) {
    setErro(''); setOk('')
    try {
      await api(`/separacao/${t.id}/cancelar-transferencia`, { metodo: 'POST' })
      setOk(`Transferência cancelada: ${t.quantidade} un de ${t.produto_nome} continuam no estoque central.`)
      carregarHistorico(); carregar()
    } catch (e) { setErro(e.message) }
  }

  async function cancelarPausa(p) {
    setErro(''); setOk('')
    try {
      await api(`/validade/pausas/${p.id}/cancelar`, { metodo: 'POST' })
      setOk(`Pausa cancelada: ${p.quantidade} un de ${p.produto_nome} entraram no saldo do estoque central.`)
      carregarPausas()
    } catch (e) { setErro(e.message) }
  }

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
        <button role="tab" aria-selected={aba === 'pausas'} className={aba === 'pausas' ? 'aba ativa' : 'aba'} onClick={() => setAba('pausas')}>Em pausa no central</button>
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
                  {i.sugestao && (i.local === 'central' || i.situacao_validade !== 'vencido') && ` · Sugestão: ${i.sugestao.mercadinho_nome} (pede ${i.sugestao.pedido} no planograma)`}
                </div>
                {i.em_transferencia > 0 && (
                  <div className="aviso" data-testid="em-transferencia">
                    {i.em_transferencia} un em transferência, aguardando a Separação e envio
                  </div>
                )}
                {aberto === `pausa-${i.id}` ? (
                  <FormPausa item={i} prioritario={dados.prioritario} aoCancelar={() => setAberto(null)}
                    aoConcluir={(p) => { setAberto(null); setOk(`Em pausa no central: ${p.quantidade} un de ${p.produto_nome}, para ${p.destino_nome} na próxima lista de compra.`); carregar() }} />
                ) : aberto === i.id ? (
                  <FormTransferir item={i} mercadinhos={dados.mercadinhos} aoCancelar={() => setAberto(null)}
                    aoConcluir={(t) => { setAberto(null); setOk(avisoTransferencia(t)); carregar() }} />
                ) : livreDe(i) > 0 && (
                  <div className="acoes nao-imprimir">
                    <button onClick={() => { setOk(''); setErro(''); setAberto(i.id) }}>Transferir</button>
                    {i.situacao_validade === 'alerta' && dados.prioritario && i.mercadinho_id !== dados.prioritario.id && (
                      <button className="secundario" onClick={() => { setOk(''); setErro(''); setAberto(`pausa-${i.id}`) }}>
                        Pausa no central → {dados.prioritario.nome}
                      </button>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        </>
      )}

      {aba === 'pausas' && (
        <>
          <p className="sutil">
            Produtos com validade próxima guardados no estoque central para {pausas?.prioritario?.nome || 'o mercadinho prioritário'}.
            Eles não entram no saldo do central e vão obrigatoriamente na próxima lista de compra.
          </p>
          {pausas && pausas.pausas.length === 0 && <p className="cartao">Nada em pausa no estoque central.</p>}
          <ul className="lista">
            {(pausas?.pausas || []).map((p) => (
              <li key={p.id} className="cartao sep alerta" data-testid="item-pausa">
                <div className="item"><strong>{p.produto_nome}</strong><strong>{p.quantidade} un</strong></div>
                <div>{p.origem_nome} → em pausa → {p.destino_nome}</div>
                <Validade s={p} />
                <div className="sutil">{real(p.valor)} pelo custo · {p.motivo} · {dataHora(p.criado_em)} · {p.funcionario_nome}</div>
                {p.separacao_situacao ? (
                  <div className="aviso">
                    {SITUACAO_PAUSA[p.separacao_situacao] || p.separacao_situacao}: levar {p.quantidade} un
                    {p.troca > 0 ? `, trazer ${p.troca} un de volta (troca)` : ''}
                  </div>
                ) : <div className="sutil">Aguardando a próxima lista de compra.</div>}
                {p.separacao_situacao !== 'separada' && (
                  <div className="acoes nao-imprimir">
                    <button className="secundario" onClick={() => cancelarPausa(p)}>Cancelar pausa (volta ao saldo do central)</button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        </>
      )}

      {aba === 'historico' && (
        <>
          {pendentes.length > 0 && (
            <>
              <h3>Aguardando envio</h3>
              <p className="sutil">Estão na Separação e envio. Só contam como transferidas depois de enviadas.</p>
              <ul className="lista">
                {pendentes.map((t) => (
                  <li key={t.id} className="cartao sep alerta" data-testid="transferencia-pendente">
                    <div className="item"><strong>{t.produto_nome}</strong><strong>{t.quantidade} un</strong></div>
                    <div>Estoque central → {t.mercadinho_nome} <span className="etiqueta cinza">{SITUACAO_PENDENTE[t.situacao]}</span></div>
                    <div className="sutil">Validade {t.validade ? dataBR(t.validade) : 'sem validade'} · {t.motivo}</div>
                    <div className="sutil">Pedida em {dataHora(t.criado_em)} · {t.criado_por_nome}</div>
                    {t.situacao === 'reservada' && (
                      <div className="acoes nao-imprimir">
                        <button className="secundario" onClick={() => cancelarTransferencia(t)}>Cancelar transferência</button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
              <h3>Concluídas</h3>
            </>
          )}
          {historico && historico.length === 0 && <p className="cartao">Nenhuma transferência ainda.</p>}
          <ul className="lista">
            {(historico || []).map((t) => (
              <li key={t.id} className="cartao" data-testid="item-transferencia">
                <div className="item"><strong>{t.produto_nome}</strong><strong>{t.quantidade} un</strong></div>
                <div>{t.origem_nome} → {t.destino_nome}</div>
                <div className="sutil">
                  Validade {t.validade ? dataBR(t.validade) : 'sem validade'} · {real(t.valor)} pelo custo · {t.motivo}
                </div>
                <div className="sutil">{dataHora(t.data)} · {t.funcionario_nome}{t.enviado_por_nome ? ` · enviado por ${t.enviado_por_nome}` : ''}</div>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  )
}
