import { fireEvent, screen } from '@testing-library/react'
import { vi } from 'vitest'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const D = {
  validade: { prazo_alerta_dias: 30, vencidos: [{}], vencendo: [{}, {}] },
  central: { produtos: 3, unidades: 40, valor_total: 120.5 },
  movimentacoes: [{ id: 'm1', tipo: 'entrada_manual', produto_nome: 'TESTE Coca', quantidade: 10, data: '2026-11-29T20:00:00Z', funcionario_nome: 'Ana' }],
  lista_compra: { data: '2026-11-29T22:00:00Z', funcionario_nome: 'Bia', itens: 5, a_comprar: 3, unidades: 30, valor_estimado: 99.9 },
  separacao: [{ mercadinho_nome: 'Mercadinho P', prioritario: true, unidades: 8, itens: 2 }],
  importacoes: { dias_alerta: 2, mercadinhos: [
    { mercadinho_id: 'P', mercadinho_nome: 'Mercadinho P', ultima_importacao_em: '2026-11-29T10:00:00Z', alerta: false, abaixo_do_minimo: 4 },
    { mercadinho_id: 'A', mercadinho_nome: 'Mercadinho A', ultima_importacao_em: null, alerta: true, abaixo_do_minimo: 0 }] },
}

test('dashboard mostra os 7 cartões com os números', async () => {
  simularApi({ 'GET /auth/eu': () => [200, ADMIN], 'GET /dashboard': () => [200, D] })
  renderizar('/', { logadoComo: ADMIN })
  expect(await screen.findByTestId('card-validade')).toHaveTextContent('1vencidos2vencendo em até 30 dias')
  expect(screen.getByTestId('card-validade')).toHaveClass('alerta-grave')
  expect(screen.getByTestId('card-central')).toHaveTextContent('R$ 120,50')
  expect(screen.getByTestId('card-lista')).toHaveTextContent('3de 5 itens a comprar')
  expect(screen.getByTestId('card-lista')).toHaveTextContent('por Bia')
  expect(screen.getByTestId('card-separacao')).toHaveTextContent('Mercadinho P ★ 8 un')
  expect(screen.getByTestId('card-importacoes')).toHaveTextContent('Mercadinho A: nunca importou o planogramamais de 2 dias')
  expect(screen.getByTestId('card-minimo')).toHaveTextContent('Mercadinho P: 4 produto(s)')
  expect(screen.getByTestId('card-movimentacoes')).toHaveTextContent('Entrada manual · TESTE Coca · 10 un')
})

test('perfil sem permissões não vê cartões', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR], 'GET /dashboard': () => [200, {}] })
  renderizar('/', { logadoComo: COMPRADOR })
  await screen.findByText('Olá, Comprador Teste')
  expect(screen.queryByTestId('card-central')).toBeNull()
  expect(screen.getByText('Ainda não há telas liberadas para o seu perfil.')).toBeInTheDocument()
})

test('o cartão Câmeras saiu do Início (não há integração com o SIM Next)', async () => {
  simularApi({ 'GET /auth/eu': () => [200, ADMIN], 'GET /dashboard': () => [200, { cameras: { endereco: '' } }] })
  renderizar('/', { logadoComo: ADMIN })
  expect(await screen.findByRole('heading', { name: /Olá/ })).toBeInTheDocument()
  expect(screen.queryByTestId('card-cameras')).toBeNull()
  expect(screen.queryByText('Abrir câmeras')).toBeNull()
})

test('cartão de produtos acabando: quebras chegaram a 80% do comprado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, ADMIN], 'GET /dashboard': () => [200, { ...D, produtos_acabando: [
    { mercadinho_id: 'P', mercadinho_nome: 'Mercadinho P', produto_codigo: '1001', produto_nome: 'TESTE Coca', comprado: 10, quebras: 8, percentual: 80 }] }] })
  renderizar('/', { logadoComo: ADMIN })
  const card = await screen.findByTestId('card-acabando')
  expect(card).toHaveTextContent('TESTE Coca · Mercadinho P: 8 de quebra para 10 comprados (80%)')
  expect(card).toHaveClass('alerta-grave')
})

test('cartão de abastecer o estoque central', async () => {
  simularApi({ 'GET /auth/eu': () => [200, ADMIN], 'GET /dashboard': () => [200, { ...D, abastecer_central: { unidades: 17, ultimo_aviso_em: null,
    itens: [{ produto_codigo: '8001', produto_nome: 'TESTE Detergente', saldo: 3, estoque_critico: 5, estoque_ideal: 20, comprar: 17 }] } }] })
  renderizar('/', { logadoComo: ADMIN })
  const card = await screen.findByTestId('card-abastecer')
  expect(card).toHaveTextContent('1 produto(s) no estoque crítico ou abaixo · comprar 17 un')
  expect(card).toHaveTextContent('TESTE Detergente: saldo 3 (crítico 5) · comprar 17')
})
