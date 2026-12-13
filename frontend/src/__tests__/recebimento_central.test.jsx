import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, nome: 'Rita Teste', permissoes: [...ADMIN.permissoes, 'recebimento_central'] }
const REC = { id: 'r1', produto_codigo: '1001', produto_nome: 'TESTE Coca', codigo_barras: '789001', quantidade: 6, custo_unitario: 8,
  origem: 'compra_excedente', origem_nome: 'Compra (quantidade a mais)', comprado_por_nome: 'Ana Teste', criado_em: '2026-12-06T12:00:00Z' }

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/recebimento-central', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('confere a quantidade, exige a validade e confirma', async () => {
  let lista = [REC]
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /recebimento-central': () => [200, lista],
    'POST /recebimento-central/r1/confirmar': (c) => { lista = []; return [200, { divergencia: c.quantidade_recebida - 6 }] },
  })
  renderizar('/recebimento-central', { logadoComo: U })
  const item = await screen.findByTestId('item-recebimento-central')
  expect(item).toHaveTextContent('TESTE Coca · 789001')
  expect(item).toHaveTextContent('Comprado: 6 un')
  expect(item).toHaveTextContent('Compra (quantidade a mais) · comprado por Ana Teste')
  await userEvent.click(within(item).getByRole('button', { name: 'Confirmar recebimento' }))
  expect(screen.getByRole('alert')).toHaveTextContent('informe a validade')
  expect(chamadas.some((c) => c.metodo === 'POST')).toBe(false)
  const qtd = within(item).getByLabelText('Quantidade que chegou')
  await userEvent.clear(qtd)
  await userEvent.type(qtd, '5')
  expect(within(item).getByTestId('divergencia')).toHaveTextContent('1 a menos')
  await userEvent.type(within(item).getByLabelText('Observação'), '1 amassado')
  const val = within(item).getByLabelText('Validade')
  expect(val).toHaveAttribute('inputmode', 'numeric')
  await userEvent.type(val, '30012027')
  await userEvent.click(within(item).getByRole('button', { name: 'Confirmar recebimento' }))
  expect(await screen.findByRole('status')).toHaveTextContent('divergência de -1 un')
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({
    quantidade_recebida: 5, validade: '2027-01-30', sem_validade: false, observacao: '1 amassado' })
  expect(await screen.findByText('Nada a receber agora.')).toBeInTheDocument()
})

test('Desconsiderar pergunta antes e tira o registro sem confirmar recebimento', async () => {
  let lista = [REC]
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /recebimento-central': () => [200, lista],
    'POST /recebimento-central/r1/desconsiderar': () => { lista = []; return [200, { ...REC, situacao: 'desconsiderado' }] },
  })
  renderizar('/recebimento-central', { logadoComo: U })
  const item = await screen.findByTestId('item-recebimento-central')
  await userEvent.click(within(item).getByRole('button', { name: 'Desconsiderar' }))
  expect(within(item).getByTestId('confirmar-desconsiderar')).toHaveTextContent('nenhuma quantidade é alterada')
  await userEvent.click(within(item).getByRole('button', { name: 'Não' }))
  expect(within(item).queryByTestId('confirmar-desconsiderar')).not.toBeInTheDocument()
  expect(chamadas.some((c) => c.metodo === 'POST')).toBe(false)
  await userEvent.click(within(item).getByRole('button', { name: 'Desconsiderar' }))
  await userEvent.click(within(item).getByRole('button', { name: 'Sim, desconsiderar' }))
  expect(await screen.findByRole('status')).toHaveTextContent('TESTE Coca: registro desconsiderado')
  expect(chamadas.filter((c) => c.metodo === 'POST').map((c) => c.url || c.caminho)).toHaveLength(1)
  expect(await screen.findByText('Nada a receber agora.')).toBeInTheDocument()
})
