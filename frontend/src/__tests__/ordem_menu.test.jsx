import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'
import { GRUPOS_PADRAO, TELAS, montarGrupos } from '../telas'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'ordem_menu'] }

function abrir(rotas = {}) {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /menu/ordem': () => [200, { grupos: [] }],
    'PUT /menu/ordem': (corpo) => [200, corpo],
    'DELETE /menu/ordem': () => [200, { grupos: [] }],
    ...rotas,
  })
  renderizar('/ordem-menu', { logadoComo: U })
  return chamadas
}

const nomesDoGrupo = (gi) => within(screen.getByTestId(`grupo-${gi}`)).queryAllByRole('listitem').map((li) => li.querySelector('.nome')?.textContent).filter(Boolean)

test('os grupos padrão têm todas as telas, sem repetir', () => {
  const caminhos = GRUPOS_PADRAO.flatMap((g) => g.caminhos)
  expect(new Set(caminhos).size).toBe(caminhos.length)
  expect([...caminhos].sort()).toEqual(TELAS.map((t) => t.caminho).sort())
  expect(montarGrupos([]).map((g) => g.nome)).toEqual(['Compras', 'Estoque', 'Prevenção de perdas', 'Cadastros e configurações'])
})

test('tela mostra os grupos padrão já criados e editáveis', async () => {
  abrir()
  expect(await screen.findByRole('heading', { name: 'Ordem do menu' })).toBeInTheDocument()
  expect(await screen.findByLabelText('Nome do grupo 1')).toHaveValue('Compras')
  expect(screen.getByLabelText('Nome do grupo 4')).toHaveValue('Cadastros e configurações')
  expect(nomesDoGrupo(0)).toEqual(['Lista de compra', 'Comprar no mercado', 'Separação e envio', 'Recebimento', 'Recebimento estoque central'])
  expect(screen.getByRole('button', { name: 'Salvar' })).toBeDisabled()
})

test('↑ e ↓ mudam a ordem; no topo do grupo o link passa para o grupo de cima', async () => {
  abrir()
  await screen.findByLabelText('Nome do grupo 1')
  await userEvent.click(screen.getByRole('button', { name: 'Subir Comprar no mercado' }))
  expect(nomesDoGrupo(0).slice(0, 2)).toEqual(['Comprar no mercado', 'Lista de compra'])
  expect(screen.getByRole('button', { name: 'Subir Comprar no mercado' })).toBeDisabled() // primeiro de todos
  await userEvent.click(screen.getByRole('button', { name: 'Subir Estoque central' })) // primeiro do grupo Estoque
  expect(nomesDoGrupo(0).at(-1)).toBe('Estoque central')
  await userEvent.click(screen.getByRole('button', { name: 'Descer Estoque central' }))
  expect(nomesDoGrupo(1)[0]).toBe('Estoque central')
  expect(screen.getByText('Há mudanças não salvas.')).toBeInTheDocument()
})

test('mover link de grupo, renomear, criar e apagar grupo, e salvar para todos', async () => {
  const chamadas = abrir()
  await screen.findByLabelText('Nome do grupo 1')
  await userEvent.click(screen.getByRole('button', { name: 'Novo grupo' }))
  expect(screen.getByLabelText('Nome do grupo 5')).toHaveValue('Novo grupo')
  const nome5 = screen.getByLabelText('Nome do grupo 5')
  await userEvent.clear(nome5)
  await userEvent.type(nome5, 'Favoritos')
  await userEvent.selectOptions(screen.getByLabelText('Mover Ocorrências para o grupo'), 'Favoritos')
  expect(nomesDoGrupo(4)).toEqual(['Ocorrências'])
  await userEvent.click(screen.getByRole('button', { name: 'Subir grupo Favoritos' }))
  expect(screen.getByLabelText('Nome do grupo 4')).toHaveValue('Favoritos')
  // grupo com links não pode ser apagado
  expect(within(screen.getByTestId('grupo-0')).getByRole('button', { name: 'Apagar grupo' })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Novo grupo' }))
  await userEvent.click(within(screen.getByTestId('grupo-5')).getByRole('button', { name: 'Apagar grupo' }))
  expect(screen.queryByLabelText('Nome do grupo 6')).not.toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Salvar' }))
  expect(await screen.findByText('Menu salvo. A nova arrumação já vale para todos os usuários.')).toBeInTheDocument()
  const put = chamadas.find((c) => c.metodo === 'PUT')
  expect(put.corpo.grupos.map((g) => g.nome)).toEqual(['Compras', 'Estoque', 'Prevenção de perdas', 'Favoritos', 'Cadastros e configurações'])
  expect(put.corpo.grupos[3].caminhos).toEqual(['/ocorrencias'])
  // o menu lateral já mostra o grupo novo
  const menu = screen.getByRole('navigation', { name: 'Menu principal' })
  expect(within(menu).getByRole('button', { name: /Cadastros e configurações/ })).toBeInTheDocument()
})

test('arrastar um link (PC) e soltar sobre outro coloca antes dele', async () => {
  abrir()
  await screen.findByLabelText('Nome do grupo 1')
  const origem = within(screen.getByTestId('grupo-3')).getByText('Auditoria').closest('li')
  const destino = within(screen.getByTestId('grupo-0')).getByText('Recebimento', { exact: true }).closest('li')
  const dataTransfer = { setData: () => {}, effectAllowed: '' }
  fireEvent.dragStart(origem, { dataTransfer })
  fireEvent.dragOver(destino, { dataTransfer })
  fireEvent.drop(destino, { dataTransfer })
  expect(nomesDoGrupo(0)).toEqual(['Lista de compra', 'Comprar no mercado', 'Separação e envio', 'Auditoria', 'Recebimento', 'Recebimento estoque central'])
  expect(nomesDoGrupo(3)).not.toContain('Auditoria')
})

test('erro do servidor aparece na tela', async () => {
  abrir({ 'PUT /menu/ordem': () => [422, { detail: 'Já existe um grupo com o nome "Compras".' }] })
  await screen.findByLabelText('Nome do grupo 1')
  await userEvent.click(screen.getByRole('button', { name: 'Descer Lista de compra' }))
  await userEvent.click(screen.getByRole('button', { name: 'Salvar' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Já existe um grupo')
})

test('voltar ao padrão apaga a arrumação salva', async () => {
  const chamadas = abrir({ 'GET /menu/ordem': () => [200, { grupos: [{ nome: 'Tudo', caminhos: TELAS.map((t) => t.caminho) }] }] })
  expect(await screen.findByLabelText('Nome do grupo 1')).toHaveValue('Tudo')
  await userEvent.click(screen.getByRole('button', { name: 'Voltar ao padrão' }))
  expect(await screen.findByText('O menu voltou aos grupos padrão.')).toBeInTheDocument()
  expect(chamadas.some((c) => c.metodo === 'DELETE' && c.caminho === '/menu/ordem')).toBe(true)
  expect(screen.getByLabelText('Nome do grupo 1')).toHaveValue('Compras')
})

test('sem a permissão Ordem do menu a tela fica bloqueada', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/ordem-menu', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('o Início não tem mais os links de acesso rápido', async () => {
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /dashboard': () => [200, {}] })
  renderizar('/', { logadoComo: U })
  await screen.findByText('Olá, Admin Teste')
  expect(screen.queryByText('Acesso rápido')).not.toBeInTheDocument()
  expect(screen.getByRole('main').querySelector('a.atalho')).toBeNull()
})
