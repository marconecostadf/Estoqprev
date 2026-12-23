import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'
import { esquecerAbaWhatsApp } from '../componentes/enviarSindico'

beforeEach(() => esquecerAbaWhatsApp())

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'sindicos', 'pessoas', 'ocorrencias'] }
const SINDICOS = [{ mercadinho_id: 'P', mercadinho_nome: 'Meridian', nome: 'Sr. João', telefone: '5561988887777', aguardando: 1 },
  { mercadinho_id: 'Q', mercadinho_nome: 'Lago', nome: '', telefone: '', aguardando: 0 }]
const ENVIO = { id: 'e1', pessoa_id: 'p1', pessoa_rotulo: 'Pessoa #3', pessoa_existe: true, pessoa_nome: '', pessoa_apartamento: '', pessoa_telefone: '',
  tem_foto: true, mercadinho_id: 'P', mercadinho_nome: 'Meridian', ocorrencia_numero: 7, data: '2026-12-01T17:30:00Z',
  funcionario_nome: 'Ana', sindico_nome: 'Sr. João', sindico_telefone: '5561988887777', situacao: 'aguardando', dias_aguardando: 2 }

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/sindicos', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('acompanhamento mostra data e hora do envio e a baixa "identificou" grava o nome', async () => {
  let envios = [ENVIO]
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /sindicos': () => [200, SINDICOS],
    'GET /sindicos/envios': () => [200, { envios, contagem: { aguardando: envios.length, respondido: 1 - envios.length } }],
    'GET /sindicos/envios/e1/foto': () => [200, {}],
    'POST /sindicos/envios/e1/baixa': (c) => {
      envios = []
      return [200, { envio: { ...ENVIO, situacao: 'respondido', resultado: 'identificado', identificado: { nome: c.nome } }, outros_envios_baixados: 0 }]
    },
  })
  renderizar('/sindicos', { logadoComo: U })
  const cartao = await screen.findByTestId('envio')
  expect(cartao).toHaveTextContent('Pessoa #3')
  expect(cartao).toHaveTextContent('Ocorrência #7')
  expect(cartao).toHaveTextContent(`Enviado em ${new Date(ENVIO.data).toLocaleString('pt-BR')} por Ana`)
  expect(cartao).toHaveTextContent('(61) 98888-7777')
  expect(within(cartao).getByRole('link', { name: 'WhatsApp de Sr. João' })).toHaveAttribute('href', 'https://wa.me/5561988887777')
  expect(within(cartao).getByRole('link', { name: 'Ligar para Sr. João' })).toHaveAttribute('href', 'tel:+5561988887777')
  expect(cartao).toHaveTextContent('esperando há 2 dias')
  expect(screen.getByRole('tab', { name: 'Aguardando resposta (1)' })).toBeInTheDocument()
  await userEvent.click(within(cartao).getByRole('button', { name: 'Dar baixa' }))
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar baixa' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Informe o nome que o síndico passou.')
  await userEvent.type(screen.getByLabelText('Nome'), 'Carlos Silva')
  await userEvent.type(screen.getByLabelText('Apartamento (opcional)'), 'B 302')
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar baixa' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Carlos Silva já aparece na ocorrência')
  const corpo = chamadas.find((c) => c.caminho === '/sindicos/envios/e1/baixa').corpo
  expect(corpo).toMatchObject({ resultado: 'identificado', nome: 'Carlos Silva', apartamento: 'B 302' })
  expect(await screen.findByText(/Nenhum envio esperando resposta/)).toBeInTheDocument()
})

test('baixa "não reconheceu" não pede nome', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /sindicos': () => [200, SINDICOS],
    'GET /sindicos/envios': () => [200, { envios: [ENVIO], contagem: { aguardando: 1, respondido: 0 } }],
    'GET /sindicos/envios/e1/foto': () => [200, {}],
    'POST /sindicos/envios/e1/baixa': () => [200, { envio: { ...ENVIO, situacao: 'respondido', resultado: 'nao_reconheceu' }, outros_envios_baixados: 0 }],
  })
  renderizar('/sindicos', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Dar baixa' }))
  await userEvent.click(screen.getByLabelText('Não reconheceu'))
  expect(screen.queryByLabelText('Nome')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar baixa' }))
  expect(await screen.findByRole('status')).toHaveTextContent('o síndico não reconheceu')
  expect(chamadas.find((c) => c.caminho === '/sindicos/envios/e1/baixa').corpo).toEqual({ resultado: 'nao_reconheceu', observacao: '' })
})

const WEB = 'https://web.whatsapp.com/send?phone=5561988887777&text=Ol%C3%A1'
const rotasReenvio = () => ({
  'GET /auth/eu': () => [200, U],
  'GET /sindicos': () => [200, SINDICOS],
  'GET /sindicos/envios': () => [200, { envios: [ENVIO], contagem: { aguardando: 1, respondido: 0 } }],
  'GET /sindicos/envios/e1/foto': () => [200, {}],
  'POST /sindicos/envios/e1/reenviar': () => [200, { envio: ENVIO, texto: 'Olá, Sr. João!', whatsapp_url: 'https://wa.me/5561988887777?text=Ol%C3%A1', whatsapp_web_url: WEB }],
})

test('reenviar no PC abre o WhatsApp Web na aba aberta na hora do clique', async () => {
  const aba = { closed: false, document: { body: {} }, location: { href: 'about:blank' }, focus: () => {} }
  const abrir = vi.spyOn(window, 'open').mockImplementation(() => aba)
  const clicar = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  global.URL.createObjectURL = vi.fn(() => 'blob:x')
  simularApi(rotasReenvio())
  renderizar('/sindicos', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Reenviar pelo WhatsApp' }))
  expect(await screen.findByText(/WhatsApp Web aberto na conversa do síndico/)).toBeInTheDocument()
  expect(abrir).toHaveBeenCalledTimes(1)
  expect(abrir.mock.calls[0]).toEqual(['', 'estoqprev_whatsapp'])  // aberta antes de falar com o servidor (senão o navegador bloqueia)
  expect(aba.location.href).toBe(WEB)
  expect(screen.getByRole('link', { name: 'Abrir o WhatsApp Web' })).toHaveAttribute('href', WEB)
  abrir.mockRestore(); clicar.mockRestore()
})

test('segundo envio reaproveita a aba do WhatsApp Web que o app já abriu', async () => {
  const aba = { closed: false, document: { body: {} }, location: { href: 'about:blank' }, focus: vi.fn() }
  const abrir = vi.spyOn(window, 'open').mockImplementation(() => aba)
  const clicar = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  global.URL.createObjectURL = vi.fn(() => 'blob:x')
  simularApi(rotasReenvio())
  renderizar('/sindicos', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Reenviar pelo WhatsApp' }))
  expect(await screen.findByText(/^WhatsApp Web aberto/)).toBeInTheDocument()
  aba.location.href = 'https://web.whatsapp.com/'  // a aba agora é o WhatsApp Web
  await userEvent.click(screen.getByRole('button', { name: 'Reenviar pelo WhatsApp' }))
  expect(await screen.findByText(/a mesma aba de antes/)).toBeInTheDocument()
  expect(abrir).toHaveBeenCalledTimes(1)  // não abriu outra aba
  expect(aba.location.href).toBe(WEB)
  expect(aba.focus).toHaveBeenCalled()
  expect(screen.getByRole('link', { name: 'Abrir o WhatsApp Web' })).toHaveAttribute('target', 'estoqprev_whatsapp')
  abrir.mockRestore(); clicar.mockRestore()
})

test('se o navegador bloquear a aba, mostra o botão Abrir o WhatsApp Web', async () => {
  const abrir = vi.spyOn(window, 'open').mockImplementation(() => null)
  const clicar = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  global.URL.createObjectURL = vi.fn(() => 'blob:x')
  simularApi(rotasReenvio())
  renderizar('/sindicos', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Reenviar pelo WhatsApp' }))
  expect(await screen.findByText(/O navegador bloqueou a abertura automática/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Abrir o WhatsApp Web' })).toHaveAttribute('href', WEB)
  abrir.mockRestore(); clicar.mockRestore()
})

test('histórico dos envios e excluir registro com confirmação', async () => {
  const COM = { ...ENVIO, reenvios: [{ data: '2026-12-02T12:00:00Z', funcionario_nome: 'Bruno', ocorrencia_numero: 7 }] }
  let envios = [COM]
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /sindicos': () => [200, SINDICOS],
    'GET /sindicos/envios': () => [200, { envios, contagem: { aguardando: envios.length, respondido: 0 } }],
    'GET /sindicos/envios/e1/foto': () => [200, {}],
    'DELETE /sindicos/envios/e1': () => { envios = []; return [200, { excluido: true }] },
  })
  renderizar('/sindicos', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: /Enviado 2 vezes/ }))
  const hist = screen.getByRole('list', { name: 'Histórico de envios' })
  expect(hist).toHaveTextContent('Ana · 1º envio (ocorrência #7)')
  expect(hist).toHaveTextContent('Bruno · reenvio 1')
  await userEvent.click(screen.getByRole('button', { name: 'Excluir registro' }))
  await userEvent.click(screen.getByRole('button', { name: 'Não' }))
  expect(chamadas.some((c) => c.metodo === 'DELETE')).toBe(false)
  await userEvent.click(screen.getByRole('button', { name: 'Excluir registro' }))
  await userEvent.click(screen.getByRole('button', { name: 'Sim, excluir' }))
  expect(await screen.findByText('Registro de envio de Pessoa #3 excluído.')).toBeInTheDocument()
  expect(chamadas.some((c) => c.metodo === 'DELETE' && c.caminho === '/sindicos/envios/e1')).toBe(true)
  expect(await screen.findByText(/Nenhum envio esperando resposta/)).toBeInTheDocument()
})

test('cadastro: um síndico por mercadinho, só nome e telefone', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /sindicos': () => [200, SINDICOS],
    'GET /sindicos/envios': () => [200, { envios: [], contagem: { aguardando: 0, respondido: 0 } }],
    'PUT /sindicos/Q': (c) => [200, { mercadinho_id: 'Q', mercadinho_nome: 'Lago', nome: c.nome, telefone: '5561977776666' }],
  })
  renderizar('/sindicos', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Cadastro (1 sem telefone)' }))
  expect(screen.getAllByRole('link', { name: /^Ligar para/ })).toHaveLength(1) // só o síndico que tem telefone salvo
  const form = screen.getByRole('form', { name: 'Síndico de Lago' })
  expect(within(screen.getByRole('form', { name: 'Síndico de Meridian' })).getByLabelText('Telefone (WhatsApp)')).toHaveValue('(61) 98888-7777')
  await userEvent.type(within(form).getByLabelText('Nome do síndico'), 'Dona Maria')
  await userEvent.type(within(form).getByLabelText('Telefone (WhatsApp)'), '61977776666')
  await userEvent.click(within(form).getByRole('button', { name: 'Salvar' }))
  expect(await within(form).findByRole('status')).toHaveTextContent('Salvo.')
  expect(chamadas.find((c) => c.caminho === '/sindicos/Q').corpo).toEqual({ nome: 'Dona Maria', telefone: '61977776666' })
  expect(within(form).getByLabelText('Telefone (WhatsApp)')).toHaveValue('(61) 97777-6666')
})
