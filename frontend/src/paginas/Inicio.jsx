import InstalarApp from '../componentes/InstalarApp'
import AtivarNotificacoes from '../componentes/AtivarNotificacoes'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { telasDoModelo } from '../telas'
import { dataBR, dataHora, doisNomes, real } from '../formatos'

const TIPOS_MOV = {
  entrada_manual: 'Entrada manual', ajuste_entrada: 'Ajuste para mais', ajuste_saida: 'Ajuste para menos',
  validade_alterada: 'Validade alterada', saida_envio: 'Envio para mercadinho', entrada_compra: 'Entrada de compra',
  transferencia_saida: 'Transferência para mercadinho', devolucao_mercadinho: 'Devolução de mercadinho',
  conferencia_entrada: 'Conferência: sobra', conferencia_saida: 'Conferência: falta',
  acerto_entrada: 'Levantamento: para mais', acerto_saida: 'Levantamento: para menos',
}

function Cartao({ titulo, link, alerta, children, testid }) {
  return (
    <div className={`cartao painel ${alerta ? `alerta-${alerta}` : ''}`} data-testid={testid}>
      <div className="painel-topo">
        <h3>{titulo}</h3>
        {link && <Link to={link}>Ver</Link>}
      </div>
      {children}
    </div>
  )
}

function Numero({ valor, rotulo }) {
  return <div className="num"><strong>{valor}</strong><span>{rotulo}</span></div>
}

export default function Inicio() {
  const { usuario, pode, novo } = useAuth()
  const [d, setD] = useState(null)
  useEffect(() => { api('/dashboard').then(setD).catch(() => setD({})) }, [])
  const telas = telasDoModelo(novo).filter((t) => pode(t.permissao))

  return (
    <section>
      <h2>Olá, {doisNomes(usuario.nome)}</h2>
      <p className="sutil">Perfil: {usuario.perfil_nome}</p>
      <InstalarApp />
      <AtivarNotificacoes usuario={usuario} />

      {d && Object.keys(d).length > 0 && (
        <div className="dashboard">
          {d.validade && (
            <Cartao titulo="Validade no estoque central" link="/estoque-central?alerta=1" testid="card-validade"
              alerta={d.validade.vencidos.length ? 'grave' : d.validade.vencendo.length ? 'leve' : null}>
              <div className="nums">
                <Numero valor={d.validade.vencidos.length} rotulo="vencidos" />
                <Numero valor={d.validade.vencendo.length} rotulo={`vencendo em até ${d.validade.prazo_alerta_dias} dias`} />
              </div>
            </Cartao>
          )}
          {d.validade_mercadinhos && (
            <Cartao titulo="Validade nos mercadinhos" link="/validade" testid="card-validade-mercadinhos"
              alerta={d.validade_mercadinhos.vencidos ? 'grave' : d.validade_mercadinhos.vencendo ? 'leve' : null}>
              <div className="nums">
                <Numero valor={d.validade_mercadinhos.vencidos} rotulo="vencidos" />
                <Numero valor={d.validade_mercadinhos.vencendo} rotulo={`vencendo em até ${d.validade_mercadinhos.prazo_alerta_dias} dias`} />
              </div>
              <p className="sutil">Pelo último arquivo "Produtos a vencer" do TouchPay.</p>
            </Cartao>
          )}
          {d.central && (
            <Cartao titulo="Estoque central" link="/estoque-central" testid="card-central">
              <div className="nums">
                <Numero valor={d.central.produtos} rotulo="produtos" />
                <Numero valor={d.central.unidades} rotulo="unidades" />
                <Numero valor={real(d.central.valor_total)} rotulo="pelo custo" />
              </div>
            </Cartao>
          )}
          {'lista_compra' in d && (
            <Cartao titulo="Lista de compra atual" link="/lista-compra" testid="card-lista">
              {d.lista_compra ? (
                <>
                  <div className="nums">
                    <Numero valor={d.lista_compra.a_comprar} rotulo={`de ${d.lista_compra.itens} itens a comprar`} />
                    <Numero valor={d.lista_compra.unidades} rotulo="unidades" />
                    <Numero valor={real(d.lista_compra.valor_estimado)} rotulo="estimado" />
                  </div>
                  <p className="sutil">Gerada em {dataHora(d.lista_compra.data)} por {d.lista_compra.funcionario_nome}</p>
                </>
              ) : <p className="sutil">Nenhuma lista gerada.</p>}
            </Cartao>
          )}
          {d.abastecer_central && d.abastecer_central.itens.length > 0 && (
            <Cartao titulo="Abastecer o estoque central" link="/estoque-central" alerta="grave" testid="card-abastecer">
              <p className="sutil">{d.abastecer_central.itens.length} produto(s) no estoque crítico ou abaixo · comprar {d.abastecer_central.unidades} un até o estoque ideal. Já estão no Comprar no mercado.</p>
              <ul className="mini">
                {d.abastecer_central.itens.slice(0, 8).map((i) => (
                  <li key={i.produto_codigo}><strong>{i.produto_nome}</strong>: saldo {i.saldo} (crítico {i.estoque_critico}) · comprar {i.comprar}</li>
                ))}
              </ul>
              {d.abastecer_central.ultimo_aviso_em && <p className="sutil">Último aviso de segunda: {dataHora(d.abastecer_central.ultimo_aviso_em)}</p>}
            </Cartao>
          )}
          {d.produtos_acabando && d.produtos_acabando.length > 0 && (
            <Cartao titulo="Produtos acabando nos mercadinhos" link="/compras" alerta="grave" testid="card-acabando">
              <p className="sutil">Quebras desde a última compra já chegam a 80% do que foi comprado.</p>
              <ul className="mini">
                {d.produtos_acabando.map((a) => (
                  <li key={`${a.mercadinho_id}-${a.produto_codigo}`}>
                    <strong>{a.produto_nome}</strong> · {a.mercadinho_nome}: {a.quebras} de quebra para {a.comprado} comprados ({a.percentual}%)
                  </li>
                ))}
              </ul>
            </Cartao>
          )}
          {d.separacao && (
            <Cartao titulo="Separação do central" link="/separacao" testid="card-separacao">
              {d.separacao.length === 0 ? <p className="sutil">Nada reservado para os mercadinhos.</p> : (
                <ul className="mini">
                  {d.separacao.map((s) => (
                    <li key={s.mercadinho_nome}>{s.mercadinho_nome}{s.prioritario && ' ★'} <strong>{s.unidades} un</strong> <span className="sutil">({s.itens} itens)</span></li>
                  ))}
                </ul>
              )}
            </Cartao>
          )}
          {d.importacoes && (
            <Cartao titulo="Planograma dos mercadinhos" link={pode('planograma') ? '/planograma' : null} testid="card-importacoes"
              alerta={d.importacoes.mercadinhos.some((m) => m.alerta) ? 'leve' : null}>
              <ul className="mini">
                {d.importacoes.mercadinhos.map((m) => (
                  <li key={m.mercadinho_id} className={m.alerta ? 'atrasado' : ''}>
                    {m.mercadinho_nome}: {m.ultima_importacao_em ? dataHora(m.ultima_importacao_em) : 'nunca importou o planograma'}
                    {m.alerta && <span className="etiqueta destaque">mais de {d.importacoes.dias_alerta} dias</span>}
                  </li>
                ))}
              </ul>
            </Cartao>
          )}
          {d.importacoes && (
            <Cartao titulo="Produtos para repor" testid="card-minimo">
              <ul className="mini">
                {d.importacoes.mercadinhos.map((m) => (
                  <li key={m.mercadinho_id}>{m.mercadinho_nome}: <strong>{m.abaixo_do_minimo}</strong> produto(s)</li>
                ))}
              </ul>
              <p className="sutil">Produtos para repor (nível de par − atual) no último planograma de cada mercadinho.</p>
            </Cartao>
          )}
          {d.movimentacoes && (
            <Cartao titulo="Últimas movimentações do central" link="/estoque-central" testid="card-movimentacoes">
              {d.movimentacoes.length === 0 ? <p className="sutil">Nenhuma movimentação.</p> : (
                <ul className="mini">
                  {d.movimentacoes.map((m) => (
                    <li key={m.id}>
                      <strong>{TIPOS_MOV[m.tipo] || m.tipo}</strong> · {m.produto_nome}
                      {m.tipo === 'validade_alterada' ? ` · ${dataBR(m.validade)}` : ` · ${m.quantidade} un`}
                      <div className="sutil">{dataHora(m.data)} · {m.funcionario_nome}</div>
                    </li>
                  ))}
                </ul>
              )}
            </Cartao>
          )}
        </div>
      )}

      {telas.length === 0 && <p className="cartao">Ainda não há telas liberadas para o seu perfil.</p>}
    </section>
  )
}
