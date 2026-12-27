import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'lista_compra'] }
const RESULTADO = {
  geracao: { id: 'g1', data: '2026-11-29T23:00:00Z', funcionario_nome: 'Admin Teste',
    resumo: { itens_para_comprar: 1, unidades_para_comprar: 4, unidades_do_central: 10, vencidos_produtos: 0 } },
  itens_compra: [{ id: 'i1', produto_codigo: '1001', produto_nome: 'TESTE Coca', codigo_barras: '789001', preco_compra: 9, preco_venda: 15.99,
    quantidade: 4, destinos: [{ mercadinho_id: 'A', mercadinho_nome: 'Mercadinho A', quantidade: 4 }] }],
  separacoes: [
    { mercadinho_id: 'P', mercadinho_nome: 'Mercadinho P', prioritario: true, itens: [
      { id: 's1', produto_codigo: '1001', produto_nome: 'TESTE Coca', quantidade: 8, validade: '2026-12-04', situacao_validade: 'alerta', dias_para_vencer: 5 }] },
    { mercadinho_id: 'A', mercadinho_nome: 'Mercadinho A', prioritario: false, itens: [
      { id: 's2', produto_codigo: '1001', produto_nome: 'TESTE Coca', quantidade: 2, validade: '2026-12-04', situacao_validade: 'alerta', dias_para_vencer: 5 }] },
  ],
}

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/lista-compra', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('gera a primeira lista e mostra os itens para comprar', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /lista-compra/atual': () => [200, { geracao: null, itens_compra: [], separacoes: [] }],
    'POST /lista-compra/gerar': () => [201, RESULTADO],
  })
  renderizar('/lista-compra', { logadoComo: U })
  expect(await screen.findByText(/Nenhuma lista gerada ainda/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Gerar lista' }))
  expect(await screen.findByRole('status')).toHaveTextContent('1 produto(s) para comprar (4 un) e 10 un separadas')
  const item = screen.getByTestId('item-compra')
  expect(item).toHaveTextContent('TESTE Coca')
  expect(item).toHaveTextContent('4 un')
  expect(item).toHaveTextContent('Barras 789001')
  expect(item).toHaveTextContent('Compra R$ 9,00 · Venda R$ 15,99')
  expect(item).toHaveTextContent('Mercadinho A: 4')
  expect(screen.getByText(/Gerada em .* por Admin Teste/)).toBeInTheDocument()
  expect(chamadas.filter((c) => c.metodo === 'POST')).toHaveLength(1)
})

test('gerar de novo pede confirmação porque substitui a lista atual', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /lista-compra/atual': () => [200, RESULTADO],
    'POST /lista-compra/gerar': () => [201, RESULTADO],
  })
  renderizar('/lista-compra', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Gerar lista' }))
  const dialogo = screen.getByRole('dialog', { name: 'Confirmar geração' })
  expect(dialogo).toHaveTextContent('substitui a atual')
  await userEvent.click(within(dialogo).getByRole('button', { name: 'Cancelar' }))
  expect(chamadas.some((c) => c.metodo === 'POST')).toBe(false)
  await userEvent.click(screen.getByRole('button', { name: 'Gerar lista' }))
  await userEvent.click(screen.getByRole('button', { name: 'Gerar nova lista' }))
  await screen.findByRole('status')
  expect(chamadas.filter((c) => c.metodo === 'POST')).toHaveLength(1)
})

test('separação do central por mercadinho, prioritário primeiro e validade em destaque', async () => {
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /lista-compra/atual': () => [200, RESULTADO] })
  renderizar('/lista-compra', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: /Separar do central/ }))
  const grupos = screen.getAllByTestId('grupo-separacao')
  expect(grupos[0]).toHaveTextContent('Mercadinho P')
  expect(grupos[0]).toHaveTextContent('Prioritário')
  expect(grupos[0]).toHaveTextContent('8 un')
  expect(grupos[0]).toHaveTextContent('Validade: 04/12/2026 (5 dias) Vence em breve')
  expect(grupos[1]).toHaveTextContent('2 un')
})

test('escolhe o que comprar: Produtos do planograma ou Estoque crítico', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /lista-compra/atual': () => [200, { geracao: null, itens_compra: [], separacoes: [] }],
    'POST /lista-compra/gerar': () => [201, { ...RESULTADO, geracao: { ...RESULTADO.geracao, modo: 'critico', modo_nome: 'Estoque crítico' } }],
  })
  renderizar('/lista-compra', { logadoComo: U })
  const grupo = await screen.findByRole('group', { name: 'O que comprar' })
  expect(within(grupo).getByLabelText(/Produtos do planograma/)).toBeChecked()
  await userEvent.click(within(grupo).getByLabelText(/Estoque crítico/))
  await userEvent.click(screen.getByRole('button', { name: 'Gerar lista' }))
  expect(await screen.findByText(/· Estoque crítico\./)).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ modo: 'critico' })
})

test('mostra no fim o resumo da geração', async () => {
  const g = { ...RESULTADO.geracao,
    resumo: { ...RESULTADO.geracao.resumo, produtos_incluidos: 1, produtos_alterados: 1, produtos_sairam: 0,
      produtos_do_central: 2, transferir_validade_produtos: 3, transferir_validade_unidades: 14 },
    mudancas: { tinha_lista_anterior: true, incluidos: [{ codigo: '1', nome: 'TESTE Pipoca', quantidade: 5 }],
      alterados: [{ codigo: '2', nome: 'TESTE Coca', antes: 8, depois: 5 }], sairam: [] } }
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /lista-compra/atual': () => [200, { ...RESULTADO, geracao: g }],
  })
  renderizar('/lista-compra', { logadoComo: U })
  const resumo = await screen.findByRole('region', { name: 'Resumo da geração' })
  expect(within(resumo).getByTestId('resumo-incluidos')).toHaveTextContent('Produtos incluídos1')
  expect(within(resumo).getByTestId('resumo-incluidos')).toHaveTextContent('TESTE Pipoca: 5 un')
  expect(within(resumo).getByTestId('resumo-alterados')).toHaveTextContent('TESTE Coca: 8 → 5 un')
  expect(within(resumo).getByTestId('resumo-sairam')).toHaveTextContent('Nenhum.')
  expect(within(resumo).getByTestId('resumo-transferir')).toHaveTextContent('3 produto(s) · 14 un')
  expect(within(resumo).getByRole('link', { name: 'Validade e transferências' })).toHaveAttribute('href', '/validade')
})

test('Excluir lista: só aparece com lista gerada, pede confirmação e apaga compra e separação', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /lista-compra/atual': () => [200, RESULTADO],
    'DELETE /lista-compra/atual': () => [200, { itens_compra_excluidos: 1, separacoes_canceladas: 2 }],
  })
  renderizar('/lista-compra', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Excluir lista' }))
  const dialogo = screen.getByRole('dialog', { name: 'Confirmar exclusão' })
  expect(dialogo).toHaveTextContent('apaga a lista de compras e os produtos a serem separados')
  await userEvent.click(within(dialogo).getByRole('button', { name: 'Cancelar' }))
  expect(chamadas.some((c) => c.metodo === 'DELETE')).toBe(false)
  expect(screen.getByTestId('item-compra')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Excluir lista' }))
  await userEvent.click(within(screen.getByRole('dialog', { name: 'Confirmar exclusão' })).getByRole('button', { name: 'Excluir lista' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Lista excluída: 1 produto(s) da compra e 2 separação(ões)')
  expect(screen.queryByTestId('item-compra')).not.toBeInTheDocument()
  expect(screen.getByText(/Nenhuma lista gerada ainda/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Excluir lista' })).not.toBeInTheDocument()
  expect(chamadas.filter((c) => c.metodo === 'DELETE')).toHaveLength(1)
})

test('sem lista gerada não mostra o Excluir lista', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /lista-compra/atual': () => [200, { geracao: null, itens_compra: [], separacoes: [] }],
  })
  renderizar('/lista-compra', { logadoComo: U })
  expect(await screen.findByText(/Nenhuma lista gerada ainda/)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Excluir lista' })).not.toBeInTheDocument()
})

test('Excluir lista fica bloqueado quando a compra ou a separação já andou', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /lista-compra/atual': () => [200, { ...RESULTADO, evolucao: { compra: 1, separacao: 2 } }],
  })
  renderizar('/lista-compra', { logadoComo: U })
  expect(await screen.findByRole('button', { name: 'Excluir lista' })).toBeDisabled()
  expect(screen.getByTestId('excluir-bloqueado')).toHaveTextContent('1 item(ns) já andaram no Comprar no mercado e 2 produto(s) já foram separados')
})

test('vencido do central entra na lista com aviso de VENCIDO', async () => {
  const r = { ...RESULTADO,
    geracao: { ...RESULTADO.geracao, resumo: { ...RESULTADO.geracao.resumo, vencidos_produtos: 1, vencidos_unidades: 2 } },
    separacoes: [RESULTADO.separacoes[0], { ...RESULTADO.separacoes[1], itens: [{ ...RESULTADO.separacoes[1].itens[0],
      validade: '2026-11-27', situacao_validade: 'vencido', dias_para_vencer: -2 }] }] }
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /lista-compra/atual': () => [200, r] })
  renderizar('/lista-compra', { logadoComo: U })
  expect(await screen.findByTestId('vencidos-lista')).toHaveTextContent('1 produto(s) vencido(s) do central entraram na lista (2 un)')
  await userEvent.click(screen.getByRole('tab', { name: /Separa/ }))
  expect(await screen.findByTestId('vencido-sep')).toHaveTextContent('PRODUTO VENCIDO')
})

test('mostra as ocorrências que ficaram fora da lista, com o motivo', async () => {
  const fora = [
    { mercadinho_id: 'P', mercadinho_nome: 'Mercadinho P', produto_codigo: '9', produto_nome: 'TESTE Bala', quantidade: 4, motivo: 'fora_planograma' },
    { mercadinho_id: 'A', mercadinho_nome: 'Mercadinho A', produto_codigo: '1001', produto_nome: 'TESTE Coca', quantidade: 2, motivo: 'sem_levantamento' },
  ]
  simularApi({ 'GET /auth/eu': () => [200, U],
    'GET /lista-compra/atual': () => [200, { ...RESULTADO, geracao: { ...RESULTADO.geracao, ocorrencias_fora: fora } }] })
  renderizar('/lista-compra', { logadoComo: U })
  const quadro = await screen.findByTestId('ocorrencias-fora')
  expect(quadro).toHaveTextContent('6 un de ocorrências ficaram fora desta lista')
  expect(quadro).toHaveTextContent('Produto fora do planograma do mercadinhoMercadinho P: TESTE Bala, 4 un')
  expect(quadro).toHaveTextContent('sem nenhum levantamento de quebras concluídoMercadinho A: TESTE Coca, 2 un')
})

test('sem ocorrência de fora, o quadro não aparece', async () => {
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /lista-compra/atual': () => [200, RESULTADO] })
  renderizar('/lista-compra', { logadoComo: U })
  await screen.findByTestId('item-compra')
  expect(screen.queryByTestId('ocorrencias-fora')).not.toBeInTheDocument()
})

test('inclui na lista um produto que ficou fora', async () => {
  const item = { mercadinho_id: 'A', mercadinho_nome: 'Mercadinho A', produto_codigo: '1001', produto_nome: 'TESTE Coca', quantidade: 3, motivo: 'sem_levantamento' }
  const com = (i) => ({ ...RESULTADO, geracao: { ...RESULTADO.geracao, ocorrencias_fora: [i] } })
  const chamadas = simularApi({ 'GET /auth/eu': () => [200, U], 'GET /lista-compra/atual': () => [200, com(item)],
    'POST /lista-compra/ocorrencias-fora/incluir': () => [200, com({ ...item, incluida_em: '2026-12-27T17:00:00Z', do_central: 1, para_comprar: 2 })] })
  renderizar('/lista-compra', { logadoComo: U })
  await userEvent.click(await screen.findByText(/ficaram fora desta lista/))
  await userEvent.click(screen.getByRole('button', { name: /Incluir na lista: TESTE Coca/ }))
  expect(await screen.findByText('Incluído: 1 do central e 2 para comprar')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Incluir na lista/ })).not.toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ geracao_id: 'g1', mercadinho_id: 'A', produto_codigo: '1001', motivo: 'sem_levantamento' })
})
