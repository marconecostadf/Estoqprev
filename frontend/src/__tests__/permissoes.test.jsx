import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

test('perfil sem permissões não vê as telas de administração no menu', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Olá, Comprador Teste')).toBeInTheDocument()
  const menu = screen.getByRole('navigation', { name: 'Menu principal' })
  for (const nome of ['Funcionários', 'Perfis e permissões', 'Mercadinhos', 'Parâmetros', 'Auditoria']) {
    expect(menu).not.toHaveTextContent(nome)
  }
  expect(screen.getByText('Ainda não há telas liberadas para o seu perfil.')).toBeInTheDocument()
})

test.each(['/funcionarios', '/perfis', '/mercadinhos', '/parametros', '/auditoria'])(
  'abrir %s pelo endereço sem permissão mostra "Acesso negado"', async (rota) => {
    const chamadas = simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
    renderizar(rota, { logadoComo: COMPRADOR })
    expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
    expect(chamadas.filter((c) => !['/auth/eu', '/menu/ordem'].includes(c.caminho))).toHaveLength(0)
  })

test('perfil com uma permissão vê só aquela tela', async () => {
  const u = { ...COMPRADOR, permissoes: ['mercadinhos'] }
  simularApi({ 'GET /auth/eu': () => [200, u], 'GET /mercadinhos': () => [200, []] })
  renderizar('/', { logadoComo: u })
  await screen.findByText('Olá, Comprador Teste')
  const menu = screen.getByRole('navigation', { name: 'Menu principal' })
  expect(menu).toHaveTextContent('Mercadinhos')
  expect(menu).not.toHaveTextContent('Parâmetros')
})

test('tela de perfis: Administrador fixo e alteração de outro perfil é enviada', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, ADMIN],
    'GET /perfis': () => [200, {
      catalogo: [{ chave: 'mercadinhos', nome: 'Cadastro de mercadinhos' }, { chave: 'parametros', nome: 'Parâmetros' }],
      perfis: [
        { id: 'administrador', nome: 'Administrador', permissoes: ['mercadinhos', 'parametros'], fixo: true },
        { id: 'operador_mercadinho', nome: 'Operador de mercadinho', permissoes: [], fixo: false },
      ],
    }],
    'PUT /perfis/operador_mercadinho': (c) => [200, { id: 'operador_mercadinho', ...c }],
  })
  renderizar('/perfis', { logadoComo: ADMIN })
  const admin = await screen.findByRole('group', { name: 'Administrador' })
  admin.querySelectorAll('input').forEach((i) => expect(i).toBeDisabled())
  const comprador = screen.getByRole('group', { name: 'Operador de mercadinho' })
  await userEvent.click(comprador.querySelector('input'))
  await userEvent.click(screen.getByRole('button', { name: 'Salvar Operador de mercadinho' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Permissões de "Operador de mercadinho" salvas.')
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ permissoes: ['mercadinhos'] })
})
