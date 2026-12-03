import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'acerto_estoque'] }
const LEV = { id: 'a1', numero: 2, situacao: 'aberto', criado_em: '2026-12-03T10:00:00Z', criado_por_nome: 'Admin Teste' }
const COCA = { produto_codigo: '1001', produto_nome: 'TESTE Coca', codigo_barras: '789', saldo: 20, quantidade: 20, diferenca: 0, salvo: false, aba: 'todos' }
const BACON = { produto_codigo: '2001', produto_nome: 'TESTE Pipoca Bacon', codigo_barras: null, saldo: 4, quantidade: 4, diferenca: 0, salvo: false, aba: 'todos' }
const resumo = { salvos: 0, todos: 2, menor: 0, maior: 0, para_menos: 0, para_mais: 0 }
const ESTADO = { acerto: LEV, produtos: [COCA, BACON], ultima_contagem: '2026-11-30T15:30:00Z', resumo }

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/levantamento-quebras', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('menu mostra Levantamento de quebras e o endereço antigo do Acerto leva para ele', async () => {
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /acertos': () => [200, { aberto: null, fechados: [], ultima_contagem: null }] })
  renderizar('/acerto-estoque', { logadoComo: U })
  expect(await screen.findByRole('heading', { name: 'Levantamento de quebras' })).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Levantamento de quebras' })).toBeInTheDocument()
  expect(screen.queryByText('Acerto de estoque')).not.toBeInTheDocument()
  expect(screen.getByTestId('cabecalho-datas')).toHaveTextContent('Última contagem: nenhuma ainda')
})

test('quantidade editável com − e +, produto muda de aba e tudo é salvo de uma vez ao voltar', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, { aberto: null, fechados: [], ultima_contagem: '2026-11-30T15:30:00Z' }],
    'POST /acertos': () => [201, ESTADO],
    'GET /acertos/a1': () => [200, ESTADO],
    'PUT /acertos/a1/itens': () => [200, ESTADO],
  })
  renderizar('/levantamento-quebras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Novo levantamento' }))
  expect(await screen.findByRole('tab', { name: 'Todos os produtos (2)' })).toHaveAttribute('aria-selected', 'true')
  const cab = screen.getByTestId('cabecalho-datas')
  expect(cab).toHaveTextContent(`Última contagem: ${new Date('2026-11-30T15:30:00Z').toLocaleString('pt-BR')}`)
  expect(cab).toHaveTextContent('Hoje:')

  const [coca] = screen.getAllByTestId('item-todos')
  expect(within(coca).getByLabelText('Quantidade de TESTE Coca')).toHaveValue(20)
  await userEvent.click(within(coca).getByRole('button', { name: 'Diminuir TESTE Coca' }))
  // foi direto para Menor
  expect(screen.getByRole('tab', { name: 'Todos os produtos (1)' })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Menor (1)' })).toBeInTheDocument()
  expect(screen.getByText('TESTE Coca: 19 un. Foi para Menor.')).toBeInTheDocument()

  await userEvent.click(screen.getByRole('tab', { name: 'Menor (1)' }))
  const campo = screen.getByLabelText('Quantidade de TESTE Coca')
  await userEvent.clear(campo)
  await userEvent.type(campo, '17{Enter}')
  expect(within(screen.getByTestId('item-menor')).getByText('-3')).toBeInTheDocument()

  // Bacon digitado acima do saldo vai para Maior (ao sair do campo)
  await userEvent.click(screen.getByRole('tab', { name: 'Todos os produtos (1)' }))
  const bacon = screen.getByLabelText('Quantidade de TESTE Pipoca Bacon')
  await userEvent.clear(bacon)
  await userEvent.type(bacon, '6')
  expect(screen.getByRole('tab', { name: 'Maior (0)' })).toBeInTheDocument() // ainda digitando
  await userEvent.tab()
  expect(screen.getByRole('tab', { name: 'Maior (1)' })).toBeInTheDocument()
  expect(screen.getByText(/2 produto\(s\) a salvar ao sair/)).toBeInTheDocument()

  expect(chamadas.some((c) => c.metodo === 'PUT')).toBe(false) // nada salvo ainda
  await userEvent.click(screen.getByRole('button', { name: 'Voltar' }))
  const puts = chamadas.filter((c) => c.metodo === 'PUT')
  expect(puts).toHaveLength(1)
  expect(puts[0].corpo).toEqual({ itens: [{ produto_codigo: '1001', quantidade: 17 }, { produto_codigo: '2001', quantidade: 6 }] })
  expect(await screen.findByRole('button', { name: 'Novo levantamento' })).toBeInTheDocument()
})

test('trocar de tela também salva o que foi mexido', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, { aberto: LEV, fechados: [], ultima_contagem: null }],
    'GET /acertos/a1': () => [200, ESTADO],
    'PUT /acertos/a1/itens': () => [200, ESTADO],
  })
  renderizar('/levantamento-quebras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Continuar' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Aumentar TESTE Pipoca Bacon' }))
  expect(screen.getByRole('tab', { name: 'Maior (1)' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('link', { name: 'Início' }))
  const put = chamadas.find((c) => c.metodo === 'PUT')
  expect(put.corpo).toEqual({ itens: [{ produto_codigo: '2001', quantidade: 5 }] })
})

test('concluir salva o pendente e depois ajusta o saldo', async () => {
  const fechado = { ...ESTADO, acerto: { ...LEV, situacao: 'fechado', ajustes: 1, fechado_em: '2026-12-03T11:00:00Z', fechado_por_nome: 'Admin Teste' },
    produtos: [{ ...COCA, quantidade: 19, diferenca: -1, salvo: true, aba: 'menor' }] }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, { aberto: LEV, fechados: [], ultima_contagem: null }],
    'GET /acertos/a1': () => [200, ESTADO],
    'PUT /acertos/a1/itens': () => [200, ESTADO],
    'POST /acertos/a1/fechar': () => [200, fechado],
  })
  renderizar('/levantamento-quebras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Continuar' }))
  const concluir = await screen.findByRole('button', { name: 'Concluir levantamento' })
  expect(concluir).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Diminuir TESTE Coca' }))
  await userEvent.click(concluir)
  expect(screen.getByText(/Menor −1 un e Maior \+0 un/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Sim, concluir e ajustar o saldo' }))
  expect(await screen.findByText(/Saldo do central ajustado em 1 produto/)).toBeInTheDocument()
  const ordem = chamadas.filter((c) => c.metodo !== 'GET').map((c) => `${c.metodo} ${c.caminho}`)
  expect(ordem).toEqual(['PUT /acertos/a1/itens', 'POST /acertos/a1/fechar'])
  await userEvent.click(screen.getByRole('tab', { name: 'Menor (1)' }))
  expect(screen.getByTestId('item-menor')).toHaveTextContent('Contado: 19 un (-1)')
})
