import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'acerto_estoque'] }
const LEV = { id: 'a1', numero: 2, situacao: 'aberto', local: 'central', local_nome: 'Estoque central', criado_em: '2026-12-03T10:00:00Z', criado_por_nome: 'Admin Teste', meu: true }
const COCA = { produto_codigo: '1001', produto_nome: 'TESTE Coca', codigo_barras: '789', saldo: 20, quantidade: 20, diferenca: 0, salvo: false, aba: 'todos' }
const BACON = { produto_codigo: '2001', produto_nome: 'TESTE Pipoca Bacon', codigo_barras: null, saldo: 4, quantidade: 4, diferenca: 0, salvo: false, aba: 'todos' }
const resumo = { salvos: 0, todos: 2, menor: 0, maior: 0, para_menos: 0, para_mais: 0, achado_ocorrencia: 0 }
const ESTADO = { acerto: LEV, produtos: [COCA, BACON], ultima_contagem: '2026-11-30T15:30:00Z', resumo }
const locais = ({ central = null, p = null, ultima = null } = {}) => ({
  locais: [{ local: 'central', mercadinho_id: null, nome: 'Estoque central', aberto: central, ultima_contagem: ultima },
    { local: 'mercadinho', mercadinho_id: 'P', nome: 'Mercadinho P', aberto: p, ultima_contagem: null }],
  fechados: [],
})

async function escolher(nome) {
  await userEvent.selectOptions(await screen.findByLabelText('Onde vai contar?'), screen.getByRole('option', { name: new RegExp(`^${nome}`) }))
}

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/levantamento-quebras', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('menu mostra Levantamento de quebras e o endereço antigo do Acerto leva para ele', async () => {
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /acertos': () => [200, locais()] })
  renderizar('/acerto-estoque', { logadoComo: U })
  expect(await screen.findByRole('heading', { name: 'Levantamento de quebras' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Levantamento de quebras' })).toBeInTheDocument()
  expect(screen.queryByText('Acerto de estoque')).not.toBeInTheDocument()
  await escolher('Estoque central')
  expect(screen.getByTestId('cabecalho-datas')).toHaveTextContent('Última contagem: nenhuma ainda')
})

test('quantidade editável com − e +, produto muda de aba e tudo é salvo de uma vez ao voltar', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, locais({ ultima: '2026-11-30T15:30:00Z' })],
    'POST /acertos': () => [201, ESTADO],
    'GET /acertos/a1': () => [200, ESTADO],
    'PUT /acertos/a1/itens': () => [200, ESTADO],
  })
  renderizar('/levantamento-quebras', { logadoComo: U })
  await escolher('Estoque central')
  await userEvent.click(await screen.findByRole('button', { name: 'Novo levantamento' }))
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ local: 'central' })
  expect(await screen.findByRole('tab', { name: 'Todos os produtos (2)' })).toHaveAttribute('aria-selected', 'true')
  const cab = screen.getByTestId('cabecalho-datas')
  expect(cab).toHaveTextContent(`Última contagem: ${new Date('2026-11-30T15:30:00Z').toLocaleString('pt-BR')}`)
  expect(cab).toHaveTextContent('Hoje:')

  // o campo vem vazio; − e + só funcionam com a quantidade da quebra digitada
  const [coca] = screen.getAllByTestId('item-todos')
  const campo = within(coca).getByLabelText('Quantidade da quebra de TESTE Coca')
  expect(campo).toHaveValue(null)
  expect(within(coca).getByRole('button', { name: 'Menos TESTE Coca' })).toBeDisabled()
  expect(within(coca).getByRole('button', { name: 'Mais TESTE Coca' })).toBeDisabled()
  // estoque 20, achamos 17: digita 3 e toca −
  await userEvent.type(campo, '3')
  await userEvent.click(within(coca).getByRole('button', { name: 'Menos TESTE Coca' }))
  expect(screen.getByRole('tab', { name: 'Todos os produtos (1)' })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Menor (1)' })).toBeInTheDocument()
  expect(screen.getByText('TESTE Coca: -3 un. Foi para Menor.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('tab', { name: 'Menor (1)' }))
  const item = screen.getByTestId('item-menor')
  expect(within(item).getByLabelText('Quantidade da quebra de TESTE Coca')).toHaveValue(3)
  expect(within(item).getByText('-3 · contado 17')).toBeInTheDocument()
  expect(within(item).getByRole('button', { name: 'Menos TESTE Coca' })).toHaveAttribute('aria-pressed', 'true')

  // Bacon: estoque 4, contamos 6: digita 2 e toca +
  await userEvent.click(screen.getByRole('tab', { name: 'Todos os produtos (1)' }))
  await userEvent.type(screen.getByLabelText('Quantidade da quebra de TESTE Pipoca Bacon'), '2')
  expect(screen.getByRole('tab', { name: 'Maior (0)' })).toBeInTheDocument() // só digitar não muda de aba
  await userEvent.click(screen.getByRole('button', { name: 'Mais TESTE Pipoca Bacon' }))
  expect(screen.getByRole('tab', { name: 'Maior (1)' })).toBeInTheDocument()
  expect(screen.getByText(/2 produto\(s\) a salvar ao sair/)).toBeInTheDocument()

  expect(chamadas.some((c) => c.metodo === 'PUT')).toBe(false) // nada salvo ainda
  await userEvent.click(screen.getByRole('button', { name: 'Voltar' }))
  const puts = chamadas.filter((c) => c.metodo === 'PUT')
  expect(puts).toHaveLength(1)
  expect(puts[0].corpo).toEqual({ itens: [{ produto_codigo: '1001', diferenca: -3 }, { produto_codigo: '2001', diferenca: 2 }] })
  expect(await screen.findByLabelText('Onde vai contar?')).toBeInTheDocument()
})

test('trocar de tela também salva o que foi mexido', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, locais({ central: LEV })],
    'GET /acertos/a1': () => [200, ESTADO],
    'PUT /acertos/a1/itens': () => [200, ESTADO],
  })
  renderizar('/levantamento-quebras', { logadoComo: U })
  await escolher('Estoque central')
  await userEvent.click(await screen.findByRole('button', { name: 'Continuar' }))
  await userEvent.type(await screen.findByLabelText('Quantidade da quebra de TESTE Pipoca Bacon'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Mais TESTE Pipoca Bacon' }))
  expect(screen.getByRole('tab', { name: 'Maior (1)' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('link', { name: 'Início' }))
  const put = chamadas.find((c) => c.metodo === 'PUT')
  expect(put.corpo).toEqual({ itens: [{ produto_codigo: '2001', diferenca: 1 }] })
})

test('concluir salva o pendente e depois ajusta o saldo', async () => {
  const fechado = { ...ESTADO, acerto: { ...LEV, situacao: 'fechado', ajustes: 1, fechado_em: '2026-12-03T11:00:00Z', fechado_por_nome: 'Admin Teste' },
    produtos: [{ ...COCA, quantidade: 19, diferenca: -1, salvo: true, aba: 'menor' }] }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, locais({ central: LEV })],
    'GET /acertos/a1': () => [200, ESTADO],
    'PUT /acertos/a1/itens': () => [200, ESTADO],
    'POST /acertos/a1/fechar': () => [200, fechado],
  })
  renderizar('/levantamento-quebras', { logadoComo: U })
  await escolher('Estoque central')
  await userEvent.click(await screen.findByRole('button', { name: 'Continuar' }))
  const concluir = await screen.findByRole('button', { name: 'Concluir levantamento' })
  expect(concluir).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Quantidade da quebra de TESTE Coca'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Menos TESTE Coca' }))
  await userEvent.click(concluir)
  expect(screen.getByText(/Menor −1 un e Maior \+0 un/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Sim, concluir e ajustar o saldo' }))
  expect(await screen.findByText(/Saldo do central ajustado em 1 produto/)).toBeInTheDocument()
  const ordem = chamadas.filter((c) => c.metodo !== 'GET').map((c) => `${c.metodo} ${c.caminho}`)
  expect(ordem).toEqual(['PUT /acertos/a1/itens', 'POST /acertos/a1/fechar'])
  await userEvent.click(screen.getByRole('tab', { name: 'Menor (1)' }))
  expect(screen.getByTestId('item-menor')).toHaveTextContent('Quebra: -1 un (contado 19)')
})

test('mercadinho: escolhe o local, mostra o que foi achado em ocorrência e concluir não mexe no saldo', async () => {
  const levP = { ...LEV, id: 'm1', local: 'mercadinho', local_nome: 'Mercadinho P', mercadinho_id: 'P' }
  const coca = { ...COCA, saldo: 10, quantidade: 7, diferenca: -3, salvo: true, aba: 'menor', achado_ocorrencia: 2, quebra_restante: 1,
    conferido_por_nome: 'Ana', conferido_em: '2026-12-03T10:05:00Z' }
  const estado = { acerto: levP, produtos: [coca, { ...BACON, saldo: 8, quantidade: 8 }], ultima_contagem: null,
    resumo: { ...resumo, salvos: 1, todos: 1, menor: 1, para_menos: 3, achado_ocorrencia: 2 } }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, locais()],
    'POST /acertos': () => [201, estado],
    'GET /acertos/m1': () => [200, estado],
    'POST /acertos/m1/fechar': () => [200, { ...estado, acerto: { ...levP, situacao: 'fechado', fechado_em: '2026-12-03T11:00:00Z', fechado_por_nome: 'Ana' } }],
  })
  renderizar('/levantamento-quebras', { logadoComo: U })
  await escolher('Mercadinho P')
  expect(screen.getByText(/só registra: o estoque do mercadinho é ajustado no TouchPay/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Novo levantamento' }))
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ local: 'mercadinho', mercadinho_id: 'P' })
  expect(await screen.findByRole('heading', { name: 'Levantamento nº 2 · Mercadinho P' })).toBeInTheDocument()
  expect(screen.getByText(/Achado em ocorrências:/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('tab', { name: 'Menor (1)' }))
  expect(screen.getByTestId('achado')).toHaveTextContent('Achado em ocorrência: 2 un · Quebra que falta achar: 1 un')
  await userEvent.click(screen.getByRole('button', { name: 'Concluir levantamento' }))
  expect(screen.getByText(/As faltas continuam sendo abatidas pelas ocorrências/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Sim, concluir' }))
  expect(await screen.findByText('Levantamento concluído.')).toBeInTheDocument()
})

test('quebra maior que o estoque é barrada e Desfazer volta para Todos os produtos', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, locais({ central: LEV })],
    'GET /acertos/a1': () => [200, ESTADO],
    'PUT /acertos/a1/itens': () => [200, ESTADO],
  })
  renderizar('/levantamento-quebras', { logadoComo: U })
  await escolher('Estoque central')
  await userEvent.click(await screen.findByRole('button', { name: 'Continuar' }))
  await userEvent.type(await screen.findByLabelText('Quantidade da quebra de TESTE Pipoca Bacon'), '5')
  await userEvent.click(screen.getByRole('button', { name: 'Menos TESTE Pipoca Bacon' }))
  expect(screen.getByText('TESTE Pipoca Bacon: a quebra (5) é maior que o estoque (4).')).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Menor (0)' })).toBeInTheDocument()
  // com 4 vai
  const campo = screen.getByLabelText('Quantidade da quebra de TESTE Pipoca Bacon')
  await userEvent.clear(campo)
  await userEvent.type(campo, '4')
  await userEvent.click(screen.getByRole('button', { name: 'Menos TESTE Pipoca Bacon' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Menor (1)' }))
  await userEvent.click(screen.getByRole('button', { name: 'Desfazer TESTE Pipoca Bacon' }))
  expect(screen.getByRole('tab', { name: 'Menor (0)' })).toBeInTheDocument()
  expect(screen.getByText('TESTE Pipoca Bacon voltou para Todos os produtos.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Voltar' }))
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ itens: [{ produto_codigo: '2001', diferenca: 0 }] })
})

test('marcou errado: trocar o número corrige a quebra na hora e o outro sinal inverte', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, locais({ central: LEV })],
    'GET /acertos/a1': () => [200, ESTADO],
    'PUT /acertos/a1/itens': () => [200, ESTADO],
  })
  renderizar('/levantamento-quebras', { logadoComo: U })
  await escolher('Estoque central')
  await userEvent.click(await screen.findByRole('button', { name: 'Continuar' }))
  const campo = await screen.findByLabelText('Quantidade da quebra de TESTE Coca')
  await userEvent.type(campo, '3')
  await userEvent.click(screen.getByRole('button', { name: 'Menos TESTE Coca' }))
  expect(screen.getByRole('tab', { name: 'Menor (1)' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('tab', { name: 'Menor (1)' }))
  // digitou 3 mas era 2: troca o número sem Desfazer
  const c2 = screen.getByLabelText('Quantidade da quebra de TESTE Coca')
  await userEvent.clear(c2)
  await userEvent.type(c2, '2')
  expect(screen.getByText(/-2 · contado 18/)).toBeInTheDocument()
  // tocou − sem querer, era +: toca + e vai para Maior
  await userEvent.click(screen.getByRole('button', { name: 'Mais TESTE Coca' }))
  expect(screen.getByRole('tab', { name: 'Maior (1)' })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Menor (0)' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Voltar' }))
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ itens: [{ produto_codigo: '1001', diferenca: 2 }] })
})

test('08/12: cada operador abre o seu; em andamento aparece para todos e o de outro só se vê', async () => {
  const meu = { ...LEV, id: 'a1', numero: 2, meu: true }
  const outro = { ...LEV, id: 'a3', numero: 3, criado_por_nome: 'TESTE Bruno Lima', meu: false }
  const lista = {
    locais: [{ local: 'central', mercadinho_id: null, nome: 'Estoque central', aberto: meu, em_andamento: [meu, outro], ultima_contagem: null },
      { local: 'mercadinho', mercadinho_id: 'P', nome: 'Mercadinho P', aberto: null, em_andamento: [], ultima_contagem: null }],
    em_andamento: [{ ...meu, local_nome: 'Estoque central' }, { ...outro, local_nome: 'Estoque central' }],
    fechados: [],
  }
  const doOutro = { ...ESTADO, acerto: outro, produtos: [{ ...COCA, em_outro: undefined }, BACON] }
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /acertos': () => [200, lista], 'GET /acertos/a3': () => [200, doOutro] })
  renderizar('/levantamento-quebras', { logadoComo: U })
  const cartao = await screen.findByTestId('em-andamento')
  expect(within(cartao).getAllByText('Em andamento', { selector: '.etiqueta' })).toHaveLength(2)
  expect(cartao).toHaveTextContent('TESTE Bruno Lima')
  expect(within(cartao).getByRole('button', { name: 'Continuar' })).toBeInTheDocument()
  await escolher('Estoque central')
  expect(screen.getByRole('option', { name: 'Estoque central (seu em andamento)' })).toBeInTheDocument()
  expect(screen.getByTestId('outros-aqui')).toHaveTextContent('nº 3 de TESTE Bruno Lima')

  await userEvent.click(within(cartao).getByRole('button', { name: 'Ver' }))
  expect(await screen.findByTestId('situacao')).toHaveTextContent('Em andamento')
  expect(screen.getByText(/só vê/)).toBeInTheDocument()
  expect(screen.queryByLabelText('Quantidade da quebra de TESTE Coca')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Concluir levantamento' })).not.toBeInTheDocument()
  // o administrador pode cancelar o esquecido
  expect(screen.getByRole('button', { name: 'Cancelar levantamento de TESTE Bruno Lima' })).toBeInTheDocument()
})

test('08/12: produto já lançado no levantamento de outro operador fica bloqueado', async () => {
  const estado = { ...ESTADO, produtos: [{ ...COCA, em_outro: { numero: 3, criado_por_nome: 'TESTE Bruno Lima' } }, BACON] }
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /acertos': () => [200, locais()], 'POST /acertos': () => [201, estado], 'GET /acertos/a1': () => [200, estado] })
  renderizar('/levantamento-quebras', { logadoComo: U })
  await escolher('Estoque central')
  await userEvent.click(await screen.findByRole('button', { name: 'Novo levantamento' }))
  expect(await screen.findByTestId('em-outro')).toHaveTextContent('Já lançado no levantamento nº 3 de TESTE Bruno Lima')
  expect(screen.queryByLabelText('Quantidade da quebra de TESTE Coca')).not.toBeInTheDocument()
  expect(screen.getByLabelText('Quantidade da quebra de TESTE Pipoca Bacon')).toBeInTheDocument()
  expect(screen.getByTestId('situacao')).toHaveTextContent('Em andamento')
})
