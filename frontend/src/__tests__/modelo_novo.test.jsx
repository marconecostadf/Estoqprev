import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { TELAS, TELAS_NOVO, comLinksEscondidos, montarGrupos } from '../telas'
import { ADMIN, renderizar, simularApi } from './apoio'

vi.mock('../relatorioCobranca', () => ({ baixarRelatorioCobranca: vi.fn(async () => {}) }))

const NOVO = { modelo_prevencao: 'novo' }
const TODAS = ['ocorrencias', 'sindicos', 'pessoas', 'cobranca', 'base_perdas', 'critica_perdas', 'parametros', 'ordem_menu', 'mercadinhos']
const ADM = { ...ADMIN, ...NOVO, permissoes: TODAS }
const CAMERAS = { ...ADM, id: 'c1', perfil_id: 'cameras', perfil_nome: 'Câmeras', permissoes: ['ocorrencias'] }
const COBRA = { ...ADM, id: 'c2', perfil_id: 'cobranca', perfil_nome: 'Cobrança', permissoes: ['cobranca'] }
const MERCS = [{ id: 'P', nome: 'Meridian', sindico_telefone: '5561988887777' }]
const PESSOA = { id: 'p1', numero: 7, nome: 'Ana', rotulo: 'Ana', mercadinho_id: 'P', mercadinho_nome: 'Meridian', apartamento: '302', telefone: '5561999998888', tem_foto: false, ocorrencias: 2, reincidente: true }
const SEM_NOME = { ...PESSOA, id: 'p2', numero: 12, nome: null, rotulo: 'Pessoa #12', telefone: null, apartamento: null, ocorrencias: 1, reincidente: false }

const ocorrencia = (id, numero) => ({ id, numero, data_hora: '2026-12-20T15:00:00Z', mercadinho_nome: 'Meridian', conferencias: [] })
const pend = (id, numero, saldo) => ({ id, pessoa_id: 'p1', pessoa_nome: 'Ana', pessoa_telefone: PESSOA.telefone, mercadinho_nome: 'Meridian', situacao: 'pendente', saldo, total: saldo, pago: 0,
  itens: [{ produto_codigo: '1', produto_nome: 'Coca', quantidade: 1, preco_venda: saldo, preco_cobrado: saldo, tipo: 'retirado' }], links: [], pagamentos: [], contatos: [], link_ativo: null, pix: null,
  evento_em: '2026-12-20T15:00:00Z', whatsapp_url: 'https://wa.me/5561999998888?text=x', ocorrencia: ocorrencia(`oc${numero}`, numero) })
const COBRANCA = { pessoa: PESSOA, pendencias: [pend('o1', 1, 11), pend('o2', 2, 6.6)], encerradas: [], total: 17.6, contatos: [], historico: [{ tipo: 'whatsapp', data: '2026-12-21T10:00:00Z', por_nome: 'Bia' }] }
const LISTA = { cobrar: [{ ...PESSOA, deve: 17.6, cobrancas: 2, orcamento_ids: ['o1', 'o2'], aguarda_baixa: false, contato: null }],
  encerrados: [{ ...PESSOA, id: 'p3', nome: 'Rui', rotulo: 'Rui', pago: 0, desistido: 9, encerrado_em: '2026-12-01T10:00:00Z' }], total: 17.6, sem_identificar: 1, mercadinhos: MERCS }

const base = (u, extra = {}) => simularApi({ 'GET /auth/eu': () => [200, u], 'GET /menu/ordem': () => [200, { grupos: [] }], 'GET /dashboard': () => [200, {}], 'GET /prevencao/pessoas': () => [200, LISTA],
  'GET /cobranca/pessoas/p1': () => [200, COBRANCA], 'GET /prevencao/identificar': () => [200, { pessoas: [{ ...SEM_NOME, situacao: 'aguardando', ocorrencia: ocorrencia('oc9', 9), envio: { id: 'e1', data: '2026-12-22T10:00:00Z', dias: 5, vezes: 1, sindico_nome: 'Sr. João' } }], mercadinhos: MERCS }],
  ...extra })

const menu = async () => {
  const nav = await screen.findByRole('navigation', { name: 'Menu principal' })
  const titulo = within(nav).queryByRole('button', { name: /Prevenção de perdas/ })
  if (titulo.getAttribute('aria-expanded') === 'false') await userEvent.click(titulo)
  return within(titulo.parentElement).getAllByRole('link').map((a) => a.textContent)
}

test('menu: três telas para o administrador; câmeras e cobrança veem só a sua', async () => {
  base(ADM); let r = renderizar('/', { logadoComo: ADM })
  expect(await menu()).toEqual(['Câmeras', 'Pessoas e cobrança', 'Resultados'])
  r.unmount(); base(CAMERAS); r = renderizar('/', { logadoComo: CAMERAS })
  expect(await menu()).toEqual(['Câmeras'])
  r.unmount(); base(COBRA); renderizar('/', { logadoComo: COBRA })
  expect(await menu()).toEqual(['Pessoas e cobrança'])
})

test('endereços antigos levam para as telas novas', async () => {
  base(ADM); let r = renderizar('/cobranca', { logadoComo: ADM })
  expect(await screen.findByRole('heading', { name: 'Pessoas e cobrança' })).toBeInTheDocument()
  r.unmount(); base(ADM); r = renderizar('/sindicos', { logadoComo: ADM })
  expect(await screen.findByRole('tab', { name: 'Identificar (1)' })).toHaveAttribute('aria-selected', 'true')
  r.unmount(); base(COBRA); r = renderizar('/ocorrencias', { logadoComo: COBRA })  // quem cobra não vê as câmeras
  expect(await screen.findByRole('heading', { name: 'Pessoas e cobrança' })).toBeInTheDocument()
  r.unmount(); base(COBRA); renderizar('/base-perdas', { logadoComo: COBRA })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('Identificar: anota a resposta do síndico e a pessoa vai para a cobrança', async () => {
  const chamadas = base(CAMERAS, { 'POST /sindicos/envios/e1/baixa': (c) => [200, { envio: { resultado: 'identificado', identificado: { nome: c.nome } }, outros_envios_baixados: 0 }] })
  renderizar('/ocorrencias?aba=identificar', { logadoComo: CAMERAS })
  const c = await screen.findByTestId('identificar')
  expect(c).toHaveTextContent('Pessoa #12')
  expect(c).toHaveTextContent('esperando há 5 dias')
  await userEvent.click(within(c).getByRole('button', { name: 'Síndico respondeu' }))
  await userEvent.type(screen.getByLabelText('Nome'), 'José')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar resposta' }))
  expect(await screen.findByText('Resposta anotada: José já está em Pessoas e cobrança.')).toBeInTheDocument()
  expect(chamadas.find((x) => x.metodo === 'POST').corpo).toMatchObject({ resultado: 'identificado', nome: 'José' })
})

test('lista: marca a pessoa e gera um Pix só com todas as ocorrências; Encerrados mostra quem teve desistência', async () => {
  const chamadas = base(COBRA, { 'POST /cobranca/pix-lote': () => [200, { gerados: 1, erros: [], pendencias: [], afetadas: [] }] })
  renderizar('/pessoas', { logadoComo: COBRA })
  expect(await screen.findByRole('tab', { name: /Cobrar \(1\) · R\$\s17,60/ })).toBeInTheDocument()
  await userEvent.click(screen.getByLabelText('Marcar Ana'))
  await userEvent.click(screen.getByRole('button', { name: /Gerar Pix das marcadas \(1/ }))
  await waitFor(() => expect(chamadas.find((c) => c.caminho === '/cobranca/pix-lote')?.corpo).toEqual({ orcamento_ids: ['o1', 'o2'], agrupar: true }))
  await userEvent.click(screen.getByRole('tab', { name: 'Encerrados (1)' }))
  expect(await screen.findByTestId('pessoa')).toHaveTextContent(/Rui.*Cobrança desistida R\$ 9,00/)
})

test('cobrança da pessoa: quem cobra registra pagamento, envia conferência e não vê Desistir', async () => {
  const chamadas = base(COBRA, { 'POST /cobranca/pessoas/p1/pagamentos': () => [201, { ...COBRANCA, total: 5.6, pendencias: [pend('o2', 2, 5.6)] }] })
  renderizar('/pessoas?cobrar=p1', { logadoComo: COBRA })
  expect(await screen.findByTestId('total-pessoa')).toHaveTextContent('R$ 17,60')
  expect(screen.queryByRole('button', { name: 'Desistir da cobrança' })).not.toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Cobrar pelo WhatsApp' })).toHaveAttribute('href', expect.stringContaining('wa.me/5561999998888'))
  const [o1] = screen.getAllByTestId('ocorrencia-cobrada')
  await userEvent.click(within(o1).getByRole('button', { name: 'Enviar conferência' }))
  expect(within(o1).getByRole('button', { name: 'Enviar conferência pelo WhatsApp' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Registrar pagamento' }))
  await userEvent.type(screen.getByLabelText('Valor recebido'), '12,00')
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar pagamento' }))
  expect(await screen.findByText('Pagamento registrado. Ainda falta R$ 5,60.')).toBeInTheDocument()
  expect(chamadas.find((c) => c.caminho.endsWith('/pagamentos')).corpo).toEqual({ valor: 12, forma: 'pix', observacao: null })
})

test('administrador desiste com confirmação e desfaz', async () => {
  const encerrada = { id: 'o1', situacao: 'cancelado', desistida: true, saldo: 17.6, pago: 0, em: '2026-12-27T10:00:00Z', motivo: 'mudou', ocorrencia: ocorrencia('oc1', 1) }
  const chamadas = base(ADM, {
    'POST /cobranca/pessoas/p1/desistir': () => [200, { ...COBRANCA, pendencias: [], total: 0, encerradas: [encerrada] }],
    'POST /cobranca/pessoas/p1/retomar': () => [200, COBRANCA] })
  renderizar('/pessoas?cobrar=p1', { logadoComo: ADM })
  await userEvent.click(await screen.findByRole('button', { name: 'Desistir da cobrança' }))
  expect(chamadas.some((c) => c.metodo === 'POST')).toBe(false)
  await userEvent.type(screen.getByLabelText('Motivo (opcional)'), 'mudou')
  await userEvent.click(screen.getByRole('button', { name: 'Sim, desistir da cobrança' }))
  expect(await screen.findByTestId('encerrada')).toHaveTextContent('Desistida R$ 17,60')
  await userEvent.click(screen.getByRole('button', { name: 'Desfazer a desistência' }))
  expect(await screen.findByTestId('total-pessoa')).toHaveTextContent('R$ 17,60')
})

test('ficha: só dados e ocorrências, sem orçamento; editar grava os dados', async () => {
  const chamadas = base(COBRA, {
    'GET /pessoas/p1': () => [200, { pessoa: PESSOA, orcamentos: [{ id: 'o1', ocorrencia_id: 'oc1', situacao: 'pendente', saldo: 11 }], ocorrencias: [{ id: 'oc1', numero: 1, data_hora: '2026-12-20T15:00:00Z', valor: 11 }], envios_sindico: [], contatos_cobranca: [], sindico: {} }],
    'PUT /pessoas/p1': () => [200, PESSOA] })
  renderizar('/pessoas?id=p1', { logadoComo: COBRA })
  const linha = await screen.findByTestId('ocorrencia-ficha')
  expect(linha).toHaveAttribute('href', '/ocorrencias?id=oc1')
  expect(linha).toHaveTextContent('Falta R$ 11,00')
  await userEvent.click(screen.getByRole('button', { name: 'Editar' }))
  await userEvent.clear(screen.getByLabelText('Apartamento'))
  await userEvent.type(screen.getByLabelText('Apartamento'), '404')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar' }))
  expect(await screen.findByText('Dados salvos.')).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo.apartamento).toBe('404')
  expect(chamadas.some((c) => c.caminho.includes('/orcamento'))).toBe(false)
})

test('quem cobra abre a ocorrência e altera por "Alterar ocorrência"', async () => {
  const orc = { id: 'o1', situacao: 'pendente', itens: [{ produto_codigo: '1', produto_nome: 'Coca', quantidade: 1, preco_venda: 10, preco_cobrado: 11 }], total: 11, saldo: 11, pago: 0, alteracoes: [] }
  base(COBRA, { 'GET /ocorrencias/oc1': () => [200, { ocorrencia: { ...ocorrencia('oc1', 1), situacao: 'concluida', midias: [], rostos: [] }, pessoa: { ...PESSOA, nome: null, tem_foto: true }, orcamento: orc, sugestoes: {}, pessoas_do_mercadinho: [] }],
    'GET /orcamentos/o1/produtos': () => [200, []] })
  renderizar('/ocorrencias?id=oc1', { logadoComo: COBRA })
  const alterar = await screen.findByRole('button', { name: 'Alterar ocorrência' })
  expect(screen.queryByRole('button', { name: 'Trocar data e hora' })).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Enviar foto ao síndico' })).not.toBeInTheDocument()  // é de quem vê as câmeras
  expect(screen.queryByRole('button', { name: 'Registrar outra ocorrência' })).not.toBeInTheDocument()
  await userEvent.click(alterar)
  expect(screen.getByRole('button', { name: 'Trocar data e hora' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Alterar os produtos' })).toBeInTheDocument()
})

test('Resultados: a conta fecha e a aba Produtos levados abre a base', async () => {
  base(ADM, { 'GET /prevencao/resultados': () => [200, { levado: 17.6, recebido: 4, a_receber: 6.6, perda: 7, ocorrencias: 2, pessoas_devendo: 1, recebido_no_periodo: 4, por_mercadinho: [], produtos: [], mercadinhos: MERCS }],
    'GET /perdas': () => [200, { linhas: [], produtos: [], totais: {}, mercadinhos: MERCS }] })
  renderizar('/base-perdas', { logadoComo: ADM })
  expect(await screen.findByTestId('resultado-conta')).toHaveTextContent(/R\$ 17,60.*R\$ 4,00.*R\$ 6,60.*R\$ 7,00/)
  await userEvent.click(screen.getByRole('tab', { name: 'Produtos levados' }))
  expect(await screen.findByTestId('perdas-vazia')).toBeInTheDocument()
})

test('Parâmetros: o administrador volta ao modelo anterior e o menu muda na hora', async () => {
  const p = { percentual_custo: 60, prazo_alerta_validade_dias: 30 }
  const chamadas = base(ADM, { 'GET /parametros': () => [200, p], 'PUT /parametros': (c) => [200, { ...p, ...c }] })
  renderizar('/parametros', { logadoComo: ADM })
  await userEvent.click(await screen.findByRole('button', { name: 'Voltar ao modelo anterior' }))
  expect(chamadas.some((c) => c.metodo === 'PUT')).toBe(false)
  await userEvent.click(screen.getByRole('button', { name: 'Sim, trocar' }))
  expect(await screen.findByText(/O modelo anterior voltou/)).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ modelo_prevencao: 'anterior' })
  expect(await menu()).toEqual(['Ocorrências', 'Desempenho na pesquisa', 'Base de perdas', 'Pessoas e orçamento', 'Síndicos', 'Cobrança'])
})

test('salvar a ordem no modelo novo guarda os links do anterior', () => {
  const salvos = [{ nome: 'A', caminhos: ['/ocorrencias', '/cobranca'] }, { nome: 'B', caminhos: ['/sindicos', '/pessoas'] }]
  const editados = montarGrupos(salvos, TELAS_NOVO, { manterVazios: true, novo: true }).map((g) => ({ nome: g.nome, caminhos: g.telas.map((t) => t.caminho) }))
  const r = comLinksEscondidos(editados, salvos, TELAS_NOVO)
  expect(r[0].caminhos).toContain('/cobranca')
  expect(r[1].caminhos).toContain('/sindicos')
  expect(r.flatMap((g) => g.caminhos).sort()).toEqual(TELAS.map((t) => t.caminho).sort())
})
