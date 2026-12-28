import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, nome: 'Caio Teste', permissoes: [...ADMIN.permissoes, 'separacao', 'recebimento'] }
const CONT = { reservada: 2, separada: 0, enviada: 1, recebida: 0 }
const P = { mercadinho_id: 'P', mercadinho_nome: 'Mercadinho P', prioritario: true, itens: [
  { id: 's1', situacao: 'reservada', produto_codigo: '1001', produto_nome: 'TESTE Coca', quantidade: 8, validade: '2026-12-04',
    situacao_validade: 'alerta', dias_para_vencer: 5 }] }
const A = { mercadinho_id: 'A', mercadinho_nome: 'Mercadinho A', prioritario: false, itens: [
  { id: 's2', situacao: 'reservada', produto_codigo: '1001', produto_nome: 'TESTE Coca', quantidade: 2, validade: '2027-03-01',
    situacao_validade: 'ok', dias_para_vencer: 92 }] }
const ENVIADA = { id: 's3', situacao: 'enviada', produto_codigo: '1001', produto_nome: 'TESTE Coca', quantidade: 8,
  validade: '2026-12-04', situacao_validade: 'alerta', dias_para_vencer: 5, enviado_por_nome: 'Caio Teste',
  enviado_em: '2026-11-29T12:00:00Z', valor: 64 }

test('sem permissão: acesso negado nas duas telas', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/separacao', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('separa em lote com a validade em destaque', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /separacao': () => [200, { mercadinhos: [P, A], contagem: CONT }],
    'POST /separacao/separar': (c) => [200, { feitos: c.ids.map((id) => ({ id })), erros: [] }],
  })
  renderizar('/separacao', { logadoComo: U })
  const grupos = await screen.findAllByTestId('grupo-separacao')
  expect(grupos[0]).toHaveTextContent('Mercadinho P')
  expect(grupos[0]).toHaveTextContent('Validade: 04/12/2026 (5 dias) Vence em breve')
  expect(screen.getByRole('tab', { name: 'A separar (2)' })).toBeInTheDocument()
  const botao = screen.getByRole('button', { name: 'Marcar como separado' })
  expect(botao).toBeDisabled()
  await userEvent.click(screen.getByLabelText('Marcar tudo de Mercadinho P'))
  await userEvent.click(screen.getByLabelText('Marcar TESTE Coca para Mercadinho A'))
  expect(screen.getByText('2 marcado(s)')).toBeInTheDocument()
  await userEvent.click(botao)
  expect(await screen.findByRole('status')).toHaveTextContent('2 item(ns) separado(s).')
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ ids: ['s1', 's2'] })
})

test('envio com erro mostra o motivo; aba em trânsito mostra o saldo pelo custo', async () => {
  const sep = { ...P, itens: [{ ...P.itens[0], situacao: 'separada', separado_por_nome: 'Caio Teste', separado_em: '2026-11-29T11:00:00Z' }] }
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /separacao': (_, c) => [200, { mercadinhos: c.includes('separada') ? [sep] : [{ ...P, itens: [ENVIADA] }], contagem: CONT }],
    'POST /separacao/enviar': () => [200, { feitos: [], erros: [{ id: 's1', erro: 'TESTE Coca: saldo insuficiente no lote do central.' }] }],
    'GET /separacao/transito': () => [200, { total: { unidades: 8, valor: 64, do_central: 8, de_compras: 0 }, mercadinhos: [{ ...P, itens: [ENVIADA] }] }],
  })
  renderizar('/separacao', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: /Separadas/ }))
  expect(await screen.findByText(/Separado por Caio Teste/)).toBeInTheDocument()
  await userEvent.click(screen.getByLabelText('Marcar TESTE Coca para Mercadinho P'))
  await userEvent.click(screen.getByRole('button', { name: 'Enviar (sai do central)' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('saldo insuficiente')
  await userEvent.click(screen.getByRole('tab', { name: /Em trânsito/ }))
  const t = await screen.findByTestId('transito')
  expect(t).toHaveTextContent('8un em trânsito')
  expect(t).toHaveTextContent('R$ 64,00valor pelo custo')
  expect(screen.getByText(/Enviado por Caio Teste/)).toBeInTheDocument()
  window.print = vi.fn()
  await userEvent.click(screen.getByRole('button', { name: 'Imprimir' }))
  expect(window.print).toHaveBeenCalled()
})

test('recebimento com divergência e "chegou tudo certo"', async () => {
  const compra = { ...ENVIADA, id: 's4', origem: 'compra', quantidade: 5, produto_nome: 'TESTE Água', situacao_validade: 'sem_validade', validade: null }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /separacao': () => [200, { mercadinhos: [{ ...P, itens: [ENVIADA] }, { ...A, itens: [compra] }], contagem: CONT }],
    'POST /separacao/s3/receber': (c) => [200, { ...ENVIADA, situacao: 'recebida', quantidade_recebida: c.quantidade_recebida, divergencia: c.quantidade_recebida - 8 }],
    'POST /separacao/receber-tudo': (c) => [200, { feitos: c.ids.map((id) => ({ id, divergencia: 0 })), erros: [] }],
  })
  renderizar('/recebimento', { logadoComo: U })
  const linhas = await screen.findAllByTestId('item-recebimento')
  expect(linhas[0]).toHaveTextContent('Validade: 04/12/2026')
  expect(linhas[1]).toHaveTextContent('Compra no mercado')
  const campo = within(linhas[0]).getByLabelText('Quantidade que chegou')
  await userEvent.clear(campo)
  await userEvent.type(campo, '6')
  expect(within(linhas[0]).getByTestId('divergencia')).toHaveTextContent('Divergência: 2 a menos')
  await userEvent.type(within(linhas[0]).getByLabelText('Observação'), 'caixa amassada')
  await userEvent.click(within(linhas[0]).getByRole('button', { name: 'Confirmar recebimento' }))
  expect(await screen.findByRole('status')).toHaveTextContent('divergência de -2 un (registrada)')
  expect(chamadas.find((c) => c.caminho === '/separacao/s3/receber').corpo).toEqual({ quantidade_recebida: 6, observacao: 'caixa amassada' })
  const grupoA = screen.getAllByTestId('grupo-recebimento')[1]
  await userEvent.click(within(grupoA).getByRole('button', { name: 'Chegou tudo certo' }))
  expect(await screen.findByText('1 item(ns) de Mercadinho A recebidos sem divergência.')).toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Mercadinho'), 'A')
  expect(screen.getAllByTestId('grupo-recebimento')).toHaveLength(1)
})

test('separação e recebimento mostram só o código de barras; caixinhas de categoria filtram', async () => {
  const G = { mercadinho_id: 'P', mercadinho_nome: 'Mercadinho P', prioritario: false, itens: [
    { id: 'c1', situacao: 'reservada', produto_codigo: 'COD77', codigo_barras: '7891000', produto_nome: 'TESTE Coca', quantidade: 2, categoria: 'Bebidas' },
    { id: 'c2', situacao: 'reservada', produto_codigo: 'COD78', codigo_barras: '7892000', produto_nome: 'TESTE Detergente', quantidade: 1, categoria: 'Limpeza' },
    { id: 'c3', situacao: 'reservada', produto_codigo: 'COD79', produto_nome: 'TESTE Pipoca', quantidade: 3, categoria: 'Sem categoria' }] }
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /separacao': () => [200, { mercadinhos: [G], contagem: CONT }] })
  renderizar('/separacao', { logadoComo: U })
  const itens = await screen.findAllByTestId('item-separacao')
  expect(itens).toHaveLength(3)
  expect(itens[0]).toHaveTextContent('7891000')
  for (const it of itens) expect(it.textContent).not.toMatch(/COD7/)
  const filtro = screen.getByTestId('filtro-categorias')
  expect(within(filtro).getByLabelText('Todas')).toBeChecked()
  await userEvent.click(within(filtro).getByLabelText('Bebidas'))
  await userEvent.click(within(filtro).getByLabelText('Limpeza'))
  expect(within(filtro).getByLabelText('Todas')).not.toBeChecked()
  expect(screen.getAllByTestId('item-separacao').map((i) => within(i).getByText(/TESTE/).textContent)).toEqual(['TESTE Coca', 'TESTE Detergente'])
  await userEvent.click(screen.getByLabelText('Marcar tudo de Mercadinho P'))
  expect(screen.getByText('2 marcado(s)')).toBeInTheDocument()
  await userEvent.click(within(filtro).getByLabelText('Todas'))
  expect(screen.getAllByTestId('item-separacao')).toHaveLength(3)
  expect(screen.getByText('2 marcado(s)')).toBeInTheDocument() // trocar o filtro não limpa os checks
  expect(screen.getByLabelText('Marcar TESTE Coca para Mercadinho P')).toBeChecked()
  await userEvent.click(within(filtro).getByLabelText('Bebidas'))
  expect(screen.getByTestId('fora-filtro')).toHaveTextContent('1 em outras categorias')
})

test('recebimento mostra só o código de barras', async () => {
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /separacao': () => [200, { mercadinhos: [{ ...P, itens: [{ ...ENVIADA, produto_codigo: 'COD77', codigo_barras: '7891000' }] }], contagem: CONT }] })
  renderizar('/recebimento', { logadoComo: U })
  const it = await screen.findByTestId('item-recebimento')
  expect(it).toHaveTextContent('7891000')
  expect(it.textContent).not.toMatch(/COD77/)
})

test('pausa no central aparece como envio obrigatório com Levar e Trazer', async () => {
  const PZ = { mercadinho_id: 'P', mercadinho_nome: 'Mercadinho P', prioritario: true, itens: [
    { id: 'sp', situacao: 'reservada', origem: 'pausa', produto_codigo: '1001', produto_nome: 'TESTE Coca', quantidade: 10,
      troca: 6, validade: '2026-12-15', situacao_validade: 'alerta', dias_para_vencer: 7 }] }
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /separacao': () => [200, { mercadinhos: [PZ], contagem: CONT }] })
  renderizar('/separacao', { logadoComo: U })
  expect(await screen.findByTestId('pausa-sep')).toHaveTextContent(
    'Pausa no central: envio obrigatório · Levar 10 un · Trazer 6 un de volta para o central (troca)')
})

test('produto vencido do central aparece com aviso de VENCIDO na separação', async () => {
  const V = { ...A, itens: [{ ...A.itens[0], validade: '2026-12-10', situacao_validade: 'vencido', dias_para_vencer: -3 }] }
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /separacao': () => [200, { mercadinhos: [P, V], contagem: CONT }],
  })
  renderizar('/separacao', { logadoComo: U })
  const avisos = await screen.findAllByTestId('vencido-sep')
  expect(avisos).toHaveLength(1)
  expect(avisos[0]).toHaveTextContent('PRODUTO VENCIDO')
  const grupos = screen.getAllByTestId('grupo-separacao')
  expect(grupos[1]).toHaveTextContent('Validade: 10/12/2026 (venceu há 3 dias) Vencido')
})

test('transferência do central aparece na separação e pode ser cancelada', async () => {
  const t = { ...A.itens[0], id: 's9', origem: 'transferencia', criado_por_nome: 'Caio Teste', criado_em: '2026-12-27T20:00:00Z' }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /separacao': () => [200, { mercadinhos: [{ ...A, itens: [t] }], contagem: CONT }],
    'POST /separacao/s9/cancelar-transferencia': () => [200, { ...t, situacao: 'cancelada' }],
  })
  renderizar('/separacao', { logadoComo: U })
  expect(await screen.findByTestId('transferencia-sep')).toHaveTextContent('Transferência pedida por Caio Teste')
  await userEvent.click(screen.getByRole('button', { name: 'Cancelar transferência' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Transferência cancelada: 2 un de TESTE Coca')
  expect(chamadas.some((c) => c.caminho === '/separacao/s9/cancelar-transferencia')).toBe(true)
})
