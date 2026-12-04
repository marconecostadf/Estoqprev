import { useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import Validade from '../componentes/Validade'
import { dataHora, real } from '../formatos'

export default function ListaCompra() {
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
        </>
      )}
    </section>
  )
}
