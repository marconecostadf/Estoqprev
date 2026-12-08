import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, vi } from 'vitest'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, nome: 'Ana Teste', permissoes: [...ADMIN.permissoes, 'compras'] }
const ITEM = { id: 'i1', situacao: 'a_comprar', produto_codigo: '1001', produto_nome: 'TESTE Coca', codigo_barras: '789001',
  preco_compra: 9, preco_venda: 15.99, quantidade: 14,
  destinos: [{ mercadinho_id: 'P', mercadinho_nome: 'Mercadinho P', prioritario: true, quantidade: 8 },
    { mercadinho_id: 'A', mercadinho_nome: 'Mercadinho A', quantidade: 6 }] }
const LISTA = { geracao: { id: 'g1', data: '2026-11-29T12:00:00Z', funcionario_nome: 'Admin Teste' }, itens: [ITEM] }

class WsFalso {
  static ultimo = null
  constructor(url) { this.url = url; WsFalso.ultimo = this; setTimeout(() => this.onopen && this.onopen(), 0) }
  close() {}
  receber(msg) { this.onmessage({ data: JSON.stringify(msg) }) }
}

beforeEach(() => { global.WebSocket = WsFalso })
afterEach(() => { delete global.WebSocket })

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/compras', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('mostra a lista, conecta ao vivo e marca "Vou buscar" enviando o estado visto', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'POST /compras/itens/i1/avancar': () => [200, { ...ITEM, situacao: 'indo_buscar', indo_buscar_por_nome: 'Ana Teste' }],
  })
  renderizar('/compras', { logadoComo: U })
  const item = await screen.findByTestId('item-compra')
  expect(item).toHaveTextContent('TESTE Coca')
  expect(item).toHaveTextContent('14 un')
  expect(item).toHaveTextContent('Mercadinho P ★: 8')
  expect(item).toHaveTextContent('A comprar')
  expect(await screen.findByTestId('ao-vivo')).toHaveTextContent('Ao vivo')
  expect(WsFalso.ultimo.url).toContain('/api/ws/compras?token=tok')
  await userEvent.click(within(item).getByRole('button', { name: 'Vou buscar' }))
  expect(await screen.findByText('Indo buscar')).toBeInTheDocument()
  expect(screen.getByTestId('item-compra')).toHaveTextContent('Indo buscar por Ana Teste')
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ de: 'a_comprar' })
})

test('atualiza na hora quando outra pessoa marca um item', async () => {
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /compras/lista': () => [200, LISTA] })
  renderizar('/compras', { logadoComo: U })
  await screen.findByTestId('item-compra')
  await act(async () => WsFalso.ultimo.receber({ tipo: 'item', item: { ...ITEM, situacao: 'indo_buscar', indo_buscar_por_nome: 'Bia Teste' } }))
  const item = screen.getByTestId('item-compra')
  expect(item).toHaveTextContent('Indo buscar por Bia Teste')
  expect(within(item).getByRole('button', { name: 'Peguei' })).toBeInTheDocument()
})

test('comprado com quantidade a mais pede o destino (mercadinho ou estoque central) e envia valor real', async () => {
  const indo = { ...ITEM, situacao: 'indo_buscar', indo_buscar_por_id: 'a1', indo_buscar_por_nome: 'Ana Teste' }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, { ...LISTA, itens: [indo] }],
    'GET /compras/mercadinhos': () => [200, [{ id: 'A', nome: 'Mercadinho A' }, { id: 'Z', nome: 'Mercadinho Z' }]],
    'POST /compras/itens/i1/comprado': () => [200, { ...indo, situacao: 'comprado', comprado_por_nome: 'Ana Teste',
      quantidade_comprada: 20, custo_real_unitario: 8.5, excedente_mercadinho: 6, excedente_mercadinho_nome: 'Mercadinho Z' }],
  })
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Peguei' }))
  expect(screen.queryByTestId('excedente')).not.toBeInTheDocument()
  expect(screen.queryByLabelText('Validade')).not.toBeInTheDocument()
  const qtd = screen.getByLabelText('Quantidade comprada')
  expect(qtd).toHaveAttribute('inputmode', 'numeric')
  await userEvent.clear(qtd)
  await userEvent.type(qtd, '20')
  expect(screen.getByTestId('excedente')).toHaveTextContent('Você comprou 6 un a mais que o pedido')
  const destino = screen.getByLabelText('Destino da quantidade a mais')
  expect(within(destino).getAllByRole('option').map((o) => o.textContent)).toEqual(
    ['Escolha…', 'Estoque central (vai para o Recebimento estoque central)', 'Mercadinho A', 'Mercadinho Z'])
  await userEvent.selectOptions(destino, 'Z')
  await userEvent.type(screen.getByLabelText('Valor pago por unidade (R$)'), '8,50')
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar comprado' }))
  expect(await screen.findByText(/20 un a R\$ 8,50 · 6 un a mais para Mercadinho Z/)).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({
    quantidade_comprada: 20, valor_real_unitario: 8.5, destino_excedente: 'Z', de: 'indo_buscar' })
})

test('outro operador indo buscar: o Peguei avisa e não abre', async () => {
  const indo = { ...ITEM, situacao: 'indo_buscar', indo_buscar_por_id: 'b2', indo_buscar_por_nome: 'Bia Teste' }
  const chamadas = simularApi({ 'GET /auth/eu': () => [200, U], 'GET /compras/lista': () => [200, { ...LISTA, itens: [indo] }] })
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Peguei' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Outro operador (Bia Teste) está indo buscar este produto.')
  expect(screen.queryByLabelText('Quantidade comprada')).not.toBeInTheDocument()
  expect(chamadas.some((c) => c.metodo === 'POST')).toBe(false)
})

test('"Não comprar" leva o item para a aba própria', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'POST /compras/itens/i1/nao-comprar': () => [200, { ...ITEM, situacao: 'nao_comprar', nao_comprar_por_nome: 'Ana Teste' }],
  })
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Não comprar' }))
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ de: 'a_comprar' })
  expect(await screen.findByRole('tab', { name: 'Não comprar (1)' })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Todos (0)' })).toBeInTheDocument()
  expect(screen.queryByTestId('item-compra')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('tab', { name: 'Não comprar (1)' }))
  const item = screen.getByTestId('item-compra')
  expect(item).toHaveTextContent('Não comprar por Ana Teste')
  expect(within(item).queryByRole('button', { name: 'Peguei' })).not.toBeInTheDocument()
  expect(within(item).getByRole('button', { name: 'Voltar' })).toBeInTheDocument()
})

test('Acertar preço lista o que foi comprado acima do previsto', async () => {
  let lista = [{ id: 'ap1', produto_nome: 'TESTE Coca', codigo_barras: '789001', categoria: 'Bebidas', preco_previsto: 9,
    valor_pago: 11, quantidade: 14, comprado_por_nome: 'Ana Teste', criado_em: '2026-12-06T12:00:00Z', percentual_custo: 60 }]
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'GET /compras/acertar-preco': () => [200, lista],
    'POST /compras/acertar-preco/ap1': () => { lista = []; return [200, { preco_compra_acertado: 9.59, preco_venda_acertado: 15.98 }] },
  })
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Acertar preço (1)' }))
  const item = screen.getByTestId('item-acertar-preco')
  expect(item).toHaveTextContent('TESTE Coca')
  expect(item).toHaveTextContent('Cód. barras 789001')
  expect(item).toHaveTextContent('Previsto R$ 9,00')
  expect(item).toHaveTextContent('Pago R$ 11,00')
  // o preço de compra vem do valor pago e a venda já aparece calculada (11,00 / 60% = 18,33)
  const compra = within(item).getByLabelText('Preço de compra (R$)')
  expect(compra).toHaveValue('11')
  expect(within(item).getByTestId('venda-calculada')).toHaveTextContent('R$ 18,33')
  // editar a compra recalcula a venda
  await userEvent.clear(compra)
  await userEvent.type(compra, '9,59')
  expect(within(item).getByTestId('venda-calculada')).toHaveTextContent('R$ 15,98')
  await userEvent.clear(compra)
  expect(within(item).getByTestId('venda-calculada')).toHaveTextContent('—')
  expect(within(item).getByRole('button', { name: 'Acertar preço' })).toBeDisabled()
  await userEvent.type(compra, '9,59')
  await userEvent.click(within(item).getByRole('button', { name: 'Acertar preço' }))
  expect(await screen.findByRole('status')).toHaveTextContent('TESTE Coca: preço acertado. Compra R$ 9,59 · venda R$ 15,98.')
  expect(chamadas.find((c) => c.metodo === 'POST' && c.caminho === '/compras/acertar-preco/ap1').corpo).toEqual({ preco_compra: 9.59 })
  expect(await screen.findByText('Nenhum produto comprado acima do preço previsto.')).toBeInTheDocument()
})

test('conflito (duas pessoas ao mesmo tempo) mostra o aviso e recarrega a lista', async () => {
  let leituras = 0
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => { leituras += 1; return [200, LISTA] },
    'POST /compras/itens/i1/avancar': () => [409, { detail: 'Este item acabou de ser atualizado por Bia Teste. A lista foi atualizada.' }],
  })
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Vou buscar' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('atualizado por Bia Teste')
  expect(leituras).toBe(2)
})

test('voltar, ajustar quantidade, abastecimento do central e imprimir', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'PUT /compras/itens/i1/quantidade': (c) => [200, { ...ITEM, quantidade: c.quantidade }],
    'GET /compras/produtos': () => [200, [{ codigo: '2002', nome: 'TESTE Água' }]],
    'POST /compras/abastecimento': () => [201, { id: 'r2', produto_codigo: '2002', produto_nome: 'TESTE Água', quantidade: 12, custo_unitario: 3.5 }],
  })
  window.print = vi.fn()
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Ajustar quantidade' }))
  const campo = screen.getByLabelText('Nova quantidade')
  await userEvent.clear(campo)
  await userEvent.type(campo, '20')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar' }))
  expect(await screen.findByText('20 un')).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ quantidade: 20 })

  await userEvent.click(screen.getByRole('tab', { name: 'Abastecimento do central' }))
  const form = screen.getByRole('region', { name: 'Abastecimento do estoque central' })
  await userEvent.type(within(form).getByLabelText('Produto'), 'água')
  await userEvent.click(within(form).getByRole('button', { name: 'Pesquisar' }))
  await userEvent.click(await within(form).findByRole('button', { name: 'Escolher' }))
  await userEvent.type(within(form).getByLabelText('Quantidade comprada'), '12')
  await userEvent.type(within(form).getByLabelText('Valor pago por unidade (R$)'), '3,50')
  await userEvent.click(within(form).getByRole('button', { name: 'Registrar compra' }))
  expect(await screen.findByRole('status')).toHaveTextContent('TESTE Água: 12 un enviadas para o Recebimento estoque central.')
  expect(chamadas.find((c) => c.caminho.startsWith('/compras/produtos')).caminho).toContain('busca=%C3%A1gua')
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ produto_codigo: '2002', quantidade: 12, valor_unitario: 3.5 })
  expect(within(form).getByTestId('abastecidos')).toHaveTextContent('TESTE Água: 12 un a R$ 3,50')
  expect(within(form).getByLabelText('Produto')).toHaveValue('')

  await userEvent.click(screen.getByRole('button', { name: 'Imprimir' }))
  expect(window.print).toHaveBeenCalled()
})

test('"Peguei" direto de "A comprar" pula o "Indo buscar"', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'POST /compras/itens/i1/comprado': () => [200, { ...ITEM, situacao: 'comprado', comprado_por_nome: 'Ana Teste',
      quantidade_comprada: 14, custo_real_unitario: 9, excedente_central: 0 }],
  })
  renderizar('/compras', { logadoComo: U })
  const item = await screen.findByTestId('item-compra')
  expect(within(item).getByRole('button', { name: 'Vou buscar' })).toBeInTheDocument()
  expect(within(item).getByRole('button', { name: 'Não encontrado' })).toBeInTheDocument()
  await userEvent.click(within(item).getByRole('button', { name: 'Peguei' }))
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar comprado' }))
  expect(await screen.findByText(/Comprado/, { selector: '.etiqueta' })).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({
    quantidade_comprada: 14, valor_real_unitario: undefined, destino_excedente: undefined, de: 'a_comprar' })
})

test('"Não encontrado" vai para a aba própria e continua com "Vou buscar" e "Peguei"', async () => {
  const nao = { ...ITEM, situacao: 'nao_encontrado', nao_encontrado_por_nome: 'Ana Teste' }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'POST /compras/itens/i1/nao-encontrado': () => [200, nao],
    'POST /compras/itens/i1/avancar': () => [200, { ...ITEM, situacao: 'indo_buscar', indo_buscar_por_nome: 'Ana Teste' }],
  })
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Não encontrado' }))
  expect(await screen.findByText(/tente em outro mercado/)).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ de: 'a_comprar' })
  await userEvent.click(screen.getByRole('tab', { name: 'Não encontrados (1)' }))
  const item = screen.getByTestId('item-compra')
  expect(item).toHaveTextContent('Não encontrado por Ana Teste')
  expect(within(item).queryByRole('button', { name: 'Não encontrado' })).not.toBeInTheDocument()
  expect(within(item).getByRole('button', { name: 'Peguei' })).toBeInTheDocument()
  await userEvent.click(within(item).getByRole('button', { name: 'Vou buscar' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Todos (1)' }))
  expect(await screen.findByText('Indo buscar', { selector: '.etiqueta' })).toBeInTheDocument()
  expect(screen.getByTestId('item-compra')).toHaveTextContent('Indo buscar por Ana Teste')
  expect(chamadas.filter((c) => c.metodo === 'POST').at(-1).corpo).toEqual({ de: 'nao_encontrado' })
})

test('filtra a lista pelo mercadinho escolhido', async () => {
  const ITEM_B = { ...ITEM, id: 'i2', produto_codigo: '1002', produto_nome: 'TESTE Água',
    destinos: [{ mercadinho_id: 'B', mercadinho_nome: 'Mercadinho B', quantidade: 5 }], quantidade: 5 }
  const ITEM_C = { ...ITEM, id: 'i3', produto_codigo: '1003', produto_nome: 'TESTE Pipoca', destino: 'central', destinos: [], quantidade: 3 }
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /compras/lista': () => [200, { ...LISTA, itens: [ITEM, ITEM_B, ITEM_C] }] })
  renderizar('/compras', { logadoComo: U })
  expect(await screen.findAllByTestId('item-compra')).toHaveLength(3)
  const filtro = screen.getByLabelText('Mercadinho')
  expect(within(filtro).getAllByRole('option').map((o) => o.textContent)).toEqual(
    ['Todos os mercadinhos', 'Mercadinho A', 'Mercadinho B', 'Mercadinho P', 'Estoque central'])
  await userEvent.selectOptions(filtro, 'B')
  expect(screen.getAllByTestId('item-compra')).toHaveLength(1)
  expect(screen.getByTestId('item-compra')).toHaveTextContent('TESTE Água')
  expect(screen.getByRole('tab', { name: 'Todos (1)' })).toBeInTheDocument()
  await userEvent.selectOptions(filtro, 'A')
  expect(screen.getByTestId('item-compra')).toHaveTextContent('TESTE Coca')
  await userEvent.selectOptions(filtro, 'central')
  expect(screen.getByTestId('item-compra')).toHaveTextContent('TESTE Pipoca')
  await userEvent.click(screen.getByRole('tab', { name: 'Comprados (0)' }))
  expect(screen.getByText('Nenhum item nesta aba para os filtros escolhidos.')).toBeInTheDocument()
  await userEvent.selectOptions(filtro, '')
  expect(screen.getByRole('tab', { name: 'Todos (3)' })).toBeInTheDocument()
})

test('com mercadinho no filtro mostra só a quantidade dele e o Peguei compra só para ele', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'POST /compras/itens/i1/comprado': () => [200, { ...ITEM, id: 'i9', situacao: 'comprado', comprado_por_nome: 'Ana Teste',
      destinos: [ITEM.destinos[1]], quantidade: 6, quantidade_comprada: 6, custo_real_unitario: 9, excedente_central: 0 }],
  })
  renderizar('/compras', { logadoComo: U })
  expect(await screen.findByTestId('qtd-item')).toHaveTextContent('14 un')
  await userEvent.selectOptions(screen.getByLabelText('Mercadinho'), 'A')
  const item = screen.getByTestId('item-compra')
  expect(within(item).getByTestId('qtd-item')).toHaveTextContent('6 un')
  expect(item).toHaveTextContent('Mercadinho A: 6')
  expect(item).not.toHaveTextContent('Mercadinho P')
  await userEvent.click(within(item).getByRole('button', { name: 'Peguei' }))
  expect(screen.getByLabelText('Quantidade comprada')).toHaveValue('6')
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar comprado' }))
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toMatchObject({ quantidade_comprada: 6, de: 'a_comprar', mercadinho_id: 'A' })
  await userEvent.selectOptions(screen.getByLabelText('Mercadinho'), '')
  expect(screen.getAllByTestId('qtd-item').map((q) => q.textContent)).toContain('6 un')
})

test('filtra por categoria e mostra os produtos dela em ordem alfabética', async () => {
  const mk = (id, nome, categoria, situacao = 'a_comprar') => ({ ...ITEM, id, produto_codigo: id, produto_nome: nome, categoria, situacao })
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /compras/lista': () => [200, { ...LISTA, itens: [
    mk('1', 'TESTE Veja', 'Limpeza', 'indo_buscar'), mk('2', 'TESTE Coca', 'Bebidas'), mk('3', 'TESTE Água sanitária', 'Limpeza'),
    mk('4', 'TESTE Detergente', 'Limpeza'), mk('5', 'TESTE Pipoca', null)] }] })
  renderizar('/compras', { logadoComo: U })
  expect(await screen.findAllByTestId('item-compra')).toHaveLength(5)
  const filtro = screen.getByLabelText('Categoria')
  expect(within(filtro).getAllByRole('option').map((o) => o.textContent)).toEqual(
    ['Todas as categorias', 'Bebidas (1)', 'Limpeza (3)', 'Sem categoria (1)'])
  await userEvent.selectOptions(filtro, 'Limpeza')
  expect(screen.getAllByTestId('item-compra').map((i) => within(i).getByText(/TESTE/).textContent))
    .toEqual(['TESTE Água sanitária', 'TESTE Detergente', 'TESTE Veja'])
  expect(screen.getByRole('tab', { name: 'Todos (3)' })).toBeInTheDocument()
  await userEvent.selectOptions(filtro, 'Sem categoria')
  expect(screen.getByTestId('item-compra')).toHaveTextContent('TESTE Pipoca')
})

test('card só com o código de barras (sem o código do produto), com a categoria da base e o preço de compra em destaque; filtro usa a base de categorias', async () => {
  const mk = (id, nome, categoria) => ({ ...ITEM, id, produto_codigo: `cod${id}`, codigo_barras: `barras${id}`, produto_nome: nome, categoria })
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /compras/lista': () => [200, { ...LISTA,
    itens: [mk('1', 'TESTE Pizza', 'congelados'), mk('2', 'TESTE Água', 'Bebidas')],
    categorias: [{ nome: 'Bebidas', produtos: 4 }, { nome: 'Congelados', produtos: 2 }, { nome: 'Mercearia', produtos: 7 }] }] })
  renderizar('/compras', { logadoComo: U })
  const itens = await screen.findAllByTestId('item-compra')
  for (const it of itens) expect(it.textContent).not.toMatch(/cod\d/)
  expect(itens.map((i) => within(i).getByTestId('cod-barras').textContent)).toEqual(['Cód. barras barras2', 'Cód. barras barras1'])
  expect(itens.map((i) => within(i).getByTestId('categoria-item').textContent)).toEqual(['Bebidas', 'Congelados'])
  expect(within(itens[0]).getByTestId('preco-compra')).toHaveClass('preco-compra')
  expect(within(itens[0]).getByTestId('preco-compra')).toHaveTextContent('Compra prevista R$')
  const filtro = screen.getByLabelText('Categoria')
  expect(within(filtro).getAllByRole('option').map((o) => o.textContent)).toEqual(
    ['Todas as categorias', 'Bebidas (1)', 'Congelados (1)', 'Mercearia (0)'])
  await userEvent.selectOptions(filtro, 'Congelados')
  expect(screen.getByTestId('item-compra')).toHaveTextContent('TESTE Pizza')
  await userEvent.selectOptions(filtro, 'Mercearia')
  expect(screen.getByText('Nenhum item nesta aba para os filtros escolhidos.')).toBeInTheDocument()
})

test('mostra a quebra no destino do item', async () => {
  const item = { ...ITEM, destinos: [{ ...ITEM.destinos[0], quebra: 3 }, { ...ITEM.destinos[1], quebra: 2, quebra_ocorrencia: 2 }] }
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, { ...LISTA, itens: [item] }],
  })
  renderizar('/compras', { logadoComo: U })
  expect(await screen.findByText('Mercadinho P ★: 8 (3 de quebra)')).toBeInTheDocument()
  expect(screen.getByText(/2 de quebra, 2 das ocorrências/)).toBeInTheDocument()
})

test('finalizar minha compra: comprados vão para o histórico e a lista é recarregada', async () => {
  let minha = { comprados: 2, indo_buscar: 1, abastecimentos: 1, outros_operadores: [] }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'GET /compras/minha-compra': () => [200, minha],
    'POST /compras/finalizar': () => {
      minha = { comprados: 0, indo_buscar: 0, abastecimentos: 0, outros_operadores: [] }
      return [201, { finalizada_em: '2026-12-08T21:10:00Z', itens: [{}, {}], abastecimentos: [{}] }]
    },
  })
  renderizar('/compras', { logadoComo: U })
  const caixa = await screen.findByTestId('finalizar-compra')
  expect(caixa).toHaveTextContent('Sua compra: 2 produtos comprados e 1 abastecimento do central.')
  await userEvent.click(within(caixa).getByRole('button', { name: 'Finalizar minha compra' }))
  const dialogo = await screen.findByRole('dialog', { name: 'Confirmar fim da compra' })
  expect(dialogo).toHaveTextContent('Finalizar sua compra agora?')
  expect(dialogo).toHaveTextContent('1 item que você estava indo buscar volta para A comprar.')
  await userEvent.click(within(dialogo).getByRole('button', { name: 'Sim, finalizar' }))
  expect(await screen.findByText(/2 produtos comprados foram para o Histórico/)).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ outros_cientes: false })
  expect(chamadas.filter((c) => c.caminho === '/compras/lista').length).toBeGreaterThan(1)
  await waitFor(() => expect(screen.queryByTestId('finalizar-compra')).not.toBeInTheDocument())
})

test('finalizar com outro operador comprando pergunta se ele está ciente', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'GET /compras/minha-compra': () => [200, { comprados: 1, indo_buscar: 0, abastecimentos: 0, outros_operadores: ['Bia Teste'] }],
    'POST /compras/finalizar': () => [201, { finalizada_em: '2026-12-08T21:10:00Z', itens: [{}], abastecimentos: [] }],
  })
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Finalizar minha compra' }))
  const caixa = await screen.findByRole('dialog', { name: 'Confirmar fim da compra' })
  expect(caixa).toHaveTextContent('Outro operador também está comprando: Bia Teste.')
  expect(caixa).toHaveTextContent('Deseja encerrar? O outro operador está ciente?')
  await userEvent.click(within(caixa).getByRole('button', { name: 'Sim, encerrar' }))
  expect(await screen.findByText(/1 produto comprado foi para o Histórico/)).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ outros_cientes: true })
})

test('aba Histórico mostra as compras finalizadas com as transferências', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, LISTA],
    'GET /compras/historico': () => [200, [{ id: 'c1', finalizada_em: '2026-12-08T21:10:00Z', operador_nome: 'Ana Teste', total: 184,
      itens: [{ item_compra_id: 'i1', produto_nome: 'TESTE Coca', quantidade_comprada: 16, custo_unitario: 9,
        entregas: [{ mercadinho_nome: 'Mercadinho P', quantidade: 8 }, { mercadinho_nome: 'Mercadinho A', quantidade: 6 }], estoque_central: 2 }],
      abastecimentos: [{ recebimento_id: 'r1', produto_nome: 'TESTE Água', quantidade: 5, custo_unitario: 8 }] }]],
  })
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Histórico' }))
  const c = await screen.findByTestId('compra-finalizada')
  expect(screen.getByText(/guarda as compras dos últimos 90 dias/)).toBeInTheDocument()
  expect(c).toHaveTextContent('Ana Teste · 1 produto · 1 abastecimento · R$ 184,00')
  expect(c).toHaveTextContent('TESTE Coca: 16 un a R$ 9,00')
  expect(c).toHaveTextContent('Mercadinho P: 8 · Mercadinho A: 6 · Estoque central: 2')
  expect(c).toHaveTextContent('TESTE Água: 5 un a R$ 8,00')
})

test('Não encontrados: transferir todos para "A comprar" bloqueia com itens em "A comprar" e explica como resolver', async () => {
  const nao = { ...ITEM, id: 'i2', produto_nome: 'TESTE Pipoca', situacao: 'nao_encontrado', nao_encontrado_por_nome: 'Ana Teste' }
  const msg = 'A aba "A comprar" ainda tem 1 item. Para transferir os não encontrados, ela precisa estar vazia. Como resolver: abra a aba "A comprar"'
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, { ...LISTA, itens: [ITEM, nao] }],
    'POST /compras/nao-encontrados/transferir': () => [422, { detail: msg }],
  })
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Não encontrados (1)' }))
  expect(screen.getByTestId('item-compra')).toHaveTextContent('TESTE Pipoca')
  await userEvent.click(screen.getByRole('button', { name: 'Transferir todos os itens para "A comprar"' }))
  await userEvent.click(screen.getByRole('button', { name: 'Sim, transferir' }))
  expect(await screen.findByTestId('bloqueio-transferir')).toHaveTextContent('Como resolver')
  expect(chamadas.some((c) => c.caminho === '/compras/nao-encontrados/transferir')).toBe(true)
  await userEvent.click(screen.getByRole('button', { name: 'Ir para "A comprar" (1)' }))
  expect(screen.getByRole('tab', { name: 'A comprar (1)' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByTestId('item-compra')).toHaveTextContent('TESTE Coca')
})

test('Não encontrados: transferir todos com "A comprar" vazio leva os itens para "A comprar"', async () => {
  const nao = { ...ITEM, situacao: 'nao_encontrado', nao_encontrado_por_nome: 'Ana Teste' }
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /compras/lista': () => [200, { ...LISTA, itens: [nao] }],
    'POST /compras/nao-encontrados/transferir': () => [200, { transferidos: 1, itens: [ITEM] }],
  })
  renderizar('/compras', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Não encontrados (1)' }))
  await userEvent.click(screen.getByRole('button', { name: 'Transferir todos os itens para "A comprar"' }))
  expect(screen.getByRole('dialog', { name: 'Confirmar transferência' })).toHaveTextContent('Transferir os 1 item não encontrado')
  await userEvent.click(screen.getByRole('button', { name: 'Sim, transferir' }))
  expect(await screen.findByText('1 item transferido para "A comprar".')).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'A comprar (1)' })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Não encontrados (0)' })).toBeInTheDocument()
})
