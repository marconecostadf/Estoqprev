import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import Validade from '../componentes/Validade'
import { dataBR, dataHora, real } from '../formatos'

// Resumo no fim da lista: o que entrou, mudou ou saiu em relação à lista anterior, o que vem do central
// e o que pode ser transferido pela validade.
function ResumoGeracao({ g, separacoes }) {
  const r = g.resumo || {}
  const m = g.mudancas
  if (!m) return null
  const unCentral = separacoes.reduce((n, grupo) => n + grupo.itens.reduce((k, i) => k + i.quantidade, 0), 0)
  const linha = (rotulo, n, itens, texto, teste) => (
    <details className="resumo-linha" data-testid={teste}>
      <summary><span>{rotulo}</span><strong>{n}</strong></summary>
      {itens.length > 0 ? <ul className="mini">{itens.map((i) => <li key={i.codigo}>{texto(i)}</li>)}</ul>
        : <p className="sutil">Nenhum.</p>}
    </details>
  )
  return (
    <section className="cartao resumo-geracao" aria-label="Resumo da geração">
      <h3>Resumo da geração</h3>
      {!m.tinha_lista_anterior && <p className="sutil">Primeira lista: todos os produtos contam como incluídos.</p>}
      {linha('Produtos incluídos', r.produtos_incluidos, m.incluidos, (i) => `${i.nome}: ${i.quantidade} un`, 'resumo-incluidos')}
      {linha('Produtos alterados', r.produtos_alterados, m.alterados, (i) => `${i.nome}: ${i.antes} → ${i.depois} un`, 'resumo-alterados')}
      {linha('Saíram da lista', r.produtos_sairam, m.sairam, (i) => `${i.nome} (tinha ${i.quantidade} un)`, 'resumo-sairam')}
      <div className="resumo-linha" data-testid="resumo-central">
        <span>Trazidos do estoque central</span><strong>{r.produtos_do_central ?? 0} produto(s) · {unCentral} un</strong>
      </div>
      <div className="resumo-linha" data-testid="resumo-transferir">
        <span>Para transferir pela validade</span>
        <strong>{r.transferir_validade_produtos ?? 0} produto(s) · {r.transferir_validade_unidades ?? 0} un</strong>
      </div>
      {r.transferir_validade_produtos > 0 && <p className="sutil">Veja na tela <Link to="/validade">Validade e transferências</Link>.</p>}
    </section>
  )
}

// Histórico: a lista de cada mercadinho, uma por dia (a última gerada no dia fica guardada).
function Historico() {
  const [registros, setRegistros] = useState(null)
  const [mercadinho, setMercadinho] = useState('')
  const [erro, setErro] = useState('')
  useEffect(() => { api('/lista-compra/historico').then(setRegistros).catch((e) => setErro(e.message)) }, [])
  const mercadinhos = [...new Map((registros || []).map((h) => [h.mercadinho_id, h.mercadinho_nome])).entries()]
    .sort((a, b) => (a[1] || '').localeCompare(b[1] || ''))
  const visiveis = (registros || []).filter((h) => !mercadinho || h.mercadinho_id === mercadinho)
  return (
    <section aria-label="Histórico de listas">
      <Aviso erro={erro} />
      {registros && registros.length === 0 && <p className="cartao">Nenhuma lista guardada ainda. O histórico começa na próxima vez que a lista for gerada.</p>}
      {registros && registros.length > 0 && (
        <div className="filtros-compra">
          <div>
            <label htmlFor="historico-mercadinho">Mercadinho</label>
            <select id="historico-mercadinho" value={mercadinho} onChange={(e) => setMercadinho(e.target.value)}>
              <option value="">Todos os mercadinhos</option>
              {mercadinhos.map(([id, nome]) => <option key={id} value={id}>{nome}</option>)}
            </select>
          </div>
        </div>
      )}
      <ul className="lista">
        {visiveis.map((h) => (
          <li key={h.id} className="cartao historico-lista" data-testid="historico-lista">
            <details>
              <summary>
                <strong>{dataBR(h.dia)} · {h.mercadinho_nome}</strong>
                <span className="sutil"> {h.produtos} produto(s) · {h.unidades_comprar} un a comprar · {h.unidades_central} un do central · {real(h.valor_compra)}</span>
              </summary>
              <p className="sutil">Gerada às {new Date(h.data).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })} por {h.funcionario_nome}{h.modo_nome ? ` · ${h.modo_nome}` : ''}.</p>
              {h.itens.length === 0 ? <p className="sutil">Nada pedido para este mercadinho neste dia.</p> : (
                <ul className="mini">
                  {h.itens.map((i) => (
                    <li key={i.produto_codigo}>
                      <strong>{i.produto_nome}</strong>: {i.comprar > 0 && `${i.comprar} un a comprar`}{i.comprar > 0 && i.do_central > 0 && ' · '}{i.do_central > 0 && `${i.do_central} un do central`}
                    </li>
                  ))}
                </ul>
              )}
            </details>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function ListaCompra() {
  const [visao, setVisao] = useState('atual')
  const [dados, setDados] = useState(null)
  const [aba, setAba] = useState('comprar')
  const [confirmar, setConfirmar] = useState(false)
  const [modo, setModo] = useState('planograma')
  const [gerando, setGerando] = useState(false)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  useEffect(() => { api('/lista-compra/atual').then(setDados).catch((e) => setErro(e.message)) }, [])

  async function gerar() {
    setErro(''); setOk(''); setGerando(true); setConfirmar(false)
    try {
      const r = await api('/lista-compra/gerar', { metodo: 'POST', corpo: { modo } })
      setDados(r)
      const s = r.geracao.resumo
      setOk(`Lista gerada: ${s.itens_para_comprar} produto(s) para comprar (${s.unidades_para_comprar} un) e ${s.unidades_do_central} un separadas do estoque central.`)
    } catch (e) { setErro(e.message) } finally { setGerando(false) }
  }

  const g = dados?.geracao
  return (
    <section>
      <div className="cabecalho">
        <h2>Lista de compra</h2>
      </div>
      <div className="abas nao-imprimir" role="tablist" aria-label="Lista ou histórico">
        <button role="tab" aria-selected={visao === 'atual'} className={visao === 'atual' ? 'aba ativa' : 'aba'} onClick={() => setVisao('atual')}>Lista atual</button>
        <button role="tab" aria-selected={visao === 'historico'} className={visao === 'historico' ? 'aba ativa' : 'aba'} onClick={() => setVisao('historico')}>Histórico</button>
      </div>
      {visao === 'historico' && <Historico />}
      {visao === 'atual' && <>
      {!confirmar && (
        <div className="cartao nao-imprimir gerar-lista" role="group" aria-label="O que comprar">
          <h3>O que comprar</h3>
          <div className="escolha-modo">
            {[['planograma', 'Produtos do planograma', 'Tudo o que está abaixo do nível de par'],
              ['critico', 'Estoque crítico', 'Só o que está no Mínimo crítico ou abaixo']].map(([v, t, d]) => (
              <label key={v} className={`opcao-modo${modo === v ? ' escolhida' : ''}`}>
                <input type="radio" name="modo" value={v} checked={modo === v} onChange={() => setModo(v)} />
                <span><strong>{t}</strong><span className="sutil">{d}</span></span>
              </label>
            ))}
          </div>
          <button onClick={() => (g ? setConfirmar(true) : gerar())} disabled={gerando}>{gerando ? 'Gerando…' : 'Gerar lista'}</button>
        </div>
      )}
      {confirmar && (
        <div className="cartao aviso-confirmar" role="dialog" aria-label="Confirmar geração">
          <p>Gerar uma lista nova <strong>substitui a atual</strong> e libera as reservas do central que ainda não foram separadas. Continuar?</p>
          <div className="acoes">
            <button onClick={gerar}>Gerar nova lista</button>
            <button className="secundario" onClick={() => setConfirmar(false)}>Cancelar</button>
          </div>
        </div>
      )}
      <Aviso erro={erro} ok={ok} />
      {dados && !g && <p className="cartao">Nenhuma lista gerada ainda. Toque em "Gerar lista".</p>}
      {g && (
        <>
          <p className="sutil">Gerada em {dataHora(g.data)} por {g.funcionario_nome}{g.modo_nome ? ` · ${g.modo_nome}` : ''}.</p>
          {g.resumo.vencidos_retidos > 0 && (
            <p className="aviso erro">{g.resumo.vencidos_retidos} produto(s) do central estão vencidos e não foram enviados. Confira na tela Estoque central.</p>
          )}
          <div className="abas" role="tablist">
            <button role="tab" aria-selected={aba === 'comprar'} className={aba === 'comprar' ? 'aba ativa' : 'aba'} onClick={() => setAba('comprar')}>
              Comprar ({dados.itens_compra.length})
            </button>
            <button role="tab" aria-selected={aba === 'separar'} className={aba === 'separar' ? 'aba ativa' : 'aba'} onClick={() => setAba('separar')}>
              Separar do central ({dados.separacoes.reduce((n, m) => n + m.itens.length, 0)})
            </button>
          </div>

          {aba === 'comprar' && (
            <>
              {dados.itens_compra.length === 0 && <p className="cartao">Nada para comprar: o estoque central atende tudo.</p>}
              <ul className="lista">
                {dados.itens_compra.map((i) => (
                  <li key={i.id} className="cartao item-compra" data-testid="item-compra">
                    <div className="item">
                      <strong>{i.produto_nome}</strong>
                      <strong className="qtd">{i.quantidade} un</strong>
                    </div>
                    <div className="sutil">Cód. {i.produto_codigo}{i.codigo_barras ? ` · Barras ${i.codigo_barras}` : ''}{i.categoria ? ` · ${i.categoria}` : ''}</div>
                    <div>Compra {real(i.preco_compra)} · Venda {real(i.preco_venda)}</div>
                    <div className="destinos">
                      {i.destinos.map((d) => (
                        <span key={d.mercadinho_id} className="etiqueta cinza">{d.mercadinho_nome}{d.prioritario ? ' ★' : ''}: {d.quantidade}</span>
                      ))}
                    </div>
                  </li>
                ))}
              </ul>
            </>
          )}

          {aba === 'separar' && (
            <>
              {dados.separacoes.length === 0 && <p className="cartao">Nada a separar: o estoque central não tem saldo para estes produtos.</p>}
              {dados.separacoes.map((m) => (
                <div key={m.mercadinho_id} className="cartao grupo-sep" data-testid="grupo-separacao">
                  <h3>{m.mercadinho_nome} {m.prioritario && <span className="etiqueta destaque">Prioritário</span>}</h3>
                  <ul className="lista">
                    {m.itens.map((s) => (
                      <li key={s.id} className={`sep ${s.situacao_validade || ''}`}>
                        <div className="item"><span><strong>{s.produto_nome}</strong> <span className="sutil">· {s.produto_codigo}</span></span><strong>{s.quantidade} un</strong></div>
                        <Validade s={s} />
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </>
          )}
          <ResumoGeracao g={g} separacoes={dados.separacoes} />
        </>
      )}
      </>}
    </section>
  )
}
