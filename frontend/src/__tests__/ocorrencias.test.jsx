import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'
import { ADMIN, renderizar, simularApi } from './apoio'
import { esquecerAbaWhatsApp } from '../componentes/enviarSindico'

beforeEach(() => esquecerAbaWhatsApp())

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'ocorrencias'] }
const MERCS = [{ id: 'P', nome: 'Meridian' }, { id: 'Q', nome: 'Lago' }]
const OC = { id: 'oc1', numero: 7, situacao: 'aberta', mercadinho_id: 'P', mercadinho_nome: 'Meridian', data_hora: '2026-12-01T17:20:00Z',
  midias: [{ id: 'm1', tipo: 'foto', nome: 'a.jpg' }], rostos: [{ id: 'r1', vezes: 1, tem_recorte: true }], pessoa_id: null, orcamento_id: null }
const SUG = { id: 'p12', rotulo: 'Pessoa #12', nome: null, tem_foto: true, semelhanca: 92, saldo_pendente: 11, ocorrencias: 2 }
const BASE = { reconhecimento: true, semelhanca_minima: 75, sugestoes: {}, pessoas_do_mercadinho: [], pessoa: null, orcamento: null }
const ORC = { id: 'o1', situacao: 'aberto', itens: [], subtotal: 0, unidades: 0, pago: 0, total: 0, saldo: 0 }
const PRODUTOS = [{ produto_codigo: '2001', produto_nome: 'Pipoca Bacon', preco_venda: 5 }]

const arquivosGET = { 'GET /ocorrencias/oc1/rostos/r1': () => [200, {}], 'GET /pessoas/p12/midia/foto': () => [200, {}], 'GET /pessoas/p13/midia/foto': () => [200, {}] }

test('passo 1: solta várias fotos, tira uma e envia mercadinho, data e arquivos', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'POST /ocorrencias': () => [201, { ...BASE, ocorrencia: OC, sugestoes: { r1: [] } }],
    'GET /ocorrencias/oc1': () => [200, { ...BASE, ocorrencia: OC, sugestoes: { r1: [] } }],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?nova=1', { logadoComo: U })
  expect(await screen.findByRole('heading', { name: 'Nova ocorrência' })).toBeInTheDocument()
  expect(screen.getByText('O que aconteceu').closest('li')).toHaveAttribute('aria-current', 'step')
  await userEvent.click(screen.getByRole('button', { name: /Próximo/ }))
  expect(screen.getByRole('alert')).toHaveTextContent('Adicione pelo menos uma foto ou um vídeo.')
  const f1 = new File(['x'], 'a.jpg', { type: 'image/jpeg' })
  const f2 = new File(['y'], 'b.jpg', { type: 'image/jpeg' })
  await userEvent.upload(screen.getByLabelText('Fotos e vídeos'), [f1, f2])
  expect(screen.getAllByTestId('miniatura')).toHaveLength(2)
  await userEvent.click(screen.getByRole('button', { name: 'Tirar b.jpg' }))
  expect(screen.getAllByTestId('miniatura')).toHaveLength(1)
  await userEvent.selectOptions(screen.getByLabelText('Mercadinho'), 'Q')
  await userEvent.click(screen.getByRole('button', { name: /Próximo/ }))
  const post = chamadas.find((c) => c.metodo === 'POST' && c.caminho === '/ocorrencias')
  expect(post.corpo.mercadinho_id).toBe('Q')
  expect(post.corpo.data_hora).toMatch(/Z$/)
  expect(post.corpo.arquivos.name).toBe('a.jpg')
  expect(await screen.findByText(/Ninguém parecido neste mercadinho/)).toBeInTheDocument()
})

test('passo 2: sugere "Parece ser a Pessoa #12 (92%)"; "Não é" recusa e "É ela" vai para os produtos', async () => {
  let estado = { ...BASE, ocorrencia: OC, sugestoes: { r1: [SUG] } }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, estado],
    'POST /ocorrencias/oc1/recusar': () => { estado = { ...estado, sugestoes: { r1: [] } }; return [200, estado] },
    'POST /ocorrencias/oc1/pessoa': () => [200, { ...estado, ocorrencia: { ...OC, pessoa_id: 'p12' }, pessoa: SUG, orcamento: ORC }],
    'GET /orcamentos/o1/produtos': () => [200, PRODUTOS],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  const card = await screen.findByTestId('sugestao')
  expect(card).toHaveTextContent('Parece ser a Pessoa #12')
  expect(card).toHaveTextContent('92% parecida')
  expect(card).toHaveTextContent('deve R$ 11,00')
  await userEvent.click(within(card).getByRole('button', { name: 'Não é' }))
  expect(chamadas.find((c) => c.caminho === '/ocorrencias/oc1/recusar').corpo).toEqual({ pessoa_id: 'p12' })
  expect(await screen.findByRole('button', { name: 'É uma pessoa nova' })).toBeInTheDocument()

  estado = { ...estado, sugestoes: { r1: [SUG] } }
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  const outro = (await screen.findAllByTestId('sugestao')).at(-1)
  await userEvent.click(within(outro).getByRole('button', { name: 'É ela' }))
  expect(chamadas.find((c) => c.caminho === '/ocorrencias/oc1/pessoa').corpo).toEqual({ pessoa_id: 'p12', rosto_id: 'r1' })
  expect(await screen.findByRole('button', { name: 'Concluir ocorrência' })).toBeInTheDocument()
})

test('passo 3: produtos e concluir manda para a Cobrança', async () => {
  let orc = ORC
  const aberta = () => ({ ...BASE, ocorrencia: { ...OC, pessoa_id: 'p13', orcamento_id: 'o1', pessoa_criada_id: 'p13' }, pessoa: { id: 'p13', rotulo: 'Pessoa #13', tem_foto: true }, orcamento: orc })
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, aberta()],
    'GET /orcamentos/o1/produtos': () => [200, PRODUTOS],
    'PUT /orcamentos/o1/itens': () => { orc = { ...orc, itens: [{ produto_codigo: '2001', produto_nome: 'Pipoca Bacon', quantidade: 1, preco_venda: 5, origem: 'manual' }], unidades: 1, subtotal: 5 }; return [200, orc] },
    'POST /ocorrencias/oc1/concluir': () => [200, { ...aberta(), ocorrencia: { ...aberta().ocorrencia, situacao: 'concluida', total: 5.5 }, orcamento: { ...orc, situacao: 'pendente' } }],
    'GET /ocorrencias/oc1/midias/m1': () => [200, {}],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  expect(await screen.findByText('Pessoa #13')).toBeInTheDocument()
  await userEvent.click(await screen.findByRole('button', { name: 'Adicionar Pipoca Bacon' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Concluir ocorrência' }))
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar: vai para a Cobrança' }))
  expect(await screen.findByRole('status')).toHaveTextContent('R$ 5,50 foi para a Cobrança de Pessoa #13')
  expect(chamadas.some((c) => c.caminho === '/ocorrencias/oc1/concluir')).toBe(true)
  expect(screen.getByRole('link', { name: 'Pessoa #13' })).toHaveAttribute('href', '/pessoas?id=p13')
})

test('início: botão Nova ocorrência no cartão Câmeras e lista de ocorrências', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /dashboard': () => [200, { cameras: { endereco: '', ocorrencias_abertas: 2 } }],
    'GET /ocorrencias': () => [200, { ocorrencias: [{ id: 'oc1', numero: 7, data_hora: OC.data_hora, situacao: 'concluida', mercadinho_nome: 'Meridian', pessoa_rotulo: 'Pessoa #12', fotos: 2, videos: 1, total: 11 }], mercadinhos: MERCS, reconhecimento: true }],
  })
  renderizar('/', { logadoComo: U })
  const card = await screen.findByTestId('card-cameras')
  expect(within(card).getByRole('link', { name: 'Nova ocorrência' })).toHaveAttribute('href', '/ocorrencias?nova=1')
  expect(within(card).getByRole('link', { name: '2 ocorrências em andamento' })).toBeInTheDocument()
  await userEvent.click(within(card).getByRole('link', { name: '2 ocorrências em andamento' }))
  const linha = await screen.findByTestId('ocorrencia')
  expect(linha).toHaveTextContent('#7')
  expect(linha).toHaveTextContent('Pessoa #12 · 2 fotos · 1 vídeo · R$ 11,00')
  expect(linha).toHaveTextContent('Concluída')
})

test('troca a data e a hora de uma ocorrência concluída e mostra o histórico', async () => {
  const CONC = { ...OC, situacao: 'concluida', pessoa_id: 'p12', total: 11 }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, { ...BASE, ocorrencia: CONC, pessoa: SUG }],
    'PUT /ocorrencias/oc1/data-hora': () => [200, { ...BASE, pessoa: SUG, ocorrencia: { ...CONC, data_hora: '2026-11-30T12:05:00Z',
      trocas_data_hora: [{ de: CONC.data_hora, para: '2026-11-30T12:05:00Z', por_nome: 'Ana', em: '2026-12-02T10:00:00Z' }] } }],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Trocar data e hora' }))
  const campo = screen.getByLabelText('Data e hora do fato')
  await userEvent.clear(campo)
  await userEvent.type(campo, '2026-11-30T09:05')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar' }))
  const put = chamadas.find((c) => c.metodo === 'PUT')
  expect(put.caminho).toBe('/ocorrencias/oc1/data-hora')
  expect(new Date(put.corpo.data_hora).getTime()).toBe(new Date('2026-11-30T09:05').getTime())
  expect(await screen.findByText('Data e hora trocadas.')).toBeInTheDocument()
  expect(screen.getByText('Data trocada 1 vez')).toBeInTheDocument()
  expect(screen.getByText(/Ana trocou de/)).toBeInTheDocument()
})

test('ocorrência concluída de pessoa sem nome: envia a foto ao síndico ligada à ocorrência', async () => {
  const aba = { closed: false, document: { body: {} }, location: { href: 'about:blank' }, focus: () => {} }
  const abrir = vi.spyOn(window, 'open').mockImplementation(() => aba)
  const clicar = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  global.URL.createObjectURL = vi.fn(() => 'blob:x')
  const CONC = { ...OC, situacao: 'concluida', pessoa_id: 'p12', total: 11 }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, { ...BASE, ocorrencia: CONC, pessoa: { ...SUG, mercadinho_nome: 'Meridian' } }],
    'POST /pessoas/p12/envios-sindico': () => [201, { envio: {}, reenvio: true, vezes: 3, texto: 'Olá, Sr. João!', whatsapp_url: 'https://wa.me/5561988887777?text=x', whatsapp_web_url: 'https://web.whatsapp.com/send?phone=5561988887777&text=x' }],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Enviar foto ao síndico' }))
  expect(await screen.findByText(/WhatsApp Web aberto na conversa do síndico/)).toBeInTheDocument()
  expect(chamadas.find((c) => c.caminho === '/pessoas/p12/envios-sindico').corpo).toEqual({ canal: 'whatsapp_pc', ocorrencia_id: 'oc1' })
  expect(aba.location.href).toBe('https://web.whatsapp.com/send?phone=5561988887777&text=x')
  expect(screen.getByText(/Já estava registrado: este é o 3º envio/)).toBeInTheDocument()  // não bloqueia: segue e registra
  abrir.mockRestore(); clicar.mockRestore()
})
