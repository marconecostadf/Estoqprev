import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'
import { ADMIN, renderizar, simularApi } from './apoio'
import { esquecerAbaWhatsApp } from '../componentes/enviarSindico'
import { linksWhatsApp, mensagemConferencia, montarConferencia, pdfConferencia, pedidoExtrato, quando } from '../relatorioConferencia'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'ocorrencias'] }
const OC = { id: 'oc1', numero: 7, situacao: 'concluida', mercadinho_id: 'P', mercadinho_nome: 'Meridian', data_hora: '2026-12-01T17:20:00Z', midias: [], rostos: [], pessoa_id: 'p13', orcamento_id: 'o1' }
const ANA = { id: 'p13', rotulo: 'Ana', nome: 'Ana', apartamento: '302', telefone: '5561988881111', tem_foto: false }
const COCA = { produto_codigo: '1001', produto_nome: 'Coca-Cola 350ml', quantidade: 2, preco_venda: 6, preco_cobrado: 6.6, tipo: 'retirado' }
const PIPOCA = { produto_codigo: '2001', produto_nome: 'Pipoca Bacon', quantidade: 1, preco_venda: 5, preco_cobrado: 5.5, tipo: 'retirado' }
const AGUA = { produto_codigo: '3001', produto_nome: 'Agua', quantidade: 1, preco_venda: 3, preco_cobrado: 3, tipo: 'pago' }
const ORC = { id: 'o1', situacao: 'pendente', pago: 0, itens: [COCA, PIPOCA], total: 18.7, saldo: 18.7, alteracoes: [] }

const compartilhar = { canShare: navigator.canShare, share: navigator.share }
beforeEach(() => {
  esquecerAbaWhatsApp()
  URL.createObjectURL = vi.fn(() => 'blob:x')
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
})
afterEach(() => { vi.restoreAllMocks(); Object.assign(navigator, compartilhar) })

const ENVIO = { id: 'ct1', data: '2026-12-23T18:00:00Z', funcionario_nome: 'Admin Teste', canal: 'whatsapp', origem: 'conferencia' }

function abrir(orcamento = ORC, pessoa = ANA, ocorrencia = OC) {
  const chamadas = simularApi({
    'POST /ocorrencias/oc1/conferencias': () => [201, { conferencias: [ENVIO] }],
    'DELETE /ocorrencias/oc1/conferencias/ct1': () => [200, { conferencias: [] }],
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: [], reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, { reconhecimento: true, semelhanca_minima: 75, sugestoes: {}, pessoas_do_mercadinho: [], ocorrencia, pessoa, orcamento }],
    'GET /orcamentos/o1/produtos': () => [200, []],
    'PUT /orcamentos/o1/itens': (c) => [200, { ...orcamento, itens: c.itens.map((i) => ({ ...COCA, ...i })) }],
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  return chamadas
}

test('PDF tem produtos, valores iguais aos da tela, data e hora, e indica o que foi pago', async () => {
  const c = montarConferencia({ ocorrencia: OC, pessoa: ANA, itens: [{ ...COCA, quantidade_paga: 1 }, { ...PIPOCA, quantidade_paga: 1 }, AGUA], total: 15.7, pago: 6.6 })
  expect(c.itens.map((i) => i.situacao)).toEqual(['1 de 2 foi pago', 'Foi pago', 'Foi pago no caixa'])
  const { doc, arquivo } = await pdfConferencia(c)
  expect(arquivo).toBe('conferencia-7-2026-12-01.pdf')
  const texto = doc.output()
  for (const t of ['Coca-Cola 350ml', 'Pipoca Bacon', 'Agua', 'Meridian', quando(OC.data_hora).slice(0, 10), quando(OC.data_hora).slice(-5),
    '1 de 2 foi pago', 'Foi pago no caixa', 'Preço de venda', '6,00', 'Subtotal', '14,00', '1,70', 'Valor total', '15,70', 'Falta pagar', '9,10', 'extrato do seu', 'comprovante']) expect(texto).toContain(t)
  expect(texto).not.toContain('Se algo')
})

test('dívida quitada: todos os produtos saem como pagos', () => {
  const c = montarConferencia({ ocorrencia: OC, pessoa: ANA, itens: [COCA, PIPOCA], total: 18.7, pago: 18.7, quitado: true })
  expect(c.itens.map((i) => i.situacao)).toEqual(['Foi pago', 'Foi pago'])
})

test('mensagem: vai para o responsável quando há um, e nada pago não cita pagamento', () => {
  const c = montarConferencia({ ocorrencia: OC, pessoa: { ...ANA, responsavel_nome: 'Maria', responsavel_telefone: '5561977772222' }, itens: [COCA, AGUA] })
  expect(c.telefone).toBe('5561977772222')
  const m = mensagemConferencia(c)
  expect(m).toContain('Olá, Maria! Segue o relatório para sua conferência, sobre Ana.')
  // 27/12/2026: valor de venda em cada produto, e as linhas que fecham a conta do valor total
  expect(m.replace(/\u00a0/g, ' ')).toContain('• 2x Coca-Cola 350ml: R$ 6,00 cada = R$ 12,00\n• 1x Agua: R$ 3,00 (foi pago no caixa)\nSubtotal: R$ 9,00\nTaxa de serviço: R$ 1,20\nValor total: R$ 10,20.')
  expect(m).not.toContain('Falta pagar')
  expect(linksWhatsApp(null, 'oi').whatsapp_web_url).toBe('https://web.whatsapp.com/send?text=oi')
})

test('PC: abre o WhatsApp Web na conversa do cliente e baixa o PDF', async () => {
  const aba = { closed: false, location: { href: 'about:blank' }, document: { body: {} }, focus: vi.fn(), close: vi.fn() }
  vi.spyOn(window, 'open').mockReturnValue(aba)
  const chamadas = abrir()
  await userEvent.click(await screen.findByRole('button', { name: 'Baixar PDF' }))
  await waitFor(() => expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledTimes(1))
  expect(chamadas.some((c) => c.metodo === 'POST')).toBe(false) // só baixar não marca
  await userEvent.click(await screen.findByRole('button', { name: 'Enviar conferência pelo WhatsApp' }))
  expect(await screen.findByText(/WhatsApp Web aberto na conversa do cliente/)).toBeInTheDocument()
  expect(aba.location.href).toContain('https://web.whatsapp.com/send?phone=5561988881111&text=')
  expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledTimes(2)
  // marca o contato na pessoa, com Desfazer
  expect(await screen.findByTestId('marca-conferencia')).toHaveTextContent('Relatório enviado em')
  await userEvent.click(screen.getByRole('button', { name: 'Desfazer' }))
  await waitFor(() => expect(screen.queryByTestId('marca-conferencia')).toBeNull())
  expect(chamadas.some((c) => c.metodo === 'DELETE')).toBe(true)
})

test('celular: compartilha o PDF com o texto', async () => {
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Android Mobile')
  navigator.canShare = () => true
  navigator.share = vi.fn().mockResolvedValue()
  abrir()
  await userEvent.click(await screen.findByRole('button', { name: 'Enviar conferência pelo WhatsApp' }))
  await waitFor(() => expect(navigator.share).toHaveBeenCalled())
  const { files, text } = navigator.share.mock.calls[0][0]
  expect(files[0]).toMatchObject({ name: 'conferencia-7-2026-12-01.pdf', type: 'application/pdf' })
  expect(text).toContain('• 2x Coca-Cola 350ml')
})

test('orçamento em montagem: aparece só depois de lançar produto; sem telefone avisa', async () => {
  abrir({ ...ORC, situacao: 'aberto', itens: [COCA] }, { ...ANA, telefone: null }, { ...OC, situacao: 'aberta' })
  const area = await screen.findByTestId('enviar-conferencia')
  expect(area).toHaveTextContent('Sem telefone cadastrado')
  await userEvent.click(screen.getByRole('button', { name: 'Tirar um Coca-Cola 350ml' }))
  await userEvent.click(screen.getByRole('button', { name: 'Tirar um Coca-Cola 350ml' }))
  await waitFor(() => expect(screen.queryByTestId('enviar-conferencia')).toBeNull())
})

test('frase do extrato: valor, data e hora da ocorrência; com parte paga usa o que falta; quitada não pede', () => {
  const base = { ocorrencia: OC, pessoa: ANA, itens: [COCA, PIPOCA], total: 18.7 }
  const [dia, hora] = quando(OC.data_hora).split(' às ')
  const frase = (v) => `Peço que confira no extrato do seu cartão ou da sua conta se o valor de R$ ${v}, na compra realizada na data de ${dia}, às ${hora}, foi descontado. Se localizar, peço que envie o comprovante para a devida baixa no nosso sistema.`
  const limpa = (t) => t.replace(/\u00a0/g, ' ')
  const c = montarConferencia(base)
  expect(limpa(pedidoExtrato(c))).toBe(frase('18,70'))
  expect(limpa(mensagemConferencia(c)).endsWith(`Valor total: R$ 18,70.\n${frase('18,70')}`)).toBe(true)
  expect(limpa(pedidoExtrato(montarConferencia({ ...base, pago: 6.6 })))).toBe(frase('12,10'))
  expect(mensagemConferencia(montarConferencia({ ...base, pago: 18.7, quitado: true }))).not.toMatch(/extrato/)
})

test('celular: fechar o compartilhar sem enviar não marca o contato', async () => {
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Android Mobile')
  navigator.canShare = () => true
  navigator.share = vi.fn().mockRejectedValue(Object.assign(new Error('x'), { name: 'AbortError' }))
  const chamadas = abrir()
  await userEvent.click(await screen.findByRole('button', { name: 'Enviar conferência pelo WhatsApp' }))
  await waitFor(() => expect(navigator.share).toHaveBeenCalled())
  expect(await screen.findByRole('button', { name: 'Enviar conferência pelo WhatsApp' })).toBeEnabled()
  expect(chamadas.some((c) => c.metodo === 'POST')).toBe(false)
})
