import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'validade'] }
const MERCS = [{ id: 'P', nome: 'Meridian' }, { id: 'A', nome: 'Lago' }]
const ITENS = [
  { id: 'v2', local: 'mercadinho', mercadinho_id: 'P', mercadinho_nome: 'Meridian', produto_codigo: '1001', produto_nome: 'TESTE Coca',
    quantidade: 2, validade: '2026-11-28', situacao_validade: 'vencido', dias_para_vencer: -2, custo_unitario: 6, valor: 12,
    sugestao: { mercadinho_id: 'A', mercadinho_nome: 'Lago', pedido: 9 } },
  { id: 'v1', local: 'mercadinho', mercadinho_id: 'P', mercadinho_nome: 'Meridian', produto_codigo: '1001', produto_nome: 'TESTE Coca',
    quantidade: 6, validade: '2026-12-07', situacao_validade: 'alerta', dias_para_vencer: 7, custo_unitario: 6, valor: 36,
    sugestao: { mercadinho_id: 'A', mercadinho_nome: 'Lago', pedido: 9 } },
  { id: 'lote-1', local: 'central', mercadinho_id: null, mercadinho_nome: 'Estoque central', produto_codigo: '1002', produto_nome: 'TESTE Água',
    quantidade: 20, validade: '2026-12-05', situacao_validade: 'alerta', dias_para_vencer: 5, custo_unitario: 1.5, valor: 30, sugestao: null },
]
const DADOS = { itens: ITENS, resumo: { vencidos: 1, vencendo: 2, valor: 78, prazo_dias: 30 }, mercadinhos: MERCS }

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/validade', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('lista mercadinhos e central com validade em destaque e sugestão de destino', async () => {
  const chamadas = simularApi({ 'GET /auth/eu': () => [200, U], 'GET /validade': () => [200, DADOS] })
  renderizar('/validade', { logadoComo: U })
  const itens = await screen.findAllByTestId('item-validade')
  expect(itens).toHaveLength(3)
  expect(itens[0]).toHaveTextContent('Vencido')
  expect(itens[1]).toHaveTextContent('Validade: 07/12/2026 (7 dias) Vence em breve')
  expect(itens[1]).toHaveTextContent('Sugestão: Lago (pede 9 no planograma)')
  expect(itens[2]).toHaveTextContent('Estoque central')
  expect(screen.getByTestId('resumo-validade')).toHaveTextContent('R$ 78,00')
  await userEvent.selectOptions(screen.getByLabelText('Onde'), 'central')
  expect(chamadas.at(-1).caminho).toBe('/validade?situacao=atencao&local=central')
})

test('vencido só pode ir para o central; vencendo sugere o mercadinho que pede mais', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /validade': () => [200, DADOS],
    'POST /validade/transferir': (c) => [201, { quantidade: c.quantidade, produto_nome: 'TESTE Coca', origem_nome: 'Meridian',
      destino_nome: c.destino.tipo === 'central' ? 'Estoque central' : 'Lago' }],
  })
  renderizar('/validade', { logadoComo: U })
  const [vencido, vencendo] = await screen.findAllByTestId('item-validade')
  await userEvent.click(within(vencido).getByRole('button', { name: 'Transferir' }))
  const para = within(vencido).getByLabelText('Para')
  expect(within(para).getAllByRole('option').map((o) => o.textContent)).toEqual(['Estoque central (devolução)'])
  await userEvent.click(within(vencido).getByRole('button', { name: 'Cancelar' }))

  await userEvent.click(within(vencendo).getByRole('button', { name: 'Transferir' }))
  expect(within(vencendo).getByLabelText('Para')).toHaveValue('A')
  const qtd = within(vencendo).getByLabelText('Quantidade')
  await userEvent.clear(qtd)
  await userEvent.type(qtd, '4')
  await userEvent.click(within(vencendo).getByRole('button', { name: 'Confirmar transferência' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Transferido: 4 un de TESTE Coca, de Meridian para Lago.')
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({
    origem: { tipo: 'mercadinho', registro_id: 'v1' }, destino: { tipo: 'mercadinho', mercadinho_id: 'A' }, quantidade: 4 })
})

test('do central para um mercadinho e histórico de transferências', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /validade': () => [200, DADOS],
    'POST /validade/transferir': () => [201, { quantidade: 5, produto_nome: 'TESTE Água', origem_nome: 'Estoque central', destino_nome: 'Meridian' }],
    'GET /validade/transferencias': () => [200, [{ id: 't1', produto_nome: 'TESTE Água', quantidade: 5, origem_nome: 'Estoque central',
      destino_nome: 'Meridian', validade: '2026-12-05', valor: 7.5, motivo: 'Validade próxima', data: '2026-11-30T01:00:00Z', funcionario_nome: 'Admin Teste' }]],
  })
  renderizar('/validade', { logadoComo: U })
  const central = (await screen.findAllByTestId('item-validade'))[2]
  await userEvent.click(within(central).getByRole('button', { name: 'Transferir' }))
  await userEvent.selectOptions(within(central).getByLabelText('Para'), 'P')
  await userEvent.click(within(central).getByRole('button', { name: 'Confirmar transferência' }))
  await screen.findByRole('status')
  expect(chamadas.find((c) => c.metodo === 'POST').corpo.origem).toEqual({ tipo: 'central', lote_id: 'lote-1' })
  await userEvent.click(screen.getByRole('tab', { name: 'Histórico de transferências' }))
  const t = await screen.findByTestId('item-transferencia')
  expect(t).toHaveTextContent('Estoque central → Meridian')
  expect(t).toHaveTextContent('R$ 7,50 pelo custo')
  expect(t).toHaveTextContent('Admin Teste')
})
