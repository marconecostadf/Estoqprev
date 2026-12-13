import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach } from 'vitest'
import { ADMIN, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, nome: 'Ana Teste', permissoes: [...ADMIN.permissoes, 'compras'] }
const OPERADOR = { ...U, id: 'o1', perfil_id: 'operador_mercadinho', perfil_nome: 'Operador de mercadinho', permissoes: ['compras'] }
const LISTA = { geracao: null, itens: [] }
const MERCS = [{ id: 'A', nome: 'Mercadinho A' }, { id: 'B', nome: 'Mercadinho B' }]
const PROD = { codigo: '1001', nome: 'TESTE Coca', codigo_barras: '789001' }

class WsFalso { constructor() { setTimeout(() => this.onopen && this.onopen(), 0) } close() {} }
beforeEach(() => { global.WebSocket = WsFalso })
afterEach(() => { delete global.WebSocket })

function rotas(extra = {}) {
  return {
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'GET /compras/mercadinhos': () => [200, MERCS],
    'GET /compras/produtos': () => [200, [PROD]],
    'GET /compras/compras-abertas': () => [200, []],
    ...extra,
  }
}

async function abrirEEscolher() {
  await userEvent.click(await screen.findByRole('button', { name: 'Fora da lista' }))
  await userEvent.type(screen.getByLabelText('Produto'), 'coc')
  const janela = await screen.findByRole('listbox', { name: 'Produtos encontrados' })
  await userEvent.click(within(janela).getByRole('button', { name: /TESTE Coca/ }))
  expect(screen.getByTestId('fora-produto')).toHaveTextContent('TESTE Coca')
}

test('fora da lista: pesquisa dinâmica, um destino recebe tudo', async () => {
  const chamadas = simularApi(rotas({
    'POST /compras/fora-da-lista': (c) => [201, { id: 'n1', situacao: 'comprado', fora_da_lista: true, produto_nome: 'TESTE Coca',
      quantidade: c.quantidade, quantidade_comprada: c.quantidade, custo_real_unitario: c.valor_unitario, comprado_por_nome: 'Ana Teste',
      destinos: [{ mercadinho_id: 'A', mercadinho_nome: 'Mercadinho A', quantidade: 10 }] }],
  }))
  renderizar('/compras', { logadoComo: U })
  await abrirEEscolher()
  expect(chamadas.some((c) => c.caminho.startsWith('/compras/produtos?busca=coc'))).toBe(true)
  await userEvent.type(screen.getByLabelText('Quantidade comprada'), '10')
  await userEvent.type(screen.getByLabelText('Valor de compra por unidade (R$)'), '7,50')
  const registrar = screen.getByRole('button', { name: 'Registrar compra' })
  expect(registrar).toBeDisabled() // falta o destino
  await userEvent.click(screen.getByLabelText('Mercadinho A'))
  expect(screen.getByText('As 10 un vão para Mercadinho A.')).toBeInTheDocument()
  expect(screen.queryByLabelText('Quantidade para Mercadinho A')).not.toBeInTheDocument()
  await userEvent.click(registrar)
  await waitFor(() => expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({
    produto_codigo: '1001', quantidade: 10, valor_unitario: 7.5, destinos: [{ destino: 'A' }] }))
  expect(await screen.findByText(/compradas fora da lista/)).toBeInTheDocument()
  expect(screen.getByTestId('etiqueta-fora-lista')).toBeInTheDocument()
})

test('fora da lista: vários destinos pedem a quantidade e a soma é criticada', async () => {
  const chamadas = simularApi(rotas({
    'POST /compras/fora-da-lista': () => [201, { id: 'n1', situacao: 'comprado', fora_da_lista: true, produto_nome: 'TESTE Coca',
      quantidade: 10, quantidade_comprada: 10, destinos: [] }],
  }))
  renderizar('/compras', { logadoComo: U })
  await abrirEEscolher()
  await userEvent.type(screen.getByLabelText('Quantidade comprada'), '10')
  await userEvent.type(screen.getByLabelText('Valor de compra por unidade (R$)'), '7')
  await userEvent.click(screen.getByLabelText('Mercadinho B'))
  await userEvent.click(screen.getByLabelText('Estoque central'))
  const registrar = screen.getByRole('button', { name: 'Registrar compra' })
  await userEvent.type(screen.getByLabelText('Quantidade para Mercadinho B'), '8')
  await userEvent.type(screen.getByLabelText('Quantidade para Estoque central'), '5')
  expect(screen.getByTestId('fora-critica')).toHaveTextContent('não pode ser maior que a quantidade comprada (10 un)')
  expect(registrar).toBeDisabled()
  await userEvent.clear(screen.getByLabelText('Quantidade para Estoque central'))
  await userEvent.type(screen.getByLabelText('Quantidade para Estoque central'), '1')
  expect(screen.getByTestId('fora-critica')).toHaveTextContent('Faltam 1 un para distribuir.')
  expect(registrar).toBeDisabled()
  await userEvent.clear(screen.getByLabelText('Quantidade para Estoque central'))
  await userEvent.type(screen.getByLabelText('Quantidade para Estoque central'), '2')
  expect(screen.queryByTestId('fora-critica')).not.toBeInTheDocument()
  expect(screen.getByTestId('fora-soma')).toHaveTextContent('Distribuído 10 de 10 un.')
  await userEvent.click(registrar)
  await waitFor(() => expect(chamadas.find((c) => c.metodo === 'POST').corpo.destinos).toEqual([
    { destino: 'B', quantidade: 8 }, { destino: 'central', quantidade: 2 }]))
})

test('administrador finaliza a compra de outro operador com justificativa', async () => {
  let abertas = [{ operador_id: 'x1', operador_nome: 'Bia Teste', comprados: 2, abastecimentos: 0 }]
  const chamadas = simularApi(rotas({
    'GET /compras/compras-abertas': () => [200, abertas],
    'POST /compras/finalizar-outro': () => { abertas = []; return [201, { itens: [{}, {}], operador_nome: 'Bia Teste' }] },
  }))
  renderizar('/compras', { logadoComo: U })
  const cartao = await screen.findByTestId('finalizar-outros')
  expect(cartao).toHaveTextContent('Bia Teste: 2 produtos comprados')
  await userEvent.click(within(cartao).getByRole('button', { name: 'Finalizar compra de Bia Teste' }))
  const confirmar = within(cartao).getByRole('button', { name: 'Finalizar compra de Bia Teste' })
  expect(confirmar).toBeDisabled() // justificativa obrigatória
  await userEvent.type(within(cartao).getByLabelText('Justificativa (obrigatória)'), 'Bia saiu sem finalizar')
  await userEvent.click(confirmar)
  await waitFor(() => expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ operador_id: 'x1', justificativa: 'Bia saiu sem finalizar' }))
  expect(await screen.findByText(/Compra de Bia Teste finalizada/)).toBeInTheDocument()
  await waitFor(() => expect(screen.queryByTestId('finalizar-outros')).not.toBeInTheDocument())
})

test('operador que não é administrador não vê o finalizar de outros', async () => {
  const chamadas = simularApi({ ...rotas(), 'GET /auth/eu': () => [200, OPERADOR] })
  renderizar('/compras', { logadoComo: OPERADOR })
  await screen.findByRole('button', { name: 'Fora da lista' })
  expect(screen.queryByTestId('finalizar-outros')).not.toBeInTheDocument()
  expect(chamadas.some((c) => c.caminho === '/compras/compras-abertas')).toBe(false)
})

test('histórico mostra quem finalizou no lugar e a justificativa', async () => {
  simularApi(rotas({
    'GET /compras/historico': () => [200, [{ id: 'h1', finalizada_em: '2026-12-13T20:00:00Z', operador_nome: 'Bia Teste', total: 10,
      finalizada_por_nome: 'Ana Teste', justificativa: 'Bia saiu sem finalizar',
      itens: [{ item_compra_id: 'n1', produto_nome: 'TESTE Coca', quantidade_comprada: 1, custo_unitario: 10, fora_da_lista: true, entregas: [], estoque_central: 1 }],
      abastecimentos: [] }]],
  }))
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Histórico' }))
  const c = await screen.findByTestId('compra-finalizada')
  expect(c).toHaveTextContent('finalizada por Ana Teste')
  expect(within(c).getByTestId('justificativa')).toHaveTextContent('Justificativa: Bia saiu sem finalizar')
  expect(c).toHaveTextContent('TESTE Coca (fora da lista)')
})
