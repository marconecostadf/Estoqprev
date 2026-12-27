import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import Validade from '../componentes/Validade'
import { dataHora, real } from '../formatos'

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
      <div className="resumo-linha" data-testid="resumo-quebras">
        <span>Somadas pelas quebras</span><strong>{r.unidades_quebra ?? 0} un{r.unidades_quebra_ocorrencia ? ` (${r.unidades_quebra_ocorrencia} das ocorrências)` : ''}</strong>
      </div>
      <div className="resumo-linha" data-testid="resumo-transferir">
        <span>Para transferir pela validade</span>
        <strong>{r.transferir_validade_produtos ?? 0} produto(s) · {r.transferir_validade_unidades ?? 0} un</strong>
      </div>
      {r.transferir_validade_produtos > 0 && <p className="sutil">Veja na tela <Link to="/validade">Validade e transferências</Link>.</p>}
    </section>
  )
}

const MOTIVOS_FORA = {
  sem_levantamento: 'Mercadinho sem nenhum levantamento de quebras concluído',
  antes_levantamento: 'Aconteceu antes do último levantamento de quebras',
  fora_planograma: 'Produto fora do planograma do mercadinho',
  par_zero: 'Nível de par zero no planograma',
  critico: 'Acima do Mínimo crítico (lista gerada só com o Estoque crítico)',
}

// Produtos levados nas ocorrências que não entraram na lista, agrupados pelo motivo (27/12/2026)
// Cada produto pode ser incluído na lista: o central atende primeiro, o resto vai para o Comprar no mercado
function OcorrenciasFora({ itens, incluir, ocupado }) {
  if (!itens?.length) return null
  const total = itens.filter((i) => !i.incluida_em).reduce((n, i) => n + i.quantidade, 0)
  return (
    <details className="cartao" data-testid="ocorrencias-fora">
      <summary>{total > 0
        ? <><strong>{total} un de ocorrências ficaram fora desta lista</strong> · toque para ver o motivo e incluir</>
        : <strong>As ocorrências que ficaram fora já foram incluídas na lista</strong>}</summary>
      {Object.entries(MOTIVOS_FORA).map(([motivo, texto]) => {
        const grupo = itens.filter((i) => i.motivo === motivo)
        return grupo.length > 0 && (
          <div key={motivo}>
            <h4>{texto}</h4>
            <ul className="mini">{grupo.map((i) => (
              <li key={`${i.mercadinho_id}-${i.produto_codigo}`} className="item">
                <span>{i.mercadinho_nome}: {i.produto_nome}, {i.quantidade} un</span>
                {i.incluida_em
                  ? <span className="etiqueta cinza">Incluído: {[i.do_central ? `${i.do_central} do central` : null,
                    i.para_comprar ? `${i.para_comprar} para comprar` : null].filter(Boolean).join(' e ')}</span>
                  : <button className="secundario nao-imprimir" disabled={ocupado} onClick={() => incluir(i)}
                    aria-label={`Incluir na lista: ${i.produto_nome}, ${i.mercadinho_nome}`}>Incluir na lista</button>}
              </li>
            ))}</ul>
          </div>
        )
      })}
    </details>
  )
}

export default function ListaCompra() {
  const [dados, setDados] = useState(null)
  const [aba, setAba] = useState('comprar')
  const [confirmar, setConfirmar] = useState(false)
  const [excluir, setExcluir] = useState(false)
  const [excluindo, setExcluindo] = useState(false)
  const [modo, setModo] = useState('planograma')
  const [gerando, setGerando] = useState(false)
  const [incluindo, setIncluindo] = useState(false)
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

  async function incluirFora(i) {
    setErro(''); setOk(''); setIncluindo(true)
    try {
      setDados(await api('/lista-compra/ocorrencias-fora/incluir', { metodo: 'POST', corpo: {
        geracao_id: dados.geracao.id, mercadinho_id: i.mercadinho_id, produto_codigo: i.produto_codigo, motivo: i.motivo } }))
      setOk(`${i.produto_nome} (${i.quantidade} un) incluído na lista para ${i.mercadinho_nome}.`)
    } catch (e) { setErro(e.message) } finally { setIncluindo(false) }
  }

  // Excluir lista (13/12/2026): apaga a lista de compra e os produtos a separar, para gerar outra (ex.: pelo planograma)
  async function excluirLista() {
    setErro(''); setOk(''); setExcluindo(true)
    try {
      const r = await api('/lista-compra/atual', { metodo: 'DELETE' })
      setDados({ geracao: null, itens_compra: [], separacoes: [] })
      setExcluir(false); setAba('comprar')
      setOk(`Lista excluída: ${r.itens_compra_excluidos} produto(s) da compra e ${r.separacoes_canceladas} separação(ões) do central.`)
    } catch (e) { setErro(e.message) } finally { setExcluindo(false) }
  }

  const g = dados?.geracao
  // só dá para excluir antes de qualquer movimento na compra ou na separação (13/12/2026)
  const ev = dados?.evolucao || {}
  const andou = (ev.compra || 0) + (ev.separacao || 0) > 0
  return (
    <section>
      <div className="cabecalho">
        <h2>Lista de compra</h2>
      </div>
      {!confirmar && !excluir && (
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
          <div className="acoes">
            <button onClick={() => (g ? setConfirmar(true) : gerar())} disabled={gerando}>{gerando ? 'Gerando…' : 'Gerar lista'}</button>
            {g && <button className="perigo" onClick={() => setExcluir(true)} disabled={gerando || andou}>Excluir lista</button>}
          </div>
          {g && andou && (
            <p className="sutil" data-testid="excluir-bloqueado">Excluir lista só funciona antes de qualquer movimento: {[
              ev.compra ? `${ev.compra} item(ns) já andaram no Comprar no mercado` : null,
              ev.separacao ? `${ev.separacao} produto(s) já foram separados ou enviados` : null,
            ].filter(Boolean).join(' e ')}.</p>
          )}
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
      {excluir && (
        <div className="cartao aviso-confirmar" role="dialog" aria-label="Confirmar exclusão">
          <p>Excluir a lista <strong>apaga a lista de compras e os produtos a serem separados</strong> do estoque central (as reservas são liberadas).
            Continuar?</p>
          <div className="acoes">
            <button className="perigo" onClick={excluirLista} disabled={excluindo}>{excluindo ? 'Excluindo…' : 'Excluir lista'}</button>
            <button className="secundario" onClick={() => setExcluir(false)} disabled={excluindo}>Cancelar</button>
          </div>
        </div>
      )}
      <Aviso erro={erro} ok={ok} />
      {dados && !g && <p className="cartao">Nenhuma lista gerada ainda. Toque em "Gerar lista".</p>}
      {g && (
        <>
          <p className="sutil">Gerada em {dataHora(g.data)} por {g.funcionario_nome}{g.modo_nome ? ` · ${g.modo_nome}` : ''}.</p>
          {g.resumo.vencidos_retidos > 0 && (
            <p className="aviso erro">{g.resumo.vencidos_retidos} produto(s) do central estão vencidos e não foram enviados (parâmetro desligado). Confira na tela Estoque central.</p>
          )}
          {g.resumo.vencidos_produtos > 0 && (
            <p className="aviso erro" data-testid="vencidos-lista">
              {g.resumo.vencidos_produtos} produto(s) vencido(s) do central entraram na lista ({g.resumo.vencidos_unidades} un). Na Separação e envio estão marcados como VENCIDO.
            </p>
          )}
          <OcorrenciasFora itens={g.ocorrencias_fora} incluir={incluirFora} ocupado={incluindo || gerando} />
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
                        <span key={d.mercadinho_id} className="etiqueta cinza">{d.mercadinho_nome}{d.prioritario ? ' ★' : ''}: {d.quantidade}{d.quebra ? ` (${d.quebra} de quebra${d.quebra_ocorrencia ? `, ${d.quebra_ocorrencia} das ocorrências` : ''})` : ''}</span>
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
                        {s.situacao_validade === 'vencido' && <div className="aviso erro" data-testid="vencido-sep"><strong>PRODUTO VENCIDO</strong> · sai do estoque central vencido</div>}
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
    </section>
  )
}
