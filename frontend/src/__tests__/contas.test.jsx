import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, renderizar, simularApi } from './apoio'

test('esqueci a senha: e-mail protegido, data de nascimento e senha nova', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [401, { detail: 'x' }],
    'POST /auth/esqueci-senha': () => [200, { email_protegido: 'ma***********@g****.com', tem_data_nascimento: true }],
    'POST /auth/redefinir-senha': () => [200, { ok: true, mensagem: 'Senha nova criada. Entre com ela.' }],
  })
  renderizar('/')
  await userEvent.click(await screen.findByRole('button', { name: 'Esqueci a senha' }))
  await userEvent.type(screen.getByLabelText('Seu e-mail'), 'marcone.teste@gmail.com')
  await userEvent.click(screen.getByRole('button', { name: 'Continuar' }))
  expect(await screen.findByTestId('email-protegido')).toHaveTextContent('ma***********@g****.com')
  await userEvent.type(screen.getByLabelText('Confirme o e-mail completo'), 'marcone.teste@gmail.com')
  await userEvent.type(screen.getByLabelText('Data de nascimento'), '1980-12-25')
  await userEvent.type(screen.getByLabelText('Senha nova'), '1')
  await userEvent.click(screen.getByRole('button', { name: 'Criar senha nova' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Senha nova criada')
  expect(screen.getByRole('button', { name: 'Entrar' })).toBeInTheDocument()
  expect(chamadas.find((c) => c.caminho === '/auth/redefinir-senha').corpo).toEqual(
    { email: 'marcone.teste@gmail.com', confirmacao_email: 'marcone.teste@gmail.com', data_nascimento: '1980-12-25', nova_senha: '1' })
})

test('esqueci a senha: data errada mostra o erro', async () => {
  simularApi({
    'GET /auth/eu': () => [401, { detail: 'x' }],
    'POST /auth/esqueci-senha': () => [200, { email_protegido: 'an*@e*.com', tem_data_nascimento: true }],
    'POST /auth/redefinir-senha': () => [422, { detail: 'A data de nascimento não confere.' }],
  })
  renderizar('/')
  await userEvent.click(await screen.findByRole('button', { name: 'Esqueci a senha' }))
  await userEvent.type(screen.getByLabelText('Seu e-mail'), 'ana@e.com')
  await userEvent.click(screen.getByRole('button', { name: 'Continuar' }))
  await userEvent.type(await screen.findByLabelText('Confirme o e-mail completo'), 'ana@e.com')
  await userEvent.type(screen.getByLabelText('Data de nascimento'), '2000-01-01')
  await userEvent.type(screen.getByLabelText('Senha nova'), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Criar senha nova' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('não confere')
})

test('criar minha conta envia os campos e avisa que aguarda aprovação', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [401, { detail: 'x' }],
    'POST /auth/criar-conta': () => [201, { ok: true, mensagem: 'Conta criada. Aguarde a aprovação do administrador para entrar.' }],
  })
  renderizar('/')
  await userEvent.click(await screen.findByRole('button', { name: 'Criar minha conta' }))
  const form = screen.getByRole('form', { name: 'Criar minha conta' })
  await userEvent.type(within(form).getByLabelText('Nome'), 'Ana Teste')
  await userEvent.type(within(form).getByLabelText('E-mail'), 'ana@teste.com')
  await userEvent.type(within(form).getByLabelText('Data de nascimento'), '1990-05-17')
  await userEvent.type(within(form).getByLabelText('Senha'), 'a')
  await userEvent.click(within(form).getByRole('button', { name: 'Criar conta' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Aguarde a aprovação')
  expect(chamadas.find((c) => c.caminho === '/auth/criar-conta').corpo).toEqual(
    { nome: 'Ana Teste', email: 'ana@teste.com', data_nascimento: '1990-05-17', senha: 'a' })
})

test('tela de aprovação: escolhe o perfil e aprova', async () => {
  const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'acessos'] }
  let pendentes = [{ id: 'f1', nome: 'Ana Teste', email: 'ana@teste.com', data_nascimento: '1990-05-17', criado_em: '2026-11-30T01:00:00Z' }]
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /funcionarios/pendentes': () => [200, pendentes],
    'GET /perfis': () => [200, { perfis: [{ id: 'operador_mercadinho', nome: 'Operador de mercadinho' }], permissoes: {} }],
    'POST /funcionarios/f1/aprovar': () => { pendentes = []; return [200, { id: 'f1', acesso: 'aprovado' }] },
  })
  renderizar('/aprovacao-acesso', { logadoComo: U })
  const pedido = await screen.findByTestId('pedido-acesso')
  expect(pedido).toHaveTextContent('ana@teste.com · nascimento 17/05/1990')
  const aprovar = within(pedido).getByRole('button', { name: 'Aprovar' })
  expect(aprovar).toBeDisabled()
  await userEvent.selectOptions(await within(pedido).findByLabelText('Perfil de acesso'), 'operador_mercadinho')
  await userEvent.click(aprovar)
  expect(await screen.findByRole('status')).toHaveTextContent('Acesso de Ana Teste aprovado.')
  expect(await screen.findByText('Nenhum pedido de acesso aguardando.')).toBeInTheDocument()
  expect(chamadas.find((c) => c.caminho === '/funcionarios/f1/aprovar').corpo).toEqual({ perfil_id: 'operador_mercadinho' })
})
