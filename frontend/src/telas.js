// Cada tela do menu e a permissão que ela exige (mesmas chaves do backend).
// 'administrador' não é uma chave: a tela é só do perfil Administrador (ver auth.jsx).
export const TELAS = [
  { caminho: '/lista-compra', nome: 'Lista de compra', permissao: 'lista_compra' },
  { caminho: '/compras', nome: 'Comprar no mercado', permissao: 'compras' },
  { caminho: '/separacao', nome: 'Separação e envio', permissao: 'separacao' },
  { caminho: '/recebimento', nome: 'Recebimento', permissao: 'recebimento' },
  { caminho: '/recebimento-central', nome: 'Recebimento estoque central', permissao: 'recebimento_central' },
  { caminho: '/validade', nome: 'Validade e transferências', permissao: 'validade' },
  { caminho: '/levantamento-quebras', nome: 'Levantamento de quebras', permissao: 'acerto_estoque' },
  { caminho: '/critica-perdas', nome: 'Crítica de perdas', permissao: 'critica_perdas' },
  { caminho: '/ocorrencias', nome: 'Ocorrências', permissao: 'ocorrencias' },
  { caminho: '/base-perdas', nome: 'Base de perdas', permissao: 'base_perdas' },
  { caminho: '/desempenho-pesquisa', nome: 'Desempenho na pesquisa', permissao: 'administrador' },
  { caminho: '/pessoas', nome: 'Pessoas e orçamento', permissao: ['pessoas', 'cobranca', 'ocorrencias'] },
  { caminho: '/sindicos', nome: 'Síndicos', permissao: 'sindicos' },
  { caminho: '/cobranca', nome: 'Cobrança', permissao: 'cobranca' },
  { caminho: '/estoque-central', nome: 'Estoque central', permissao: 'estoque_central' },
  { caminho: '/planograma', nome: 'Importar planograma', permissao: 'planograma' },
  { caminho: '/funcionarios', nome: 'Funcionários', permissao: 'funcionarios' },
  { caminho: '/aprovacao-acesso', nome: 'Aprovação de acesso', permissao: 'acessos' },
  { caminho: '/perfis', nome: 'Perfis e permissões', permissao: 'perfis' },
  { caminho: '/mercadinhos', nome: 'Mercadinhos', permissao: 'mercadinhos' },
  { caminho: '/parametros', nome: 'Parâmetros', permissao: 'parametros' },
  { caminho: '/ordem-menu', nome: 'Ordem do menu', permissao: 'ordem_menu' },
  { caminho: '/auditoria', nome: 'Auditoria', permissao: 'auditoria' },
]

// Grupos do menu quando ninguém arrumou ainda (a tela Ordem do menu pode mudar tudo).
export const GRUPOS_PADRAO = [
  { nome: 'Compras', caminhos: ['/lista-compra', '/compras', '/separacao', '/recebimento', '/recebimento-central'] },
  { nome: 'Estoque', caminhos: ['/estoque-central', '/validade', '/levantamento-quebras', '/critica-perdas', '/planograma'] },
  { nome: 'Prevenção de perdas', caminhos: ['/ocorrencias', '/desempenho-pesquisa', '/base-perdas', '/pessoas', '/sindicos', '/cobranca'] },
  { nome: 'Cadastros e configurações', caminhos: ['/mercadinhos', '/funcionarios', '/aprovacao-acesso', '/perfis', '/parametros', '/ordem-menu', '/auditoria'] },
]

export const GRUPO_OUTROS = 'Outros'

// Junta os grupos salvos (ou os padrão) com as telas: devolve [{ nome, telas: [...] }].
// Link de tela que não existe mais é ignorado; tela que não está em grupo nenhum vai para "Outros".
// Com `telas` filtradas pelo perfil, grupos sem nenhuma tela liberada somem (a não ser com manterVazios).
export function montarGrupos(salvos, telas = TELAS, { manterVazios = false } = {}) {
  const base = salvos && salvos.length ? salvos : GRUPOS_PADRAO
  const porCaminho = new Map(telas.map((t) => [t.caminho, t]))
  const usados = new Set()
  const grupos = base.map((g) => ({
    nome: g.nome,
    telas: g.caminhos.filter((c) => porCaminho.has(c) && !usados.has(c) && usados.add(c)).map((c) => porCaminho.get(c)),
  }))
  const soltas = telas.filter((t) => !usados.has(t.caminho))
  if (soltas.length) {
    const outros = grupos.find((g) => g.nome === GRUPO_OUTROS)
    if (outros) outros.telas.push(...soltas)
    else grupos.push({ nome: GRUPO_OUTROS, telas: soltas })
  }
  return manterVazios ? grupos : grupos.filter((g) => g.telas.length)
}
