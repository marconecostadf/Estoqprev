import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

test('qualquer perfil vê "Minha senha" e troca a própria senha', async () => {
  const chamadas = simularApi({ 'GET /auth/eu': () => [200, COMPRADOR], 'POST /auth/trocar-senha': () => [200, { ok: true }] })
  renderizar('/', { logadoComo: COMPRADOR })
  await userEvent.click(await screen.findByRole('link', { name: 'Minha senha' }))
  await userEvent.type(screen.getByLabelText('Senha atual'), 'senha123')
  await userEvent.type(screen.getByLabelText('Nova senha'), 'nova123')
  await userEvent.type(screen.getByLabelText('Confirme a nova senha'), 'nova123')
  await userEvent.click(screen.getByRole('button', { name: 'Trocar senha' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Senha alterada.')
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ senha_atual: 'senha123', nova_senha: 'nova123' })
})

test('confirmação diferente não envia', async () => {
  const chamadas = simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/minha-senha', { logadoComo: COMPRADOR })
  await userEvent.type(await screen.findByLabelText('Senha atual'), 'senha123')
  await userEvent.type(screen.getByLabelText('Nova senha'), 'nova123')
  await userEvent.type(screen.getByLabelText('Confirme a nova senha'), 'outra12')
  await userEvent.click(screen.getByRole('button', { name: 'Trocar senha' }))
  expect(screen.getByRole('alert')).toHaveTextContent('não confere')
  expect(chamadas.some((c) => c.metodo === 'POST')).toBe(false)
})

test('administrador cria um perfil novo', async () => {
  const perfis = [{ id: 'administrador', nome: 'Administrador', permissoes: [], fixo: true }]
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, ADMIN],
    'GET /perfis': () => [200, { catalogo: [], perfis }],
    'POST /perfis': (c) => { perfis.push({ id: 'n1', nome: c.nome, permissoes: [], fixo: false }); return [201, perfis.at(-1)] },
  })
  renderizar('/perfis', { logadoComo: ADMIN })
  await userEvent.type(await screen.findByLabelText('Nome do novo perfil'), 'Conferente')
  await userEvent.click(screen.getByRole('button', { name: 'Criar perfil' }))
  expect(await screen.findByRole('group', { name: 'Conferente' })).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ nome: 'Conferente', permissoes: [] })
})
