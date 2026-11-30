import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'conferencia', 'critica_perdas'] }
const CONF = { id: 'c1', local: 'mercadinho', mercadinho_id: 'P', mercadinho_nome: 'Meridian', situacao: 'contando',
  criado_em: '2026-11-30T10:00:00Z', criado_por_nome: 'Admin Teste' }
const PRODUTOS = [
  { produto_codigo: '1001', produto_nome: 'TESTE Coca', codigo_barras: '789', contado: false },
  { produto_codigo: '2001', produto_nome: 'TESTE Pipoca Bacon', codigo_barras: null, contado: false },
]
const REVISAO = {
  conferencia: { ...CONF, situacao: 'revisao' },
  itens: [
    { id: 'i1', produto_codigo: '2001', produto_nome: 'TESTE Pipoca Bacon', quantidade_sistema: 5, origem_sistema: 'produtos_a_vencer',
      quantidade_contada: 2, diferenca: -3, valor_diferenca: -9, quantidade_perda: 3, quantidade_sobra: 0, quantidade_troca: 0,
      motivo: null, contado_por_nome: 'Ana' },
    { id: 'i2', produto_codigo: '2002', produto_nome: 'TESTE Pipoca Natural', quantidade_sistema: 2, origem_sistema: 'picklist',
      quantidade_contada: 4, diferenca: 2, valor_diferenca: 4.8, quantidade_perda: 0, quantidade_sobra: 2, quantidade_troca: 0,
      motivo: 'sobra', contado_por_nome: 'Ana' },
  ],
  trocas: [],
  resumo: { contados: 2, com_divergencia: 2, sem_sistema: 0, unidades_falta: 3, valor_falta: 9, unidades_sobra: 2, unidades_troca: 0, faltas_sem_motivo: 1 },
}

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/conferencia', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('começa a conferência e conta sem ver a quantidade do sistema', async () => {
  let itens = []
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /conferencias/locais': () => [200, { mercadinhos: [{ id: 'P', nome: 'Meridian' }], abertas: [] }],
    'GET /conferencias': () => [200, []],
    'POST /conferencias': () => [201, { conferencia: CONF, itens: [], trocas: [] }],
    'GET /conferencias/c1': () => [200, { conferencia: CONF, itens, trocas: [] }],
    'GET /conferencias/c1/produtos': () => [200, PRODUTOS],
    'PUT /conferencias/c1/itens': (c) => { itens = [{ id: 'i1', produto_codigo: c.produto_codigo, quantidade_contada: c.quantidade_contada }]; return [200, itens[0]] },
    'POST /conferencias/c1/terminar-contagem': () => [200, REVISAO],
  })
  renderizar('/conferencia', { logadoComo: U })
  await screen.findByRole('option', { name: 'Meridian' })
  await userEvent.selectOptions(screen.getByLabelText('Onde vai contar'), 'P')
  await userEvent.click(screen.getByRole('button', { name: 'Começar conferência' }))
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ local: 'mercadinho', mercadinho_id: 'P' })
  const [coca] = await screen.findAllByTestId('produto-contar')
  expect(coca).not.toHaveTextContent('Sistema')
  await userEvent.type(within(coca).getByLabelText('Quantidade contada de TESTE Coca'), '7')
  await userEvent.click(within(coca).getByRole('button', { name: 'Gravar' }))
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ produto_codigo: '1001', quantidade_contada: 7 })
  expect(await screen.findByText('Contado: 7 un')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Terminar contagem' }))
  expect(screen.getByText(/não pode mais recontar/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Sim, terminar e ver diferenças' }))
  expect(chamadas.some((c) => c.caminho === '/conferencias/c1/terminar-contagem')).toBe(true)
})

test('revisão: motivo obrigatório, troca com diferença de valor e finalizar', async () => {
  let estado = REVISAO
  const comMotivo = { ...REVISAO, itens: [{ ...REVISAO.itens[0], motivo: 'furto' }, REVISAO.itens[1]], resumo: { ...REVISAO.resumo, faltas_sem_motivo: 0 } }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /conferencias/locais': () => [200, { mercadinhos: [], abertas: [{ ...CONF, situacao: 'revisao' }] }],
    'GET /conferencias': () => [200, []],
    'GET /conferencias/c1': () => [200, estado],
    'PUT /conferencias/c1/itens/i1/motivo': () => [200, (estado = comMotivo)],
    'POST /conferencias/c1/trocas': () => [201, {
      ...comMotivo,
      itens: [{ ...comMotivo.itens[0], quantidade_perda: 1, quantidade_troca: 2 }, { ...comMotivo.itens[1], quantidade_sobra: 0, quantidade_troca: 2 }],
      trocas: [{ id: 't1', quantidade: 2, falta_produto_nome: 'TESTE Pipoca Bacon', sobra_produto_nome: 'TESTE Pipoca Natural',
        valor_falta: 6, valor_sobra: 4.8, diferenca_valor: -1.2 }],
    }],
    'POST /conferencias/c1/finalizar': () => [200, { ...comMotivo, conferencia: { ...CONF, situacao: 'finalizada', finalizada_em: '2026-11-30T11:00:00Z', finalizada_por_nome: 'Admin Teste' } }],
  })
  renderizar('/conferencia', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Continuar' }))
  const [bacon, natural] = await screen.findAllByTestId('divergencia')
  expect(bacon).toHaveTextContent('-3 un')
  expect(bacon).toHaveTextContent('Sistema 5 (Produtos a vencer) · contado 2')
  expect(natural).toHaveTextContent('Sobra: 2 un')
  expect(screen.getByRole('button', { name: 'Finalizar conferência' })).toBeDisabled()
  await userEvent.selectOptions(within(bacon).getByLabelText('Motivo (3 un)'), 'furto')
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ motivo: 'furto' })
  await userEvent.selectOptions(screen.getByLabelText('Faltou'), 'i1')
  await userEvent.selectOptions(screen.getByLabelText('Sobrou'), 'i2')
  await userEvent.click(screen.getByRole('button', { name: 'Vincular troca' }))
  expect(await screen.findByTestId('troca')).toHaveTextContent('diferença -R$ 1,20')
  await userEvent.click(screen.getByRole('button', { name: 'Finalizar conferência' }))
  expect(await screen.findByText(/Finalizada em/)).toBeInTheDocument()
})

test('crítica: filtros e totais', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /critica': () => [200, {
      linhas: [{ id: 'x-furto', finalizada_em: '2026-11-30T11:00:00Z', local_nome: 'Meridian', produto_nome: 'TESTE Pipoca Bacon',
        motivo: 'furto', motivo_nome: 'Furto', quantidade: -1, valor: -3, quantidade_sistema: 5, quantidade_contada: 2, contado_por_nome: 'Ana' }],
      trocas: [], totais: { quebra: { unidades: 0, valor: 0 }, furto: { unidades: 1, valor: 3 }, perda: { unidades: 0, valor: 0 }, sobra: { unidades: 0, valor: 0 }, troca: { unidades: 0, valor: 0 } },
      resumo: { unidades_perdidas: 1, valor_perdido: 3, unidades_sobra: 0, valor_sobra: 0, diferenca_trocas: 0 },
      mercadinhos: [{ id: 'P', nome: 'Meridian' }], funcionarios: [{ id: 'f1', nome: 'Ana' }],
    }],
  })
  renderizar('/critica-perdas', { logadoComo: U })
  const linha = await screen.findByTestId('linha-critica')
  expect(linha).toHaveTextContent('Furto')
  expect(linha).toHaveTextContent('-R$ 3,00')
  expect(screen.getByTestId('resumo-critica')).toHaveTextContent('Furto (1 un)')
  await userEvent.selectOptions(screen.getByLabelText('Onde'), 'P')
  expect(chamadas.at(-1).caminho).toBe('/critica?local=mercadinhos&mercadinho_id=P')
  await userEvent.selectOptions(screen.getByLabelText('Funcionário'), 'f1')
  await userEvent.selectOptions(screen.getByLabelText('Motivo'), 'furto')
  expect(chamadas.at(-1).caminho).toBe('/critica?local=mercadinhos&mercadinho_id=P&motivo=furto&funcionario_id=f1')
})
