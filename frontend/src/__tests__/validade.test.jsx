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

test('vencido do mercadinho só pode ir para o central; vencendo sugere o mercadinho que pede mais', async () => {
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

test('lote vencido do central pode ser transferido para um mercadinho', async () => {
  const lote = { ...ITENS[2], validade: '2026-11-25', situacao_validade: 'vencido', dias_para_vencer: -5,
    sugestao: { mercadinho_id: 'A', mercadinho_nome: 'Lago', pedido: 9 } }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /validade': () => [200, { ...DADOS, itens: [lote] }],
    'POST /validade/transferir': (c) => [201, { quantidade: c.quantidade, produto_nome: 'TESTE Água', origem_nome: 'Estoque central', destino_nome: 'Meridian', pendente: true }],
  })
  renderizar('/validade', { logadoComo: U })
  const item = await screen.findByTestId('item-validade')
  expect(item).toHaveTextContent('Sugestão: Lago')
  await userEvent.click(within(item).getByRole('button', { name: 'Transferir' }))
  expect(item).toHaveTextContent('Atenção: este lote venceu em 25/11/2026.')
  const para = within(item).getByLabelText('Para')
  expect(within(para).getAllByRole('option').map((o) => o.value)).toEqual(['P', 'A'])
  expect(para).toHaveValue('A')
  await userEvent.selectOptions(para, 'P')
  await userEvent.click(within(item).getByRole('button', { name: 'Confirmar transferência' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Na Separação e envio: 20 un de TESTE Água para Meridian. Só conta como transferido quando for enviado.')
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({
    origem: { tipo: 'central', lote_id: 'lote-1' }, destino: { tipo: 'mercadinho', mercadinho_id: 'P' }, quantidade: 20 })
})

test('do central para um mercadinho e histórico de transferências', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /validade': () => [200, DADOS],
    'POST /validade/transferir': () => [201, { quantidade: 5, produto_nome: 'TESTE Água', origem_nome: 'Estoque central', destino_nome: 'Meridian' }],
    'GET /validade/transferencias/pendentes': () => [200, []],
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

test('pausa no central: só para vencendo, destino é o prioritário', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /validade': () => [200, { ...DADOS, prioritario: { id: 'A', nome: 'Lago' } }],
    'POST /validade/pausa': (c) => [201, { quantidade: c.quantidade, produto_nome: 'TESTE Coca', destino_nome: 'Lago' }],
  })
  renderizar('/validade', { logadoComo: U })
  const [vencido, vencendo, central] = await screen.findAllByTestId('item-validade')
  expect(within(vencido).queryByRole('button', { name: /Pausa no central/ })).toBeNull()
  expect(within(central).getByRole('button', { name: 'Pausa no central → Lago' })).toBeInTheDocument()
  await userEvent.click(within(vencendo).getByRole('button', { name: 'Pausa no central → Lago' }))
  expect(vencendo).toHaveTextContent('vai obrigatoriamente para Lago na próxima lista')
  const qtd = within(vencendo).getByLabelText('Quantidade')
  await userEvent.clear(qtd)
  await userEvent.type(qtd, '5')
  await userEvent.click(within(vencendo).getByRole('button', { name: 'Confirmar pausa' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Em pausa no central: 5 un de TESTE Coca, para Lago')
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ origem: { tipo: 'mercadinho', registro_id: 'v1' }, quantidade: 5 })
})

test('aba Em pausa no central mostra a troca e cancela', async () => {
  const PAUSA = { id: 'pz1', produto_nome: 'TESTE Coca', quantidade: 10, origem_nome: 'Meridian', destino_nome: 'Lago', valor: 60,
    motivo: 'Validade próxima', criado_em: '2026-12-08T01:00:00Z', funcionario_nome: 'Admin Teste', validade: '2026-12-15',
    situacao_validade: 'alerta', separacao_situacao: 'reservada', troca: 6 }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /validade': () => [200, DADOS],
    'GET /validade/pausas': () => [200, { pausas: [PAUSA], prioritario: { id: 'A', nome: 'Lago' } }],
    'POST /validade/pausas/pz1/cancelar': () => [200, { ...PAUSA, situacao: 'cancelada' }],
  })
  renderizar('/validade', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Em pausa no central' }))
  const item = await screen.findByTestId('item-pausa')
  expect(item).toHaveTextContent('Meridian → em pausa → Lago')
  expect(item).toHaveTextContent('levar 10 un, trazer 6 un de volta (troca)')
  await userEvent.click(within(item).getByRole('button', { name: /Cancelar pausa/ }))
  expect(await screen.findByRole('status')).toHaveTextContent('Pausa cancelada: 10 un de TESTE Coca')
  expect(chamadas.some((c) => c.metodo === 'POST' && c.caminho === '/validade/pausas/pz1/cancelar')).toBe(true)
})

test('transferência do central fica aguardando envio e pode ser cancelada', async () => {
  const pend = { id: 's9', situacao: 'reservada', origem: 'transferencia', produto_nome: 'TESTE Água', quantidade: 5, mercadinho_nome: 'Lago',
    validade: '2026-12-05', motivo: 'Validade próxima', criado_em: '2026-12-27T20:00:00Z', criado_por_nome: 'Admin Teste' }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /validade': () => [200, { ...DADOS, itens: [{ ...ITENS[2], em_transferencia: 5 }] }],
    'GET /validade/transferencias/pendentes': () => [200, [pend]],
    'GET /validade/transferencias': () => [200, []],
    'POST /separacao/s9/cancelar-transferencia': () => [200, { ...pend, situacao: 'cancelada' }],
  })
  renderizar('/validade', { logadoComo: U })
  const item = await screen.findByTestId('item-validade')
  expect(item).toHaveTextContent('5 un em transferência, aguardando a Separação e envio')
  await userEvent.click(within(item).getByRole('button', { name: 'Transferir' }))
  expect(within(item).getByLabelText('Quantidade')).toHaveValue(15)
  await userEvent.click(screen.getByRole('tab', { name: 'Histórico de transferências' }))
  const p = await screen.findByTestId('transferencia-pendente')
  expect(p).toHaveTextContent('Estoque central → Lago A separar')
  await userEvent.click(within(p).getByRole('button', { name: 'Cancelar transferência' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Transferência cancelada: 5 un de TESTE Água')
  expect(chamadas.some((c) => c.caminho === '/separacao/s9/cancelar-transferencia')).toBe(true)
})
