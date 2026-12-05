import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'estoque_central'] }
const NIVEIS = [
  { produto_codigo: '8001', nome: 'TESTE Detergente', saldo: 3, estoque_critico: 0, estoque_ideal: 0, sugestao_critico: 4, sugestao_ideal: 18, mercadinhos: 3, abaixo: false },
  { produto_codigo: '8003', nome: 'TESTE Sabão', saldo: 2, estoque_critico: 5, estoque_ideal: 12, sugestao_critico: 0, sugestao_ideal: 0, mercadinhos: 0, abaixo: true },
]

test('aba Estoque crítico: usa a sugestão, salva crítico e ideal e filtra os que precisam comprar', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /central/saldo': () => [200, { produtos: [], prazo_alerta_dias: 30 }],
    'GET /central/alertas': () => [200, { vencidos: [], vencendo: [] }],
    'GET /central/niveis': () => [200, NIVEIS],
    'PUT /central/niveis/8001': () => [200, { ok: true }],
  })
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Estoque crítico' }))
  const linhas = await screen.findAllByTestId('nivel-central')
  expect(linhas).toHaveLength(2)
  expect(linhas[0]).toHaveTextContent('Sugestão pelos 3 mercadinho(s): crítico 4 · ideal 18')
  expect(within(linhas[1]).getByText('Comprar')).toBeInTheDocument()
  await userEvent.click(within(linhas[0]).getByRole('button', { name: 'Usar sugestão' }))
  await userEvent.click(within(linhas[0]).getByRole('button', { name: 'Salvar' }))
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ estoque_critico: 4, estoque_ideal: 18 })
  expect(await screen.findByText('Níveis de TESTE Detergente salvos.')).toBeInTheDocument()
  await userEvent.click(screen.getByLabelText('Só os que precisam comprar'))
  expect(screen.getAllByTestId('nivel-central')).toHaveLength(1)
})
