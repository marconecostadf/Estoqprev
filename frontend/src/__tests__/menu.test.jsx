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
  await userEvent.click(within(menu).getByRole('button', { name: /Cadastros e configurações/ }))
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
  const menu = screen.getByRole('navigation', { name: 'Menu principal' })
  await userEvent.click(within(menu).getByRole('button', { name: /Cadastros e configurações/ }))
  await userEvent.click(within(menu).getByRole('link', { name: 'Parâmetros' }))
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

test('o menu aparece em grupos padrão; tocar no título abre e fecha o grupo', async () => {
  simularApi({ 'GET /auth/eu': () => [200, ADMIN], 'GET /menu/ordem': () => [200, { grupos: [] }] })
  renderizar('/', { logadoComo: ADMIN })
  await screen.findByText('Olá, Admin Teste')
  const menu = screen.getByRole('navigation', { name: 'Menu principal' })
  const titulo = within(menu).getByRole('button', { name: /Cadastros e configurações/ })
  expect(titulo).toHaveAttribute('aria-expanded', 'false')
  expect(within(menu).queryByRole('link', { name: 'Parâmetros' })).not.toBeInTheDocument()
  await userEvent.click(titulo)
  expect(titulo).toHaveAttribute('aria-expanded', 'true')
  expect(within(menu).getByRole('link', { name: 'Parâmetros' })).toBeInTheDocument()
  await userEvent.click(titulo)
  expect(within(menu).queryByRole('link', { name: 'Parâmetros' })).not.toBeInTheDocument()
  // o ADMIN de teste só tem telas de cadastro: grupos sem tela liberada não aparecem
  expect(within(menu).queryByRole('button', { name: /Compras/ })).not.toBeInTheDocument()
})

test('o menu segue os grupos salvos e o grupo da tela atual fica aberto', async () => {
  const u = { ...ADMIN, permissoes: ['compras', 'lista_compra', 'mercadinhos', 'parametros'] }
  simularApi({
    'GET /auth/eu': () => [200, u],
    'GET /mercadinhos': () => [200, []],
    'GET /menu/ordem': () => [200, { grupos: [
      { nome: 'Dia a dia', caminhos: ['/mercadinhos', '/compras'] },
      { nome: 'Config', caminhos: ['/parametros'] },
    ] }],
  })
  renderizar('/mercadinhos', { logadoComo: u })
  await screen.findByRole('heading', { name: 'Mercadinhos' })
  const menu = screen.getByRole('navigation', { name: 'Menu principal' })
  const dia = await within(menu).findByRole('button', { name: /Dia a dia/ })
  expect(dia).toHaveAttribute('aria-expanded', 'true')
  const links = within(menu).getAllByRole('link').map((l) => l.textContent)
  expect(links).toEqual(['Início', 'Mercadinhos', 'Comprar no mercado', 'Minha senha'])
  // Lista de compra não está em grupo nenhum: vai para "Outros", no fim
  const titulos = within(menu).getAllByRole('button').map((b) => b.textContent.replace(/[▸▾]/g, ''))
  expect(titulos).toEqual(['Dia a dia', 'Config', 'Outros'])
})
