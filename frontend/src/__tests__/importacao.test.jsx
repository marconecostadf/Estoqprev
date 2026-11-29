import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const ADMIN_IMP = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'importacao'] }
const CAMPOS = {
  mercadinho: [
    { chave: 'codigo', nome: 'Código', obrigatorio: true },
    { chave: 'nome', nome: 'Nome', obrigatorio: true },
    { chave: 'estoque_local', nome: 'Estoque local', obrigatorio: true },
    { chave: 'validade', nome: 'Data de validade', obrigatorio: false },
  ],
  produtos: [{ chave: 'codigo', nome: 'Código', obrigatorio: true }],
}

function backend({ salvo = {}, previa, confirmar } = {}) {
  return simularApi({
    'GET /auth/eu': () => [200, ADMIN_IMP],
    'GET /importacao/campos': () => [200, CAMPOS],
    'GET /importacao/mercadinhos': () => [200, [{ id: 'm1', nome: 'Mercadinho A', ultima_importacao_em: null }]],
    'GET /importacao/historico': () => [200, []],
    'POST /importacao/colunas': () => [200, {
      colunas: ['Cód', 'Descrição', 'Saldo', 'Fornecedor', 'Validade'],
      amostra: [['1', 'Coca', '5', 'X', '2027-01-31']], linha_cabecalho: 1, total_linhas: 1, mapeamento_salvo: salvo,
    }],
    'POST /importacao/previa': previa || (() => [200, {
      ok: true, erros: [], total: 3,
      resumo: { atualizados: 4, novos: 2, inativados: 1, reativados: 0, novos_no_cadastro: 2 },
      exemplos: { inativados: [{ codigo: '9', nome: 'Pipoca' }], novos: [] },
    }]),
    'POST /importacao/confirmar': confirmar || (() => [200, { id: 'i1', resumo: { atualizados: 4, novos: 2, inativados: 1 } }]),
  })
}

async function escolherArquivo() {
  const arq = new File(['x'], 'lista.xlsx')
  await userEvent.upload(screen.getByLabelText(/Arquivo Excel/), arq)
}

test('menu e tela de importação só para quem tem a permissão', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/importacao', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  expect(screen.getByRole('navigation', { name: 'Menu principal' })).not.toHaveTextContent('Importar planilha')
})

test('lê as colunas, permite mapear, mostra o resumo e confirma', async () => {
  const chamadas = backend()
  renderizar('/importacao', { logadoComo: ADMIN_IMP })
  await screen.findByRole('option', { name: 'Mercadinho A' })
  await userEvent.selectOptions(screen.getByLabelText('Mercadinho'), 'm1')
  await escolherArquivo()
  const mapa = await screen.findByLabelText('Mapeamento de colunas')
  await userEvent.selectOptions(within(mapa).getByLabelText('Código *'), 'Cód')
  await userEvent.selectOptions(within(mapa).getByLabelText('Nome *'), 'Descrição')
  await userEvent.selectOptions(within(mapa).getByLabelText('Estoque local *'), 'Saldo')
  expect(within(mapa).getByText('Ex.: Coca')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Conferir antes de importar' }))

  expect(await screen.findByTestId('resumo-atualizados')).toHaveTextContent('4')
  expect(screen.getByTestId('resumo-novos')).toHaveTextContent('2')
  expect(screen.getByTestId('resumo-inativados')).toHaveTextContent('1')
  const previa = chamadas.find((c) => c.caminho === '/importacao/previa')
  expect(JSON.parse(previa.corpo.mapeamento)).toEqual({ codigo: 'Cód', nome: 'Descrição', estoque_local: 'Saldo' })
  expect(previa.corpo.mercadinho_id).toBe('m1')
  expect(chamadas.some((c) => c.caminho === '/importacao/confirmar')).toBe(false)

  await userEvent.click(screen.getByRole('button', { name: 'Confirmar importação' }))
  expect(await screen.findByRole('status')).toHaveTextContent('4 atualizados, 2 novos, 1 inativados')
})

test('mapeamento salvo vem preenchido no próximo envio', async () => {
  backend({ salvo: { codigo: 'Cód', nome: 'Descrição', estoque_local: 'Saldo', validade: 'Validade' } })
  renderizar('/importacao', { logadoComo: ADMIN_IMP })
  await screen.findByLabelText('Mercadinho')
  await escolherArquivo()
  const mapa = await screen.findByLabelText('Mapeamento de colunas')
  expect(within(mapa).getByLabelText('Código *')).toHaveValue('Cód')
  expect(within(mapa).getByLabelText('Data de validade')).toHaveValue('Validade')
})

test('coluna salva que não existe no arquivo aparece marcada', async () => {
  backend({ salvo: { codigo: 'Código Antigo' } })
  renderizar('/importacao', { logadoComo: ADMIN_IMP })
  await screen.findByLabelText('Mercadinho')
  await escolherArquivo()
  const mapa = await screen.findByLabelText('Mapeamento de colunas')
  expect(within(mapa).getByLabelText('Código *')).toHaveDisplayValue('Código Antigo (não existe neste arquivo)')
})

test('exige escolher o mercadinho', async () => {
  const chamadas = backend()
  renderizar('/importacao', { logadoComo: ADMIN_IMP })
  await screen.findByLabelText('Mercadinho')
  await escolherArquivo()
  await userEvent.click(await screen.findByRole('button', { name: 'Conferir antes de importar' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Escolha o mercadinho desta planilha.')
  expect(chamadas.some((c) => c.caminho === '/importacao/previa')).toBe(false)
})

test('planilha com erro mostra a lista de erros e não deixa confirmar', async () => {
  backend({ previa: () => [200, { ok: false, erros: ['Linha 3: valor inválido em "Preço" (Preço de venda): "abc".'] }] })
  renderizar('/importacao', { logadoComo: ADMIN_IMP })
  await screen.findByRole('option', { name: 'Mercadinho A' })
  await userEvent.selectOptions(screen.getByLabelText('Mercadinho'), 'm1')
  await escolherArquivo()
  await userEvent.click(await screen.findByRole('button', { name: 'Conferir antes de importar' }))
  const erros = await screen.findByRole('alert', { name: 'Erros da planilha' })
  expect(erros).toHaveTextContent('Nada foi importado')
  expect(erros).toHaveTextContent('Linha 3: valor inválido em "Preço"')
  expect(screen.queryByRole('button', { name: 'Confirmar importação' })).toBeNull()
})
