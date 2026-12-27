import { Navigate, Route, Routes } from 'react-router-dom'
import { useAuth } from './auth'
import Layout from './componentes/Layout'
import Protegida from './componentes/Protegida'
import Login from './paginas/Login'
import Inicio from './paginas/Inicio'
import Funcionarios from './paginas/Funcionarios'
import Perfis from './paginas/Perfis'
import Mercadinhos from './paginas/Mercadinhos'
import Parametros from './paginas/Parametros'
import Auditoria from './paginas/Auditoria'
import MinhaSenha from './paginas/MinhaSenha'
import Planograma from './paginas/Planograma'
import EstoqueCentral from './paginas/EstoqueCentral'
import ListaCompra from './paginas/ListaCompra'
import Compras from './paginas/Compras'
import Separacao from './paginas/Separacao'
import Recebimento from './paginas/Recebimento'
import RecebimentoCentral from './paginas/RecebimentoCentral'
import AprovacaoAcesso from './paginas/AprovacaoAcesso'
import ValidadeTransferencias from './paginas/ValidadeTransferencias'
import LevantamentoQuebras from './paginas/LevantamentoQuebras'
import CriticaPerdas from './paginas/CriticaPerdas'
import Pessoas from './paginas/Pessoas'
import Cobranca from './paginas/Cobranca'
import Ocorrencias from './paginas/Ocorrencias'
import Sindicos from './paginas/Sindicos'
import BasePerdas from './paginas/BasePerdas'
import PessoasCobranca from './paginas/PessoasCobranca'
import Resultados from './paginas/Resultados'
import OrdemMenu from './paginas/OrdemMenu'
import DesempenhoPesquisa from './paginas/DesempenhoPesquisa'

// Prevenção de perdas (27/12/2026): o modelo novo usa os mesmos endereços das telas que continuam; os das telas que
// foram juntadas levam para o lugar novo. A chave para voltar ao anterior fica em Parâmetros.
const PREVENCAO_ANTERIOR = (
  <>
    <Route path="/critica-perdas" element={<Protegida permissao="critica_perdas"><CriticaPerdas /></Protegida>} />
    <Route path="/ocorrencias" element={<Protegida permissao="ocorrencias"><Ocorrencias /></Protegida>} />
    <Route path="/desempenho-pesquisa" element={<Protegida permissao="administrador"><DesempenhoPesquisa /></Protegida>} />
    <Route path="/base-perdas" element={<Protegida permissao="base_perdas"><BasePerdas /></Protegida>} />
    <Route path="/sindicos" element={<Protegida permissao="sindicos"><Sindicos /></Protegida>} />
    <Route path="/pessoas" element={<Protegida permissao={['pessoas', 'cobranca', 'ocorrencias']}><Pessoas /></Protegida>} />
    <Route path="/cobranca" element={<Protegida permissao="cobranca"><Cobranca /></Protegida>} />
  </>
)
const PREVENCAO_NOVO = (
  <>
    <Route path="/ocorrencias" element={<Protegida permissao={['ocorrencias', 'sindicos', 'cobranca', 'pessoas']}><Ocorrencias /></Protegida>} />
    <Route path="/pessoas" element={<Protegida permissao={['pessoas', 'cobranca', 'ocorrencias']}><PessoasCobranca /></Protegida>} />
    <Route path="/base-perdas" element={<Protegida permissao="administrador"><Resultados /></Protegida>} />
    <Route path="/cobranca" element={<Navigate to="/pessoas" replace />} />
    <Route path="/sindicos" element={<Navigate to="/ocorrencias?aba=identificar" replace />} />
    <Route path="/desempenho-pesquisa" element={<Navigate to="/base-perdas?aba=equipe" replace />} />
  </>
)

export default function App() {
  const { usuario, carregando, novo } = useAuth()
  if (carregando) return <p className="centro">Carregando…</p>
  if (!usuario) return <Login />
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Inicio />} />
        <Route path="/funcionarios" element={<Protegida permissao="funcionarios"><Funcionarios /></Protegida>} />
        <Route path="/aprovacao-acesso" element={<Protegida permissao="acessos"><AprovacaoAcesso /></Protegida>} />
        <Route path="/perfis" element={<Protegida permissao="perfis"><Perfis /></Protegida>} />
        <Route path="/mercadinhos" element={<Protegida permissao="mercadinhos"><Mercadinhos /></Protegida>} />
        <Route path="/parametros" element={<Protegida permissao="parametros"><Parametros /></Protegida>} />
        <Route path="/ordem-menu" element={<Protegida permissao="ordem_menu"><OrdemMenu /></Protegida>} />
        <Route path="/auditoria" element={<Protegida permissao="auditoria"><Auditoria /></Protegida>} />
        <Route path="/lista-compra" element={<Protegida permissao="lista_compra"><ListaCompra /></Protegida>} />
        <Route path="/compras" element={<Protegida permissao="compras"><Compras /></Protegida>} />
        <Route path="/separacao" element={<Protegida permissao="separacao"><Separacao /></Protegida>} />
        <Route path="/recebimento" element={<Protegida permissao="recebimento"><Recebimento /></Protegida>} />
        <Route path="/recebimento-central" element={<Protegida permissao="recebimento_central"><RecebimentoCentral /></Protegida>} />
        <Route path="/validade" element={<Protegida permissao="validade"><ValidadeTransferencias /></Protegida>} />
        <Route path="/levantamento-quebras" element={<Protegida permissao="acerto_estoque"><LevantamentoQuebras /></Protegida>} />
        <Route path="/acerto-estoque" element={<Navigate to="/levantamento-quebras" replace />} />
        {novo ? PREVENCAO_NOVO : PREVENCAO_ANTERIOR}
        <Route path="/estoque-central" element={<Protegida permissao="estoque_central"><EstoqueCentral /></Protegida>} />
        <Route path="/planograma" element={<Protegida permissao="planograma"><Planograma /></Protegida>} />
        <Route path="/minha-senha" element={<MinhaSenha />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  )
}
