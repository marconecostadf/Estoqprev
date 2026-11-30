import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'importacao'] }
const MERCS = [{ id: 'm1', nome: 'Meridian', codigo_touchpay: null }, { id: 'm2', nome: 'Lago Sul', codigo_touchpay: '155555' }]
const PONTO = { codigo: '144480', nome: 'MERIDIAN VALPARAISO 26069', produtos: 48 }
const RESUMO_PICK = { produtos: 48, novos_no_cadastro: 3, unidades: 231, com_necessidade: 48, sairam: 0 }
const arquivo = (nome) => new File(['x'], nome, { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })

function backend(rotas = {}) {
  return simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /importacao/mercadinhos': () => [200, MERCS],
    'GET /importacao/historico': () => [200, [{ id: 'h1', tipo: 'precos', mercadinho_nome: 'Lago Sul', data: '2026-11-29T23:00:00Z',
      funcionario_nome: 'Admin Teste', arquivo: 'Tabela_de_Precos.xlsx', resumo: { produtos: 369, novos_no_cadastro: 0 } }]],
    ...rotas,
  })
}

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/importacao', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('três quadros lado a lado, cada um dizendo de onde extrair no TouchPay', async () => {
  backend()
  renderizar('/importacao', { logadoComo: U })
  expect(await screen.findByTestId('quadro-picklist')).toHaveTextContent('No TouchPay: Estoque › Picklist')
  expect(screen.getByTestId('quadro-precos')).toHaveTextContent('No TouchPay: Vendas › Tabela de preço')
  expect(screen.getByTestId('quadro-validades')).toHaveTextContent('No TouchPay: Estoque › Relatórios operacionais › Produtos a vencer')
  expect(await screen.findByText('Tabela de preços · Lago Sul')).toBeInTheDocument()
  expect(screen.getByText('369 preços')).toBeInTheDocument()
})

test('picklist: na primeira vez pede para ligar o ponto do TouchPay ao mercadinho', async () => {
  const chamadas = backend({
    'POST /importacao/previa': (c) => (JSON.parse(c.vinculos)['144480']
      ? [200, { ok: true, erros: [], pontos: [{ ...PONTO, mercadinho_id: 'm1', mercadinho_nome: 'Meridian', resumo: RESUMO_PICK }] }]
      : [200, { ok: false, erros: ['O ponto de venda 144480 ... não está ligado'], pontos: [{ ...PONTO, mercadinho_id: null }] }]),
    'POST /importacao/confirmar': () => [200, { pontos: [{ ...PONTO, mercadinho_id: 'm1', mercadinho_nome: 'Meridian', resumo: RESUMO_PICK }] }],
  })
  renderizar('/importacao', { logadoComo: U })
  const q = await screen.findByTestId('quadro-picklist')
  await userEvent.upload(within(q).getByLabelText('Arquivo (.xlsx)'), arquivo('Picklist.xlsx'))
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
  const pergunta = await within(q).findByLabelText('Ponto 144480 - MERIDIAN VALPARAISO 26069 é qual mercadinho?')
  expect(within(pergunta).queryByText('Lago Sul')).not.toBeInTheDocument()  // já ligado a outro ponto
  await userEvent.selectOptions(pergunta, 'm1')
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
  expect(await within(q).findByTestId('resumo-picklist')).toHaveTextContent('Meridian: 48 produtos, 48 para repor (231 un), 3 novos no cadastro')
  await userEvent.click(within(q).getByRole('button', { name: 'Confirmar importação' }))
  expect(await within(q).findByRole('status')).toHaveTextContent('Importado: Meridian (48 produtos')
  const conf = chamadas.find((c) => c.caminho === '/importacao/confirmar')
  expect(conf.corpo.tipo).toBe('picklist')
  expect(JSON.parse(conf.corpo.vinculos)).toEqual({ 144480: 'm1' })
})

test('tabela de preços exige escolher o mercadinho', async () => {
  const chamadas = backend({
    'POST /importacao/previa': () => [200, { ok: true, erros: [], pontos: [{ codigo: null, mercadinho_id: 'm2', mercadinho_nome: 'Lago Sul',
      produtos: 369, resumo: { produtos: 369, novos_no_cadastro: 0 } }] }],
  })
  renderizar('/importacao', { logadoComo: U })
  const q = await screen.findByTestId('quadro-precos')
  await userEvent.upload(within(q).getByLabelText('Arquivo (.xlsx)'), arquivo('Tabela_de_Precos.xlsx'))
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
  expect(within(q).getByRole('alert')).toHaveTextContent('Escolha de qual mercadinho')
  await userEvent.selectOptions(within(q).getByLabelText('Mercadinho desta tabela'), 'm2')
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
  expect(await within(q).findByTestId('resumo-precos')).toHaveTextContent('Lago Sul: 369 preços')
  expect(chamadas.find((c) => c.caminho === '/importacao/previa').corpo.mercadinho_id).toBe('m2')
})

test('arquivo errado mostra o erro e as validades mostram vencidos', async () => {
  let vez = 0
  backend({
    'POST /importacao/previa': () => (++vez === 1
      ? [200, { ok: false, erros: ['Este arquivo não parece ser "Produtos a vencer" do TouchPay.'], pontos: [] }]
      : [200, { ok: true, erros: [], pontos: [{ ...PONTO, mercadinho_id: 'm1', mercadinho_nome: 'Meridian',
        resumo: { produtos: 216, novos_no_cadastro: 0, linhas: 216, vencidos: 3, vencendo: 20 } }] }]),
  })
  renderizar('/importacao', { logadoComo: U })
  const q = await screen.findByTestId('quadro-validades')
  await userEvent.upload(within(q).getByLabelText('Arquivo (.xlsx)'), arquivo('Picklist.xlsx'))
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
  expect(await within(q).findByRole('alert')).toHaveTextContent('não parece ser "Produtos a vencer"')
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
  expect(await within(q).findByTestId('resumo-validades')).toHaveTextContent('216 registros de 216 produtos: 3 vencidos, 20 vencendo')
})
