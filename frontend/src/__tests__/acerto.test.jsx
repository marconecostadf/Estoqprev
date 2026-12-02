import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'acerto_estoque'] }
const ACERTO = { id: 'a1', numero: 1, situacao: 'aberto', criado_em: '2026-11-30T10:00:00Z', criado_por_nome: 'Admin Teste' }
const COCA = { produto_codigo: '1001', produto_nome: 'TESTE Coca', codigo_barras: '789', saldo: 20 }
const BACON = { produto_codigo: '2001', produto_nome: 'TESTE Pipoca Bacon', codigo_barras: null, saldo: 4 }
const vazio = { conferidos: 0, a_conferir: 2, para_mais: 0, para_menos: 0 }

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/acerto-estoque', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('novo acerto: − e + mudam a quantidade, salvar leva para Conferido e fechar pede confirmação', async () => {
  let estado = { acerto: ACERTO, a_conferir: [COCA, BACON], conferidos: [], resumo: vazio }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, { aberto: null, fechados: [] }],
    'POST /acertos': () => [201, estado],
    'GET /acertos/a1': () => [200, estado],
    'PUT /acertos/a1/itens': (c) => {
      estado = { ...estado, a_conferir: [BACON],
        conferidos: [{ id: 'i1', ...COCA, saldo_ao_salvar: 20, quantidade: c.quantidade, diferenca: c.quantidade - 20,
          conferido_por_nome: 'Admin Teste', conferido_em: 'x' }],
        resumo: { conferidos: 1, a_conferir: 1, para_mais: 0, para_menos: 20 - c.quantidade } }
      return [200, estado]
    },
    'POST /acertos/a1/fechar': () => [200, { ...estado, acerto: { ...ACERTO, situacao: 'fechado', ajustes: 1, fechado_em: '2026-11-30T11:00:00Z', fechado_por_nome: 'Admin Teste' } }],
  })
  renderizar('/acerto-estoque', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Novo acerto' }))
  expect(await screen.findByRole('tab', { name: 'A conferir (2)' })).toHaveAttribute('aria-selected', 'true')
  const [coca] = screen.getAllByTestId('item-a-conferir')
  const campo = within(coca).getByLabelText('Quantidade de TESTE Coca')
  expect(campo).toHaveValue(20)
  await userEvent.click(within(coca).getByRole('button', { name: 'Diminuir TESTE Coca' }))
  await userEvent.click(within(coca).getByRole('button', { name: 'Diminuir TESTE Coca' }))
  await userEvent.click(within(coca).getByRole('button', { name: 'Aumentar TESTE Coca' }))
  expect(campo).toHaveValue(19)
  await userEvent.clear(campo)
  await userEvent.type(campo, '17')
  expect(within(coca).getByText('-3')).toBeInTheDocument()
  await userEvent.click(within(coca).getByRole('button', { name: 'Salvar' }))
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ produto_codigo: '1001', quantidade: 17 })
  expect(await screen.findByRole('tab', { name: 'A conferir (1)' })).toBeInTheDocument()
  expect(screen.getAllByTestId('item-a-conferir')).toHaveLength(1)
  await userEvent.click(screen.getByRole('tab', { name: 'Conferido (1)' }))
  expect(screen.getByTestId('item-conferido')).toHaveTextContent('Salvo: 17 un (-3)')
  expect(chamadas.some((c) => c.caminho === '/acertos/a1/fechar')).toBe(false)
  await userEvent.click(screen.getByRole('button', { name: 'Fechar acerto' }))
  await userEvent.click(screen.getByRole('button', { name: 'Sim, fechar e ajustar o saldo' }))
  expect(await screen.findByText(/Saldo do central ajustado em 1 produto/)).toBeInTheDocument()
})

test('continua o acerto aberto e volta um item para A conferir', async () => {
  const conferido = { id: 'i1', ...COCA, saldo_ao_salvar: 20, quantidade: 22, diferenca: 2, conferido_por_nome: 'Ana', conferido_em: 'x' }
  let estado = { acerto: ACERTO, a_conferir: [BACON], conferidos: [conferido], resumo: { conferidos: 1, a_conferir: 1, para_mais: 2, para_menos: 0 } }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /acertos': () => [200, { aberto: ACERTO, fechados: [] }],
    'GET /acertos/a1': () => [200, estado],
    'DELETE /acertos/a1/itens/1001': () => [200, (estado = { ...estado, a_conferir: [COCA, BACON], conferidos: [], resumo: vazio })],
  })
  renderizar('/acerto-estoque', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Continuar' }))
  await userEvent.click(await screen.findByRole('tab', { name: 'Conferido (1)' }))
  await userEvent.click(screen.getByRole('button', { name: 'Voltar para A conferir' }))
  expect(chamadas.some((c) => c.metodo === 'DELETE')).toBe(true)
  expect(await screen.findByText('TESTE Coca voltou para A conferir.')).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Conferido (0)' })).toBeInTheDocument()
})
