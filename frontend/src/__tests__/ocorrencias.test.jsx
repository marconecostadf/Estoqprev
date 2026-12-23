import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'
import { ADMIN, renderizar, simularApi } from './apoio'
import { contasOrcamento } from '../orcamento'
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

const MEU_DIA = { id: 'pd1', mercadinho_id: 'Q', mercadinho_nome: 'Lago', dia: '2026-12-01', situacao: 'em_andamento', inicio: '2026-12-03T11:00:00Z', minutos_trabalhados: 95, eventos: [] }

test('passo 1: a ocorrência é do dia pego; solta várias fotos, tira uma e envia mercadinho, data e arquivos', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pesquisa/meu-dia': () => [200, MEU_DIA],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'POST /ocorrencias': () => [201, { ...BASE, ocorrencia: OC, sugestoes: { r1: [] } }],
    'GET /ocorrencias/oc1': () => [200, { ...BASE, ocorrencia: OC, sugestoes: { r1: [] } }],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?nova=1', { logadoComo: U })
  expect(await screen.findByRole('heading', { name: 'Nova ocorrência' })).toBeInTheDocument()
  expect(screen.getByText('O que aconteceu').closest('li')).toHaveAttribute('aria-current', 'step')
  expect(screen.getByTestId('dia-da-ocorrencia')).toHaveTextContent('Lago · dia 01/12/2026')
  expect(screen.queryByLabelText('Mercadinho')).toBeNull()  // mercadinho e data vêm do dia pego
  await userEvent.type(screen.getByLabelText('Hora do fato'), '14:20')
  await userEvent.click(screen.getByRole('button', { name: /Próximo/ }))
  expect(screen.getByRole('alert')).toHaveTextContent('Adicione pelo menos uma foto ou um vídeo.')
  const f1 = new File(['x'], 'a.jpg', { type: 'image/jpeg' })
  const f2 = new File(['y'], 'b.jpg', { type: 'image/jpeg' })
  await userEvent.upload(screen.getByLabelText('Fotos e vídeos'), [f1, f2])
  expect(screen.getAllByTestId('miniatura')).toHaveLength(2)
  await userEvent.click(screen.getByRole('button', { name: 'Tirar b.jpg' }))
  expect(screen.getAllByTestId('miniatura')).toHaveLength(1)
  await userEvent.click(screen.getByRole('button', { name: /Próximo/ }))
  const post = chamadas.find((c) => c.metodo === 'POST' && c.caminho === '/ocorrencias')
  expect(post.corpo.mercadinho_id).toBe('Q')
  expect(post.corpo.data_hora).toBe(new Date('2026-12-01T14:20').toISOString())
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

test('Nova ocorrência sem dia pego (ou em pausa) manda pegar um dia na agenda', async () => {
  let meu = null
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pesquisa/meu-dia': () => [200, meu],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
  })
  const { unmount } = renderizar('/ocorrencias?nova=1', { logadoComo: U })
  expect(await screen.findByTestId('sem-dia')).toHaveTextContent('pegue antes um dia na agenda')
  expect(screen.queryByLabelText('Fotos e vídeos')).toBeNull()
  unmount()
  meu = { ...MEU_DIA, situacao: 'almoco' }
  renderizar('/ocorrencias?nova=1', { logadoComo: U })
  expect(await screen.findByTestId('sem-dia')).toHaveTextContent('Você está no almoço')
})

test('lista de ocorrências abaixo da agenda', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pesquisa/agenda': () => [200, { mes: '2026-12', hoje: '2026-12-04', mercadinhos: MERCS, dias: {}, meu_dia: null, admin: false }],
    'GET /ocorrencias': () => [200, { ocorrencias: [{ id: 'oc1', numero: 7, data_hora: OC.data_hora, situacao: 'concluida', mercadinho_nome: 'Meridian', pessoa_rotulo: 'Pessoa #12', fotos: 2, videos: 1, total: 11 }], mercadinhos: MERCS, reconhecimento: true }],
  })
  renderizar('/ocorrencias', { logadoComo: U })
  expect(await screen.findByTestId('agenda')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Nova ocorrência' })).toBeNull()  // só com um dia pego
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

// ---------- orçamento da ocorrência (03/12/2026) ----------

const PROD2 = [{ produto_codigo: '1001', produto_nome: 'Coca', preco_venda: 6, preco_cobrado: 6.6 }, { ...PRODUTOS[0], preco_cobrado: 5.5 }]
const comNomes = (itens) => itens.map((i) => ({ ...i, origem: 'manual', produto_nome: PROD2.find((p) => p.produto_codigo === i.produto_codigo).produto_nome, preco_venda: PROD2.find((p) => p.produto_codigo === i.produto_codigo).preco_venda, preco_cobrado: i.tipo === 'pago' ? PROD2.find((p) => p.produto_codigo === i.produto_codigo).preco_venda : PROD2.find((p) => p.produto_codigo === i.produto_codigo).preco_cobrado }))

test('passo 3: preço já com o acréscimo; o produto pago no caixa é arrastado para a caixa e desconta pelo preço normal', async () => {
  let orc = ORC
  const aberta = () => ({ ...BASE, ocorrencia: { ...OC, pessoa_id: 'p13', orcamento_id: 'o1' }, pessoa: { id: 'p13', rotulo: 'Pessoa #13', tem_foto: true }, orcamento: orc })
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, aberta()],
    'GET /orcamentos/o1/produtos': () => [200, PROD2],
    'PUT /orcamentos/o1/itens': (c) => { orc = { ...orc, itens: comNomes(c.itens) }; return [200, orc] },
    ...arquivosGET,
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  expect(await screen.findByText('Orçamento')).toBeInTheDocument()
  expect(await screen.findByText('R$ 6,00')).toBeInTheDocument() // valor real na lista de produtos
  await userEvent.click(await screen.findByRole('button', { name: 'Adicionar Coca' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Mais um Coca' }))
  const caixaPago = screen.getByTestId('caixa-pago')
  expect(within(caixaPago).queryByRole('combobox')).not.toBeInTheDocument() // 14/12: sem campo de escolha dentro da caixa
  expect(within(caixaPago).queryByRole('textbox')).not.toBeInTheDocument()
  const pipoca = screen.getAllByTestId('produto-orcamento').find((li) => li.textContent.includes('Pipoca Bacon'))
  const dados = {}
  const dataTransfer = { setData: (t, v) => { dados[t] = v }, getData: (t) => dados[t], effectAllowed: '' }
  fireEvent.dragStart(pipoca, { dataTransfer })
  fireEvent.dragOver(caixaPago, { dataTransfer })
  fireEvent.drop(caixaPago, { dataTransfer })
  await waitFor(() => expect(within(screen.getByTestId('caixa-pago')).getByTestId('item-pago')).toBeInTheDocument())
  expect(chamadas.filter((c) => c.metodo === 'PUT').at(-1).corpo.itens).toEqual([
    { produto_codigo: '1001', quantidade: 2, tipo: 'retirado' }, { produto_codigo: '2001', quantidade: 1, tipo: 'pago' }])
  expect(within(screen.getByTestId('caixa-pago')).getByTestId('item-pago')).toHaveTextContent('Pipoca Bacon')
  const resumo = screen.getByTestId('resumo-orcamento')
  expect(resumo).toHaveTextContent('LevouR$ 12,00')
  expect(resumo).toHaveTextContent('Pagou no caixa−R$ 5,00')
  // 23/12: produto pelo valor real × quantidade; no fim Subtotal + Taxa de serviço = Valor total (o mesmo cobrado)
  expect(resumo).toHaveTextContent('Subtotal (2 un)R$ 7,00Taxa de serviçoR$ 1,20Valor totalR$ 8,20')
  expect(screen.getByTestId('item-orcamento')).toHaveTextContent('R$ 12,00')
  expect(screen.getByTestId('item-orcamento')).not.toHaveTextContent('13,20')
  expect(screen.getByTestId('caixa-orcamento').closest('.orcamento')).not.toHaveTextContent(/acréscimo/i)
  await userEvent.click(screen.getByRole('button', { name: 'Excluir Pipoca Bacon pago' }))
  expect(chamadas.filter((c) => c.metodo === 'PUT').at(-1).corpo.itens).toEqual([{ produto_codigo: '1001', quantidade: 2, tipo: 'retirado' }])
  // celular (não arrasta): botão "Pagou" no produto da lista
  await userEvent.click(screen.getByRole('button', { name: 'Pagou no caixa Pipoca Bacon' }))
  expect(chamadas.filter((c) => c.metodo === 'PUT').at(-1).corpo.itens).toEqual([
    { produto_codigo: '1001', quantidade: 2, tipo: 'retirado' }, { produto_codigo: '2001', quantidade: 1, tipo: 'pago' }])
  await userEvent.click(screen.getByRole('button', { name: 'Excluir Pipoca Bacon pago' }))
  expect(chamadas.filter((c) => c.metodo === 'PUT').at(-1).corpo.itens).toEqual([{ produto_codigo: '1001', quantidade: 2, tipo: 'retirado' }])
})

test('contas do orçamento: total é o cobrado, e o desconto do caixa nunca deixa o subtotal negativo', () => {
  const agua = { quantidade: 3, preco_venda: 3.99, preco_cobrado: 4.39 }
  expect(contasOrcamento([agua])).toEqual({ valorLevou: 11.97, abatido: 0, subtotal: 11.97, taxa: 1.2, total: 13.17 })
  const pago = { tipo: 'pago', quantidade: 1, preco_venda: 20, preco_cobrado: 20 }
  expect(contasOrcamento([agua, pago])).toMatchObject({ subtotal: 0, taxa: 0, total: 0 })
})

test('concluída: alterar orçamento (excluir item) com motivo, e o histórico aparece', async () => {
  const PEND = { id: 'o1', situacao: 'pendente', percentual_acrescimo: 10, pago: 5, itens: comNomes([{ produto_codigo: '1001', quantidade: 2 }, { produto_codigo: '2001', quantidade: 1 }]),
    subtotal: 17, acrescimo: 1.7, total: 18.7, saldo: 13.7, valor_abatido: 0, alteracoes: [] }
  const conc = { ...BASE, ocorrencia: { ...OC, situacao: 'concluida', pessoa_id: 'p13', orcamento_id: 'o1', total: 18.7 }, pessoa: { id: 'p13', rotulo: 'Pessoa #13', tem_foto: true }, orcamento: PEND }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, conc],
    'GET /orcamentos/o1/produtos': () => [200, PROD2],
    'PUT /orcamentos/o1/itens': (c) => [200, { ...PEND, itens: comNomes(c.itens), subtotal: 12, acrescimo: 1.2, total: 13.2, saldo: 8.2,
      alteracoes: [{ em: '2026-12-03T10:00:00Z', por_nome: 'Admin', motivo: c.motivo, antes: { total: 18.7 }, depois: { total: 13.2 } }] }],
    'GET /ocorrencias/oc1/midias/m1': () => [200, {}],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  const doc = await screen.findByTestId('orcamento-concluido')
  expect(doc).toHaveTextContent('Falta pagar')
  expect(doc).toHaveTextContent('Valor total')
  expect(doc).toHaveTextContent('R$ 18,70')
  expect(within(doc).getByTestId('subtotal-orcamento')).toHaveTextContent('R$ 17,00')
  expect(within(doc).getByTestId('taxa-servico')).toHaveTextContent('R$ 1,70')
  expect(within(doc).getByTestId('total-orcamento')).toHaveTextContent('R$ 18,70')
  expect(within(doc).getAllByTestId('item-levou')[0]).toHaveTextContent('(R$ 6,00 cada)')
  expect(doc).not.toHaveTextContent(/acréscimo/i) // o percentual já está no preço; nada de "Acréscimo (10%)" na tela
  await userEvent.click(within(doc).getByRole('button', { name: 'Alterar orçamento' }))
  expect(screen.getByRole('button', { name: 'Salvar alterações' })).toBeDisabled()
  await userEvent.click(await screen.findByRole('button', { name: 'Excluir Pipoca Bacon' }))
  expect(chamadas.some((c) => c.metodo === 'PUT')).toBe(false) // rascunho: só grava ao salvar
  expect(screen.getByTestId('resumo-orcamento')).toHaveTextContent('Subtotal (2 un)R$ 12,00Taxa de serviçoR$ 1,20Valor totalR$ 13,20')
  await userEvent.type(screen.getByLabelText('Motivo da alteração (opcional)'), 'pipoca devolvida')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar alterações' }))
  const put = chamadas.find((c) => c.metodo === 'PUT')
  expect(put.corpo).toEqual({ motivo: 'pipoca devolvida', itens: [{ produto_codigo: '1001', quantidade: 2, tipo: 'retirado' }] })
  expect(await screen.findByText(/Orçamento alterado\. A Cobrança/)).toBeInTheDocument()
  expect(screen.getByText('Orçamento alterado 1 vez')).toBeInTheDocument()
  expect(screen.getByText(/mudou o total de R\$ 18,70 para R\$ 13,20 \(pipoca devolvida\)/)).toBeInTheDocument()
})

test('alterar orçamento: troca a foto da pessoa na hora', async () => {
  const PEND = { id: 'o1', situacao: 'pendente', percentual_acrescimo: 0, pago: 0, itens: comNomes([{ produto_codigo: '1001', quantidade: 2 }]),
    subtotal: 13.2, acrescimo: 0, total: 13.2, saldo: 13.2, valor_abatido: 0, alteracoes: [] }
  const conc = { ...BASE, ocorrencia: { ...OC, situacao: 'concluida', pessoa_id: 'p13', orcamento_id: 'o1', total: 13.2 }, pessoa: { id: 'p13', rotulo: 'Pessoa #13', tem_foto: true }, orcamento: PEND }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, conc],
    'GET /orcamentos/o1/produtos': () => [200, PROD2],
    'PUT /pessoas/p13/midia/foto': () => [200, { id: 'p13', tem_foto: true }],
    'GET /ocorrencias/oc1/midias/m1': () => [200, {}],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  const doc = await screen.findByTestId('orcamento-concluido')
  expect(screen.queryByLabelText('Trocar a foto')).not.toBeInTheDocument() // só aparece em Alterar orçamento
  await userEvent.click(within(doc).getByRole('button', { name: 'Alterar orçamento' }))
  const area = screen.getByTestId('orcamento-foto')
  expect(within(area).getByAltText('Foto da pessoa')).toBeInTheDocument()
  await userEvent.upload(screen.getByLabelText('Trocar a foto'), new File(['x'], 'nova.jpg', { type: 'image/jpeg' }))
  expect(await screen.findByText('Foto trocada.')).toBeInTheDocument()
  const put = chamadas.find((c) => c.metodo === 'PUT' && c.caminho === '/pessoas/p13/midia/foto')
  expect(put).toBeTruthy()
  expect(chamadas.some((c) => c.metodo === 'PUT' && c.caminho?.startsWith('/orcamentos'))).toBe(false) // o orçamento não muda
})

test('dados da pessoa: responsável maior (menor de idade na foto) e observação', async () => {
  const P = { id: 'p13', rotulo: 'Pessoa #13', tem_foto: true, nome: null }
  const conc = { ...BASE, ocorrencia: { ...OC, situacao: 'concluida', pessoa_id: 'p13', total: 5.5 }, pessoa: P, orcamento: null }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, conc],
    'PUT /ocorrencias/oc1/pessoa-dados': (c) => [200, { ...conc, pessoa: { ...P, ...c, responsavel_telefone: '5561988881111' } }],
    'POST /pessoas/p13/contatos': (c) => [201, { marcado: true, contatos: [{ id: 'k1', canal: c.canal, data: '2026-12-23T20:00:00Z', funcionario_nome: 'Ana' }] }],
    'GET /ocorrencias/oc1/midias/m1': () => [200, {}],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Editar dados da pessoa' }))
  expect(screen.queryByLabelText('Nome do responsável')).not.toBeInTheDocument()
  await userEvent.click(screen.getByLabelText(/Quem responde pela dívida é outra pessoa/))
  await userEvent.type(screen.getByLabelText('Nome do responsável'), 'Maria Souza')
  await userEvent.type(screen.getByLabelText('Telefone do responsável'), '61988881111')
  await userEvent.type(screen.getByLabelText('Parentesco'), 'mãe')
  await userEvent.type(screen.getByLabelText('Observação'), 'menor de idade')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar dados' }))
  const put = chamadas.find((c) => c.caminho === '/ocorrencias/oc1/pessoa-dados').corpo
  expect(put).toMatchObject({ responsavel_nome: 'Maria Souza', responsavel_telefone: '(61) 98888-1111', responsavel_parentesco: 'mãe', observacao: 'menor de idade', nome: '' })
  const dados = await screen.findByTestId('dados-pessoa')
  expect(dados).toHaveTextContent('Maria Souza (mãe) · tel. (61) 98888-1111')
  expect(within(dados).getByRole('link', { name: 'WhatsApp de Maria Souza' })).toHaveAttribute('href', 'https://wa.me/5561988881111')
  expect(within(dados).getByRole('link', { name: 'Ligar para Maria Souza' })).toHaveAttribute('href', 'tel:+5561988881111')
  await userEvent.click(within(dados).getByRole('link', { name: 'Ligar para Maria Souza' }))
  expect(await within(dados).findByTestId('marca-contato')).toHaveTextContent('Entrado em contato em')
  expect(dados).toHaveTextContent('a cobrança vai para o responsável')
})

test('lista: filtro por situação e quanto falta pagar', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { mercadinhos: MERCS, reconhecimento: true, ocorrencias: [
      { id: 'a', numero: 1, data_hora: OC.data_hora, situacao: 'concluida', mercadinho_nome: 'Meridian', pessoa_rotulo: 'Pessoa #1', fotos: 1, videos: 0, total: 11, saldo: 6, orcamento_situacao: 'pendente', enviado_sindico: true },
      { id: 'b', numero: 2, data_hora: OC.data_hora, situacao: 'concluida', mercadinho_nome: 'Meridian', pessoa_rotulo: 'Pessoa #2', fotos: 1, videos: 0, total: 5, saldo: 0, orcamento_situacao: 'pago' },
      { id: 'c', numero: 3, data_hora: OC.data_hora, situacao: 'aberta', mercadinho_nome: 'Meridian', pessoa_rotulo: null, fotos: 1, videos: 0, total: null }] }],
  })
  renderizar('/ocorrencias', { logadoComo: U })
  const linhas = await screen.findAllByTestId('ocorrencia')
  expect(linhas).toHaveLength(3)
  expect(linhas[0]).toHaveTextContent('Falta R$ 6,00')
  expect(linhas[0]).toHaveTextContent('Enviado')
  expect(linhas[1]).toHaveTextContent('Pago')
  expect(linhas[1]).not.toHaveTextContent('Enviado')
  await userEvent.click(screen.getByRole('button', { name: 'Em andamento' }))
  expect(screen.getAllByTestId('ocorrencia')).toHaveLength(1)
  await userEvent.click(screen.getByRole('button', { name: 'Concluídas' }))
  expect(screen.getAllByTestId('ocorrencia')).toHaveLength(2)
})

test('saiu da tela no passo 1: ao voltar, hora, observação e fotos estão como deixou; Limpar rascunho apaga', async () => {
  const rotas = {
    'GET /auth/eu': () => [200, U],
    'GET /pesquisa/meu-dia': () => [200, MEU_DIA],
    'GET /pesquisa/agenda': () => [200, { mes: '2026-12', hoje: '2026-12-04', mercadinhos: MERCS, dias: {}, meu_dia: null, admin: false }],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
  }
  simularApi(rotas)
  const { unmount } = renderizar('/ocorrencias?nova=1', { logadoComo: U })
  await userEvent.type(await screen.findByLabelText('Hora do fato'), '14:20')
  await userEvent.type(screen.getByLabelText('Observação (opcional)'), 'boné vermelho')
  await userEvent.upload(screen.getByLabelText('Fotos e vídeos'), [new File(['x'], 'a.jpg', { type: 'image/jpeg' })])
  expect(screen.queryByTestId('rascunho-restaurado')).toBeNull()
  unmount() // foi para outra tela
  renderizar('/ocorrencias', { logadoComo: U })
  expect(await screen.findByRole('heading', { name: 'Nova ocorrência' })).toBeInTheDocument()
  expect(await screen.findByTestId('rascunho-restaurado')).toHaveTextContent('Voltou como você deixou.')
  expect(screen.getByLabelText('Hora do fato')).toHaveValue('14:20')
  expect(screen.getByLabelText('Observação (opcional)')).toHaveValue('boné vermelho')
  expect(screen.getAllByTestId('miniatura')).toHaveLength(1)
  await userEvent.click(screen.getByRole('button', { name: 'Limpar rascunho' }))
  expect(screen.getByLabelText('Hora do fato')).toHaveValue('')
  expect(screen.queryAllByTestId('miniatura')).toHaveLength(0)
})

test('saiu da tela com a ocorrência em andamento: volta nela; "← Agenda e ocorrências" esquece', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pesquisa/agenda': () => [200, { mes: '2026-12', hoje: '2026-12-04', mercadinhos: MERCS, dias: {}, meu_dia: null, admin: false }],
    'GET /pesquisa/meu-dia': () => [200, null],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, { ...BASE, ocorrencia: OC, sugestoes: { r1: [] } }],
    ...arquivosGET,
  })
  const { unmount } = renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  expect(await screen.findByRole('heading', { name: 'Ocorrência #7' })).toBeInTheDocument()
  unmount()
  const r2 = renderizar('/ocorrencias', { logadoComo: U })
  expect(await screen.findByRole('heading', { name: 'Ocorrência #7' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: '← Agenda e ocorrências' }))
  expect(await screen.findByRole('heading', { name: 'Pesquisa nas câmeras e ocorrências' })).toBeInTheDocument()
  r2.unmount()
  renderizar('/ocorrencias', { logadoComo: U })
  expect(await screen.findByRole('heading', { name: 'Pesquisa nas câmeras e ocorrências' })).toBeInTheDocument()
})

test('concluída: tocar no produto abre janela para marcar como pago (total ou parcial) e abate do total', async () => {
  const itens = [{ produto_codigo: '1001', produto_nome: 'Coca Lata', quantidade: 1, preco_venda: 6, preco_cobrado: 6.6 },
    { produto_codigo: '2001', produto_nome: 'Pipoca Bacon', quantidade: 3, preco_venda: 5, preco_cobrado: 5.5 }]
  const PEND = { id: 'o1', situacao: 'pendente', percentual_acrescimo: 10, pago: 0, itens, total: 23.1, saldo: 23.1, valor_abatido: 0, alteracoes: [] }
  const conc = { ...BASE, ocorrencia: { ...OC, situacao: 'concluida', pessoa_id: 'p13', orcamento_id: 'o1', total: 23.1 }, pessoa: { id: 'p13', rotulo: 'Pessoa #13', tem_foto: true }, orcamento: PEND }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, conc],
    'POST /cobranca/orcamentos/o1/itens/pagamento': (c) => [201, { ...PEND, pago: 11, saldo: 12.1,
      itens: itens.map((i) => (i.produto_codigo === c.produto_codigo ? { ...i, quantidade_paga: c.quantidade } : i)) }],
    'GET /ocorrencias/oc1/midias/m1': () => [200, {}],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  const doc = await screen.findByTestId('orcamento-concluido')
  // produto com 1 unidade: a quantidade já vem 1
  await userEvent.click(within(doc).getByRole('button', { name: 'Coca Lata' }))
  let janela = screen.getByRole('dialog', { name: 'Marcar como pago' })
  expect(within(janela).getByLabelText('Quantidade paga')).toHaveValue('1')
  expect(within(janela).getByTestId('valor-abater')).toHaveTextContent('R$ 6,60')
  await userEvent.click(within(janela).getByRole('button', { name: 'Cancelar' }))
  expect(screen.queryByRole('dialog')).toBeNull()
  // produto com 3: vem zerada; preenche 2 e marca parcial
  await userEvent.click(within(doc).getByRole('button', { name: 'Pipoca Bacon' }))
  janela = screen.getByRole('dialog', { name: 'Marcar como pago' })
  const campo = within(janela).getByLabelText('Quantidade paga')
  expect(campo).toHaveValue('0')
  expect(within(janela).getByRole('button', { name: 'Pago parcial' })).toBeDisabled()
  await userEvent.click(within(janela).getByRole('button', { name: 'Mais' }))
  await userEvent.click(within(janela).getByRole('button', { name: 'Mais' }))
  expect(within(janela).getByTestId('valor-abater')).toHaveTextContent('R$ 11,00')
  await userEvent.selectOptions(within(janela).getByLabelText('Forma'), 'pix')
  await userEvent.click(within(janela).getByRole('button', { name: 'Pago parcial' }))
  const post = chamadas.find((c) => c.metodo === 'POST')
  expect(post.corpo).toEqual({ produto_codigo: '2001', quantidade: 2, forma: 'pix' })
  expect(await screen.findByText(/2x Pipoca Bacon pago \(parcial\): R\$ 11,00 abatido do total/)).toBeInTheDocument()
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(within(doc).getByText('2 de 3 pago')).toBeInTheDocument()
  expect(within(doc).getByText('Já pago').closest('tr')).toHaveTextContent('R$ 11,00')
  expect(doc).toHaveTextContent('Falta pagarR$ 12,10')
})

test('foto gravada na ocorrência abre ampliada, com zoom, troca de foto e fecha', async () => {
  const conc = { ...BASE, ocorrencia: { ...OC, situacao: 'concluida', pessoa_id: 'p13', total: 5.5,
    midias: [{ id: 'm1', tipo: 'foto', nome: 'a.jpg' }, { id: 'v1', tipo: 'video', nome: 'v.mp4' }, { id: 'm2', tipo: 'foto', nome: 'b.jpg' }] },
    pessoa: { id: 'p13', rotulo: 'Pessoa #13', tem_foto: true }, orcamento: null }
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, conc],
    'GET /ocorrencias/oc1/midias/m1': () => [200, {}],
    'GET /ocorrencias/oc1/midias/m2': () => [200, {}],
    'GET /ocorrencias/oc1/midias/v1': () => [200, {}],
    ...arquivosGET,
  })
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Ampliar b.jpg' }))
  expect(screen.queryByRole('button', { name: 'Ampliar v.mp4' })).toBeNull() // vídeo não amplia
  const janela = screen.getByRole('dialog', { name: 'Foto ampliada: b.jpg' })
  expect(within(janela).getByText(/2 de 2/)).toBeInTheDocument()
  expect(within(janela).getByTestId('zoom')).toHaveTextContent('100%')
  expect(within(janela).getByRole('button', { name: 'Diminuir zoom' })).toBeDisabled()
  await userEvent.click(within(janela).getByRole('button', { name: 'Aumentar zoom' }))
  expect(within(janela).getByTestId('zoom')).toHaveTextContent('150%')
  expect(await within(janela).findByAltText('b.jpg')).toHaveStyle({ transform: 'scale(1.5) translate(0px, 0px)' })
  await userEvent.click(within(janela).getByRole('button', { name: 'Tamanho original' }))
  expect(within(janela).getByTestId('zoom')).toHaveTextContent('100%')
  await userEvent.click(within(janela).getByRole('button', { name: 'Foto anterior' }))
  expect(screen.getByRole('dialog', { name: 'Foto ampliada: a.jpg' })).toHaveTextContent('1 de 2')
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('produtos: o + muda a quantidade na hora, sem esperar o servidor, e grava só a quantidade final', async () => {
  let orc = { ...ORC, itens: [{ produto_codigo: '1001', produto_nome: 'Coca', quantidade: 1, preco_venda: 6, preco_cobrado: 6.6, origem: 'manual', tipo: 'retirado' }] }
  const aberta = () => ({ ...BASE, ocorrencia: { ...OC, pessoa_id: 'p13', orcamento_id: 'o1' }, pessoa: { id: 'p13', rotulo: 'Pessoa #13', tem_foto: true }, orcamento: orc })
  let soltar = []
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, aberta()],
    'GET /orcamentos/o1/produtos': () => [200, PROD2],
    'PUT /orcamentos/o1/itens': (c) => { orc = { ...orc, itens: comNomes(c.itens) }; return [200, orc] },
    ...arquivosGET,
  })
  const rapido = global.fetch
  global.fetch = vi.fn((url, opts = {}) => (opts.method === 'PUT' ? new Promise((r) => soltar.push(() => r(rapido(url, opts)))) : rapido(url, opts)))
  renderizar('/ocorrencias?id=oc1', { logadoComo: U })
  const mais = await screen.findByRole('button', { name: 'Mais um Coca' })
  await userEvent.click(mais)
  await userEvent.click(mais)
  await userEvent.click(mais)
  const item = within(screen.getByTestId('caixa-orcamento')).getByTestId('item-orcamento')
  expect(item).toHaveTextContent('4') // já mudou, o servidor ainda não respondeu
  expect(screen.getByRole('button', { name: 'Concluir ocorrência' })).toBeDisabled() // espera gravar
  const puts = () => global.fetch.mock.calls.filter(([, o]) => o?.method === 'PUT')
  expect(puts()).toHaveLength(1) // os toques seguintes esperam a primeira gravação
  soltar.shift()()
  await screen.findByRole('button', { name: 'Concluir ocorrência' })
  await vi.waitFor(() => expect(puts()).toHaveLength(2))
  expect(JSON.parse(puts()[1][1].body).itens).toEqual([{ produto_codigo: '1001', quantidade: 4, tipo: 'retirado' }])
  soltar.shift()()
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Concluir ocorrência' })).toBeEnabled())
  expect(within(screen.getByTestId('caixa-orcamento')).getByTestId('item-orcamento')).toHaveTextContent('4')
  expect(chamadas.filter((c) => c.metodo === 'PUT')).toHaveLength(2)
})

test('14/12: "Ver" na lista de ocorrências da pessoa abre a ocorrência e o Voltar volta para a pessoa', async () => {
  const PES = { id: 'p12', rotulo: 'Pessoa #12', nome: null, mercadinho_nome: 'Meridian', tem_foto: true, criado_em: '2026-12-01T17:20:00Z', criado_por_nome: 'Admin' }
  simularApi({
    ...arquivosGET,
    'GET /auth/eu': () => [200, U],
    'GET /pessoas': () => [200, { pessoas: [{ ...PES, saldo_pendente: 11 }], mercadinhos: MERCS }],
    'GET /pessoas/p12': () => [200, { pessoa: PES, orcamentos: [], envios_sindico: [], sindico: { nome: null, telefone: null }, ocorrencias: [{ id: 'oc1', numero: 7, data_hora: OC.data_hora, fotos: 1, videos: 0, valor: 23.5 }] }],
    'GET /pessoas/p12/orcamento': () => [200, null],
    'GET /ocorrencias': () => [200, { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, { ...BASE, ocorrencia: OC }],
  })
  renderizar('/pessoas', { logadoComo: U })
  await userEvent.click(await screen.findByTestId('pessoa'))
  const linha = await screen.findByTestId('ocorrencia-pessoa')
  expect(within(linha).getByTestId('valor-ocorrencia')).toHaveTextContent('R$ 23,50')
  await userEvent.click(within(linha).getByRole('link', { name: 'Ver' }))
  expect(await screen.findByRole('heading', { name: 'Ocorrência #7' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: '← Voltar para a pessoa' }))
  expect(await screen.findByTestId('ocorrencia-pessoa')).toHaveTextContent('#7')
  expect(screen.getByRole('heading', { name: 'Pessoa #12' })).toBeInTheDocument()
  // e o Voltar da pessoa volta para a lista de pessoas
  await userEvent.click(screen.getByRole('button', { name: '← Voltar para a lista' }))
  expect(await screen.findByTestId('pessoa')).toBeInTheDocument()
})

test('14/12: abrir uma ocorrência da lista e voltar mantém os filtros da lista', async () => {
  simularApi({
    ...arquivosGET,
    'GET /auth/eu': () => [200, U],
    'GET /pesquisa/agenda': () => [200, { mes: '2026-12', hoje: '2026-12-04', mercadinhos: MERCS, dias: {}, meu_dia: null, admin: false }],
    'GET /ocorrencias': () => [200, { ocorrencias: [
      { id: 'oc1', numero: 7, data_hora: OC.data_hora, situacao: 'aberta', mercadinho_nome: 'Meridian', fotos: 1, videos: 0 },
      { id: 'oc2', numero: 8, data_hora: OC.data_hora, situacao: 'concluida', mercadinho_nome: 'Meridian', fotos: 1, videos: 0 },
    ], mercadinhos: MERCS, reconhecimento: true }],
    'GET /ocorrencias/oc1': () => [200, { ...BASE, ocorrencia: OC }],
  })
  renderizar('/ocorrencias', { logadoComo: U })
  await screen.findAllByTestId('ocorrencia')
  await userEvent.click(screen.getByRole('button', { name: 'Em andamento' }))
  expect(screen.getAllByTestId('ocorrencia')).toHaveLength(1)
  await userEvent.click(screen.getByTestId('ocorrencia'))
  await userEvent.click(await screen.findByRole('button', { name: '← Agenda e ocorrências' }))
  expect(await screen.findByTestId('ocorrencia')).toHaveTextContent('#7')
  expect(screen.getAllByTestId('ocorrencia')).toHaveLength(1)
  expect(screen.getByRole('button', { name: 'Em andamento' })).toHaveAttribute('aria-pressed', 'true')
})
