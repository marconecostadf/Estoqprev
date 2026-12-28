import { useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'

export const ACOES = {
  login: 'Entrou no sistema',
  login_falhou: 'Tentativa de login falhou',
  conta_criada: 'Conta criada pela pessoa (aguardando aprovação)',
  acesso_aprovado: 'Acesso aprovado',
  acesso_recusado: 'Acesso recusado',
  senha_redefinida: 'Senha nova criada em "Esqueci a senha"',
  redefinir_senha_falhou: 'Esqueci a senha: data de nascimento não conferiu',
  funcionario_criado: 'Funcionário cadastrado',
  funcionario_alterado: 'Funcionário alterado',
  lista_compra_gerada: 'Lista de compra gerada',
  lista_compra_excluida: 'Lista de compra excluída',
  separacao_separada: 'Item separado no central',
  separacao_desfeita: 'Separação desfeita',
  separacao_enviada: 'Item enviado ao mercadinho',
  separacao_recebida: 'Item recebido no mercadinho',
  transferencia: 'Transferência de produto',
  transferencia_pedida: 'Transferência pedida (Separação e envio)',
  transferencia_cancelada: 'Transferência cancelada antes do envio',
  conferencia_aberta: 'Conferência aberta',
  conferencia_contagem_terminada: 'Contagem terminada',
  conferencia_finalizada: 'Conferência finalizada',
  conferencia_cancelada: 'Conferência cancelada',
  acerto_aberto: 'Levantamento de quebras aberto',
  acerto_fechado: 'Levantamento de quebras concluído',
  acerto_cancelado: 'Levantamento de quebras cancelado',
  pessoa_cadastrada: 'Pessoa cadastrada',
  pessoa_alterada: 'Dados da pessoa alterados',
  pessoa_foto_enviado: 'Foto da pessoa trocada',
  pessoa_video_enviado: 'Vídeo da pessoa enviado',
  foto_enviada_sindico: 'Foto enviada ao síndico',
  foto_reenviada_sindico: 'Foto reenviada ao síndico',
  sindico_respondeu: 'Baixa: síndico respondeu',
  sindico_baixa_desfeita: 'Baixa do síndico desfeita',
  sindico_alterado: 'Síndico alterado',
  sindico_envio_excluido: 'Registro de envio ao síndico excluído',
  midia_apagada_prazo: 'Foto e vídeo apagados pelo prazo',
  contato_cobranca: 'Contato de cobrança (WhatsApp ou telefone)',
  observacao_cobranca: 'Observação da ocorrência na cobrança',
  contato_cobranca_desfeito: 'Contato de cobrança desfeito',
  conferencia_enviada_cliente: 'Relatório de conferência enviado ao cliente',
  conferencia_envio_desfeito: 'Envio do relatório de conferência desfeito',
  orcamento_fechado: 'Orçamento fechado (evento/pendente)',
  orcamento_cancelado: 'Orçamento cancelado',
  cobranca_desistida: 'Desistiu da cobrança',
  cobranca_retomada: 'Desistência da cobrança desfeita',
  link_pagamento_gerado: 'Link de pagamento gerado',
  pagamento_registrado: 'Pagamento registrado à mão',
  pagamento_asaas: 'Pagamento confirmado pela Asaas',
  pagamento_asaas_desfeito: 'Pagamento cancelado/estornado na Asaas',
  furto_atribuido: 'Evento atribuído a uma pessoa',
  furto_atribuicao_desfeita: 'Atribuição de evento desfeita',
  troca_vinculada: 'Troca vinculada na conferência',
  troca_desfeita: 'Troca desfeita na conferência',
  compra_registrada: 'Compra registrada (comprado)',
  compra_voltou: 'Compra voltou um passo',
  compra_quantidade_ajustada: 'Quantidade da compra ajustada',
  compra_central_incluida: 'Compra direta para o central incluída',
  central_validade_alterada: 'Validade alterada no central',
  central_entrada: 'Entrada no estoque central',
  central_ajuste: 'Ajuste no estoque central',
  importacao_confirmada: 'Planilha importada',
  perfil_criado: 'Perfil criado',
  senha_trocada: 'Funcionário trocou a própria senha',
  perfil_alterado: 'Permissões de perfil alteradas',
  mercadinho_criado: 'Mercadinho cadastrado',
  mercadinho_alterado: 'Mercadinho alterado',
  parametros_alterados: 'Parâmetros alterados',
  pesquisa_pegou: 'Pesquisa nas câmeras: pegou o dia',
  pesquisa_saiu_almoco: 'Pesquisa nas câmeras: saiu para o almoço',
  pesquisa_voltou_almoco: 'Pesquisa nas câmeras: voltou do almoço',
  pesquisa_fim_expediente: 'Pesquisa nas câmeras: fim do expediente',
  pesquisa_inicio_expediente: 'Pesquisa nas câmeras: início do expediente',
  pesquisa_terminou: 'Pesquisa nas câmeras: terminou o dia',
  pesquisa_sem_quebra: 'Pesquisa nas câmeras: não houve quebra',
  pesquisa_cancelado: 'Pesquisa nas câmeras: administrador cancelou o dia do operador',
  pesquisa_reaberto: 'Pesquisa nas câmeras: administrador reabriu o dia',
}
const POR_PAGINA = 50

export default function Auditoria() {
  const [acao, setAcao] = useState('')
  const [pagina, setPagina] = useState(1)
  const [dados, setDados] = useState({ total: 0, itens: [] })
  const [erro, setErro] = useState('')

  useEffect(() => {
    const q = new URLSearchParams({ pagina, por_pagina: POR_PAGINA })
    if (acao) q.set('acao', acao)
    api(`/auditoria?${q}`).then(setDados).catch((e) => setErro(e.message))
  }, [acao, pagina])

  const paginas = Math.max(1, Math.ceil(dados.total / POR_PAGINA))

  return (
    <section>
      <h2>Registro de auditoria</h2>
      <Aviso erro={erro} />
      <label className="filtro">Ação
        <select value={acao} onChange={(e) => { setAcao(e.target.value); setPagina(1) }}>
          <option value="">Todas</option>
          {Object.entries(ACOES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </label>
      <ul className="lista">
        {dados.itens.map((a) => (
          <li key={a.id} className="cartao">
            <div><strong>{ACOES[a.acao] || a.acao}</strong></div>
            <div className="sutil">
              {new Date(a.data).toLocaleString('pt-BR')} · {a.funcionario_nome || (a.detalhes?.login ? `login "${a.detalhes.login}"` : '—')}
            </div>
            {a.detalhes && Object.keys(a.detalhes).length > 0 && <code className="detalhes">{JSON.stringify(a.detalhes)}</code>}
          </li>
        ))}
      </ul>
      {dados.itens.length === 0 && <p className="sutil">Nenhum registro.</p>}
      <div className="acoes">
        <button className="secundario" disabled={pagina <= 1} onClick={() => setPagina(pagina - 1)}>Anterior</button>
        <span>Página {pagina} de {paginas}</span>
        <button className="secundario" disabled={pagina >= paginas} onClick={() => setPagina(pagina + 1)}>Próxima</button>
      </div>
    </section>
  )
}
