import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, renderizar, simularApi } from './apoio'

test('login com senha errada mostra mensagem clara', async () => {
  simularApi({ 'POST /auth/login': () => [401, { detail: 'E-mail ou senha incorretos.' }] })
  renderizar('/')
  await userEvent.type(screen.getByLabelText('E-mail'), 'admin@teste.com')
  await userEvent.type(screen.getByLabelText('Senha'), 'errada')
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('E-mail ou senha incorretos.')
  expect(localStorage.getItem('estoqprev_token')).toBeNull()
})

test('login correto guarda o token e mostra o início com o menu do perfil', async () => {
  const chamadas = simularApi({ 'POST /auth/login': () => [200, { token: 'abc', usuario: ADMIN }] })
  renderizar('/')
  await userEvent.type(screen.getByLabelText('E-mail'), 'admin@teste.com')
  await userEvent.type(screen.getByLabelText('Senha'), 'senha-admin')
  await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
  expect(await screen.findByText('Olá, Admin Teste')).toBeInTheDocument()
  expect(localStorage.getItem('estoqprev_token')).toBe('abc')
  expect(chamadas[0].corpo).toEqual({ login: 'admin@teste.com', senha: 'senha-admin' })
  const menu = screen.getByRole('navigation', { name: 'Menu principal' })
  for (const nome of ['Funcionários', 'Perfis e permissões', 'Mercadinhos', 'Parâmetros', 'Auditoria']) {
    expect(menu).toHaveTextContent(nome)
  }
})

test('sair apaga a sessão e volta ao login', async () => {
  simularApi({ 'GET /auth/eu': () => [200, ADMIN] })
  renderizar('/', { logadoComo: ADMIN })
  await userEvent.click(await screen.findByRole('button', { name: 'Sair' }))
  expect(screen.getByRole('button', { name: 'Entrar' })).toBeInTheDocument()
  expect(localStorage.getItem('estoqprev_token')).toBeNull()
})

test('sessão expirada volta ao login', async () => {
  simularApi({ 'GET /auth/eu': () => [401, { detail: 'Sessão expirada ou inválida. Entre novamente.' }] })
  renderizar('/', { logadoComo: ADMIN })
  expect(await screen.findByRole('button', { name: 'Entrar' })).toBeInTheDocument()
})

test('tela de entrada: mostrar a senha e ir para criar conta e esqueci a senha', async () => {
  simularApi({ 'GET /auth/eu': () => [401, { detail: 'não logado' }] })
  renderizar('/')
  const senha = await screen.findByLabelText('Senha')
  expect(senha).toHaveAttribute('type', 'password')
  await userEvent.click(screen.getByRole('button', { name: 'Mostrar senha' }))
  expect(senha).toHaveAttribute('type', 'text')
  await userEvent.click(screen.getByRole('button', { name: 'Criar minha conta' }))
  expect(screen.getByRole('heading', { name: 'Criar minha conta' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: '← Voltar para entrar' }))
  await userEvent.click(screen.getByRole('button', { name: 'Esqueci a senha' }))
  expect(screen.getByText('Passo 1 de 2: informe o e-mail da sua conta.')).toBeInTheDocument()
})
