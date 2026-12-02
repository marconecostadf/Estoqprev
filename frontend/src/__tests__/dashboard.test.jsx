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
  expect(screen.getByTestId('card-importacoes')).toHaveTextContent('Mercadinho A: nunca importou o picklistmais de 2 dias')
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

test('ícone Câmeras: sem endereço explica o SIM Next; com endereço abre numa janela', async () => {
  const abrir = vi.spyOn(window, 'open').mockImplementation(() => null)
  simularApi({ 'GET /auth/eu': () => [200, ADMIN], 'GET /dashboard': () => [200, { cameras: { endereco: '' } }] })
  const { unmount } = renderizar('/', { logadoComo: ADMIN })
  expect(await screen.findByTestId('card-cameras')).toHaveTextContent('Abra o SIM Next no computador')
  expect(screen.queryByText('Abrir câmeras')).toBeNull()
  unmount()

  const PESSOAS = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'pessoas'] }
  simularApi({ 'GET /auth/eu': () => [200, PESSOAS], 'GET /dashboard': () => [200, { cameras: { endereco: 'https://cameras.exemplo.com.br' } }] })
  renderizar('/', { logadoComo: PESSOAS })
  fireEvent.click(await screen.findByText('Abrir câmeras'))
  expect(abrir).toHaveBeenCalledWith('https://cameras.exemplo.com.br', 'estoqprev-cameras', 'width=1200,height=800')
  expect(screen.getByText('Cadastrar pessoa')).toHaveAttribute('href', '/pessoas?nova=1')
  abrir.mockRestore()
})
