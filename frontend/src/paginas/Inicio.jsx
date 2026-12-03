import InstalarApp from '../componentes/InstalarApp'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import { TELAS } from '../telas'
import { dataBR, dataHora, real } from '../formatos'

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

// Atalho para as câmeras. O SIM Next é um programa do computador (não abre dentro do app);
// quando houver acesso pela web, o endereço dos Parâmetros abre numa janela ao lado.
function Cameras({ endereco, podeCadastrar, podeOcorrencia, abertas }) {
  const abrir = () => window.open(endereco, 'estoqprev-cameras', 'width=1200,height=800')
  return (
    <div className="cartao cameras" data-testid="card-cameras">
      <div className="cameras-icone" aria-hidden="true">📹</div>
      <div className="cameras-texto">
        <h3>Câmeras</h3>
        {endereco
          ? <p className="sutil">Abre as câmeras numa janela separada. Alterne entre as duas janelas e arraste a foto ou o vídeo para o cadastro da pessoa.</p>
          : <p className="sutil">{podeOcorrencia
            ? 'Abra o SIM Next no computador, exporte as fotos e os vídeos e arraste para a Nova ocorrência. O sistema sugere quem é pelo rosto.'
            : 'Abra o SIM Next no computador, exporte a foto ou o vídeo e arraste o arquivo para o cadastro da pessoa.'} Se um dia acessar as câmeras pelo navegador, coloque o endereço em Parâmetros e este botão abre direto.</p>}
        {podeOcorrencia && abertas > 0 && (
          <p><Link to="/ocorrencias">{abertas} ocorrência{abertas === 1 ? '' : 's'} em andamento</Link></p>
        )}
      </div>
      <div className="acoes">
        {podeOcorrencia && <Link className="botao" to="/ocorrencias?nova=1">Nova ocorrência</Link>}
        {endereco && <button className={podeOcorrencia ? 'secundario' : ''} onClick={abrir}>Abrir câmeras</button>}
        {podeCadastrar && !podeOcorrencia && <Link className="botao secundario" to="/pessoas?nova=1">Cadastrar pessoa</Link>}
      </div>
    </div>
  )
}

function Numero({ valor, rotulo }) {
  return <div className="num"><strong>{valor}</strong><span>{rotulo}</span></div>
}

export default function Inicio() {
  const { usuario, pode } = useAuth()
  const [d, setD] = useState(null)
  useEffect(() => { api('/dashboard').then(setD).catch(() => setD({})) }, [])
  const telas = TELAS.filter((t) => pode(t.permissao))

  return (
    <section>
      <h2>Olá, {usuario.nome}</h2>
      <p className="sutil">Perfil: {usuario.perfil_nome}</p>
      <InstalarApp />

      {d?.cameras && <Cameras endereco={d.cameras.endereco} podeCadastrar={pode('pessoas')} podeOcorrencia={pode('ocorrencias')} abertas={d.cameras.ocorrencias_abertas || 0} />}

      {d && Object.keys(d).filter((k) => k !== 'cameras').length > 0 && (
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
            <Cartao titulo="Picklist do TouchPay" link={pode('importacao') ? '/importacao' : null} testid="card-importacoes"
              alerta={d.importacoes.mercadinhos.some((m) => m.alerta) ? 'leve' : null}>
              <ul className="mini">
                {d.importacoes.mercadinhos.map((m) => (
                  <li key={m.mercadinho_id} className={m.alerta ? 'atrasado' : ''}>
                    {m.mercadinho_nome}: {m.ultima_importacao_em ? dataHora(m.ultima_importacao_em) : 'nunca importou o picklist'}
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
              <p className="sutil">Produtos com quantidade no último picklist de cada mercadinho.</p>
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

      <h3 className="secao">Acesso rápido</h3>
      {telas.length === 0 ? (
        <p className="cartao">Ainda não há telas liberadas para o seu perfil.</p>
      ) : (
        <div className="grade">
          {telas.map((t) => <Link key={t.caminho} to={t.caminho} className="cartao atalho">{t.nome}</Link>)}
        </div>
      )}
    </section>
  )
}
