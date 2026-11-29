import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, renderizar, simularApi } from './apoio'

test('o menu fica numa barra lateral com as telas, o usuário e o botão Sair', async () => {
  simularApi({ 'GET /auth/eu': () => [200, ADMIN] })
  const { container } = renderizar('/', { logadoComo: ADMIN })
  await screen.findByText('Olá, Admin Teste')
  const lateral = container.querySelector('aside.lateral')
  expect(lateral).not.toBeNull()
  const menu = within(lateral).getByRole('navigation', { name: 'Menu principal' })
  expect(within(menu).getByRole('link', { name: 'Início' })).toHaveClass('active')
  expect(within(menu).getByRole('link', { name: 'Parâmetros' })).toBeInTheDocument()
  expect(lateral).toHaveTextContent('Admin Teste')
  expect(within(lateral).getByRole('button', { name: 'Sair' })).toBeInTheDocument()
  expect(container.querySelector('header nav')).toBeNull()
})

test('no celular o botão ☰ abre o menu lateral e ele fecha ao escolher uma tela', async () => {
  simularApi({ 'GET /auth/eu': () => [200, ADMIN], 'GET /parametros': () => [200, { percentual_custo: 60, prazo_alerta_validade_dias: 30 }] })
  const { container } = renderizar('/', { logadoComo: ADMIN })
  await screen.findByText('Olá, Admin Teste')
  const botao = screen.getByRole('button', { name: 'Abrir menu' })
  expect(botao).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(botao)
  expect(botao).toHaveAttribute('aria-expanded', 'true')
  expect(container.querySelector('.app')).toHaveClass('menu-aberto')
  await userEvent.click(within(screen.getByRole('navigation', { name: 'Menu principal' })).getByRole('link', { name: 'Parâmetros' }))
  expect(await screen.findByRole('heading', { name: 'Parâmetros' })).toBeInTheDocument()
  expect(container.querySelector('.app')).not.toHaveClass('menu-aberto')
})

test('tocar fora do menu aberto fecha o menu', async () => {
  simularApi({ 'GET /auth/eu': () => [200, ADMIN] })
  const { container } = renderizar('/', { logadoComo: ADMIN })
  await screen.findByText('Olá, Admin Teste')
  await userEvent.click(screen.getByRole('button', { name: 'Abrir menu' }))
  await userEvent.click(screen.getByTestId('fundo-menu'))
  expect(container.querySelector('.app')).not.toHaveClass('menu-aberto')
})
