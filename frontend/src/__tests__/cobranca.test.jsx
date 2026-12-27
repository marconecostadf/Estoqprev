import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'
import { baixarRelatorioCobranca } from '../relatorioCobranca'

vi.mock('../relatorioCobranca', () => ({ baixarRelatorioCobranca: vi.fn(async () => {}) }))

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'pessoas', 'cobranca'] }
const MERCS = [{ id: 'P', nome: 'Meridian' }]
const PESSOA = { id: 'p1', nome: null, mercadinho_id: 'P', mercadinho_nome: 'Meridian', apartamento: null, telefone: null,
  tem_foto: true, tem_video: false, criado_em: '2026-11-30T10:00:00Z', criado_por_nome: 'Admin Teste' }
const ORC = { id: 'o1', situacao: 'aberto', itens: [], subtotal: 0, unidades: 0, pago: 0, total: 0, saldo: 0 }
const PRODUTOS = [{ produto_codigo: '1001', produto_nome: 'Coca-Cola 350ml', preco_venda: 6 }, { produto_codigo: '2001', produto_nome: 'Pipoca Bacon', preco_venda: 5 }]

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/cobranca', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('nova pessoa: foto obrigatória, compara lado a lado e "É esta pessoa" abre o cadastro dela', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pessoas': () => [200, { pessoas: [], mercadinhos: MERCS }],
    'POST /pessoas/comparar': () => [200, { automatico: false, candidatos: [{ ...PESSOA, id: 'p9', nome: 'Carlos', saldo_pendente: 11 }] }],
    'GET /pessoas/p9': () => [200, { pessoa: { ...PESSOA, id: 'p9', nome: 'Carlos' }, orcamentos: [], envios_sindico: [], sindico: { nome: null, telefone: null } }],
    'GET /pessoas/p9/orcamento': () => [200, ORC],
    'GET /pessoas/p9/midia/foto': () => [200, {}],
    'GET /orcamentos/o1/produtos': () => [200, PRODUTOS],
  })
  renderizar('/pessoas', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Nova pessoa' }))
  const tel = screen.getByLabelText('Telefone (WhatsApp)')
  await userEvent.type(tel, '61999998888')
  expect(tel).toHaveValue('(61) 99999-8888')
  await userEvent.click(screen.getByRole('button', { name: 'Cadastrar' }))
  expect(screen.getByRole('alert')).toHaveTextContent('A foto é obrigatória.')
  const arquivo = new File(['x'], 'camera.png', { type: 'image/png' })
  await userEvent.upload(screen.getByLabelText('Foto (das câmeras do mercado)'), arquivo)
  const cand = await screen.findByTestId('candidato')
  expect(cand).toHaveTextContent('Carlos')
  expect(cand).toHaveTextContent('deve R$ 11,00')
  expect(chamadas.find((c) => c.caminho === '/pessoas/comparar').corpo.mercadinho_id).toBe('P')
  await userEvent.click(within(cand).getByRole('button', { name: 'É esta pessoa' }))
  expect(await screen.findByRole('heading', { name: 'Carlos' })).toBeInTheDocument()
})

test('orçamento: tocar em + soma na caixa pelo preço de venda e fechar envia para a cobrança', async () => {
  let orc = ORC
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pessoas': () => [200, { pessoas: [{ ...PESSOA, saldo_pendente: 0 }], mercadinhos: MERCS }],
    'GET /pessoas/p1': () => [200, { pessoa: PESSOA, orcamentos: [], envios_sindico: [], sindico: { nome: 'Sr. João', telefone: '5561988887777' } }],
    'GET /pessoas/p1/orcamento': () => [200, orc],
    'GET /pessoas/p1/midia/foto': () => [200, {}],
    'GET /orcamentos/o1/produtos': () => [200, PRODUTOS],
    'PUT /orcamentos/o1/itens': (c) => {
      const itens = c.itens.map((i) => ({ ...i, origem: 'manual', produto_nome: PRODUTOS.find((p) => p.produto_codigo === i.produto_codigo).produto_nome, preco_venda: PRODUTOS.find((p) => p.produto_codigo === i.produto_codigo).preco_venda }))
      orc = { ...orc, itens, unidades: itens.reduce((t, i) => t + i.quantidade, 0), subtotal: itens.reduce((t, i) => t + i.quantidade * i.preco_venda, 0) }
      return [200, orc]
    },
    'POST /orcamentos/o1/fechar': () => [200, { ...orc, situacao: 'pendente' }],
  })
  renderizar('/pessoas', { logadoComo: U })
  await userEvent.click(await screen.findByTestId('pessoa'))
  await userEvent.click(await screen.findByRole('button', { name: 'Adicionar Coca-Cola 350ml' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Mais um Coca-Cola 350ml' }))
  await userEvent.click(screen.getByRole('button', { name: 'Adicionar Pipoca Bacon' }))
  expect(chamadas.filter((c) => c.metodo === 'PUT').at(-1).corpo).toEqual({ itens: [{ produto_codigo: '1001', quantidade: 2, tipo: 'retirado' }, { produto_codigo: '2001', quantidade: 1, tipo: 'retirado' }] })
  expect(await screen.findByTestId('total-orcamento')).toHaveTextContent('Valor totalR$ 17,00')
  expect(screen.getByTestId('resumo-orcamento')).toHaveTextContent('Subtotal (3 un)R$ 17,00')
  await userEvent.click(screen.getByRole('button', { name: 'Fechar orçamento' }))
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar e enviar para cobrança' }))
  expect(chamadas.some((c) => c.caminho === '/orcamentos/o1/fechar')).toBe(true)
})

const PEND = {
  id: 'o1', pessoa_id: 'p1', pessoa_nome: 'Carlos', pessoa_telefone: '5561999991234', mercadinho_nome: 'Meridian', situacao: 'pendente',
  fechado_em: '2026-11-30T10:00:00Z', tem_foto: true, itens: [{ quantidade: 2, produto_nome: 'Coca-Cola 350ml' }],
  subtotal: 12, percentual_acrescimo: 10, acrescimo: 1.2, total: 13.2, pago: 0, saldo: 13.2, links: [], pagamentos: [], link_ativo: null,
  whatsapp_texto: 'Olá, Carlos!', whatsapp_url: 'https://wa.me/5561999991234?text=Ol%C3%A1',
}

test('cobrança: WhatsApp, link parcial, pagamento à mão e indicadores', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /cobranca/pendencias': () => [200, { pendencias: [PEND], total_pendente: 13.2, mercadinhos: MERCS }],
    'GET /cobranca/indicadores': () => [200, { recuperado: 20, pendente: 13.2, por_mercadinho: [{ mercadinho_id: 'P', mercadinho_nome: 'Meridian', recuperado: 20, pendente: 13.2, pessoas_pendentes: 1 }] }],
    'GET /pessoas/p1/midia/foto': () => [200, {}],
    'POST /cobranca/orcamentos/o1/link': (c) => [201, { ...PEND, link_ativo: { url: 'https://sandbox.asaas.com/c/x', valor: c.valor, vence_em: '2026-12-07T10:00:00Z' } }],
    'POST /cobranca/orcamentos/o1/pagamentos': (c) => [201, { ...PEND, pago: c.valor, saldo: 13.2 - c.valor }],
  })
  renderizar('/cobranca', { logadoComo: U })
  const p = await screen.findByTestId('pendencia')
  expect(p).toHaveTextContent('2x Coca-Cola 350ml')
  expect(p).toHaveTextContent('Total R$ 13,20')
  expect(p).not.toHaveTextContent(/acréscimo/i)
  expect(within(p).getByRole('link', { name: 'Enviar no WhatsApp' })).toHaveAttribute('href', PEND.whatsapp_url)
  expect(screen.getByTestId('indicadores')).toHaveTextContent('R$ 20,00recuperado no período')
  await userEvent.type(within(p).getByLabelText('Valor do link'), '5,00')
  await userEvent.click(within(p).getByRole('button', { name: 'Gerar link de pagamento' }))
  expect(chamadas.find((c) => c.metodo === 'POST').corpo).toEqual({ valor: 5 })
  expect(await within(p).findByText(/Link ativo/)).toHaveTextContent('R$ 5,00')
  await userEvent.click(within(p).getByRole('button', { name: 'Registrar pagamento' }))
  await userEvent.type(within(p).getByLabelText('Valor recebido'), '3,20')
  await userEvent.click(within(p).getByRole('button', { name: 'Confirmar' }))
  expect(chamadas.at(-1).corpo).toEqual({ valor: 3.2, forma: 'dinheiro', observacao: null })
  expect(await within(p).findByText('Pagamento registrado.')).toBeInTheDocument()
})

test('cobrança em lote: ordem por pessoa, busca, marcar e gerar Pix copia e cola para baixa manual', async () => {
  const p = (id, nome, saldo, extra = {}) => ({ ...PEND, id, pessoa_id: `p-${id}`, pessoa_nome: nome, total: saldo, saldo, tem_foto: false, pix: null, baixa_manual: false, ...extra })
  const LISTA = [p('o3', null, 9), p('o1', 'Bruno Lima', 11), p('o2', 'ana Souza', 13.2, { pessoa_apartamento: 'B 203' }), p('o4', 'Álvaro', 4.5)]
  let liberar
  const pix = (o) => ({ ...o, baixa_manual: true, whatsapp_url: `https://wa.me/x?${o.id}`, pix: { codigo: `000201PIX${o.id}`, valor: o.saldo, identificador: `EP${o.id}`, gerado_em: '2026-12-15T10:00:00Z', desatualizado: false } })
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /cobranca/pendencias': () => [200, { pendencias: LISTA, total_pendente: 37.7, mercadinhos: MERCS }],
    'GET /cobranca/indicadores': () => [200, { recuperado: 0, pendente: 37.7, por_mercadinho: [] }],
    'POST /cobranca/pix-lote': (c) => [200, {
      gerados: 2, erros: [{ orcamento_id: 'o4', pessoa_nome: 'Álvaro', erro: 'Não está mais pendente.' }],
      pendencias: c.orcamento_ids.filter((id) => id !== 'o4').map((id) => pix(LISTA.find((x) => x.id === id))),
    }],
    'POST /cobranca/baixa-pix': () => new Promise((ok) => { liberar = () => ok([200, { baixados: 1, valor: 11, erros: [], pendencias: [{ id: 'o1', pessoa_nome: 'Bruno Lima', situacao: 'pago', valor: 11, saldo: 0 }] }]) }),
  })
  renderizar('/cobranca', { logadoComo: U })
  await screen.findAllByTestId('pendencia')
  const nomes = () => screen.getAllByTestId('pendencia').map((x) => x.querySelector('strong').textContent)
  expect(nomes()).toEqual(['Álvaro', 'ana Souza', 'Bruno Lima', 'Pessoa não identificada'])
  const gerar = () => screen.getByRole('button', { name: /Gerar cobrança das marcadas/ })
  expect(gerar()).toBeDisabled()
  // busca sem acento e pelo apartamento
  await userEvent.type(screen.getByLabelText('Buscar pessoa'), 'alvaro')
  expect(nomes()).toEqual(['Álvaro'])
  await userEvent.clear(screen.getByLabelText('Buscar pessoa'))
  await userEvent.type(screen.getByLabelText('Buscar pessoa'), 'b 203')
  expect(nomes()).toEqual(['ana Souza'])
  await userEvent.click(screen.getByRole('button', { name: 'Marcar todas da busca (1)' }))
  await userEvent.clear(screen.getByLabelText('Buscar pessoa'))
  await userEvent.click(screen.getByLabelText('Marcar Bruno Lima para cobrança'))
  await userEvent.click(screen.getByLabelText('Marcar Álvaro para cobrança'))
  expect(gerar()).toHaveTextContent('(3 · R$ 28,70)')
  await userEvent.click(gerar())
  expect(chamadas.find((c) => c.caminho === '/cobranca/pix-lote').corpo).toEqual({ orcamento_ids: ['o1', 'o2', 'o4'], agrupar: true })
  const res = await screen.findByTestId('resultado-lote')
  expect(res).toHaveTextContent('2 Pix gerados, aguardando baixa manual.')
  // o relatório em PDF baixa sozinho ao gerar, e o botão baixa de novo
  expect(baixarRelatorioCobranca).toHaveBeenCalledTimes(1)
  expect(baixarRelatorioCobranca.mock.calls[0][0].pendencias.map((o) => o.id)).toEqual(['o1', 'o2'])
  await userEvent.click(within(res).getByRole('button', { name: 'Baixar relatório em PDF' }))
  expect(baixarRelatorioCobranca).toHaveBeenCalledTimes(2)
  expect(within(res).getAllByRole('link', { name: 'Enviar no WhatsApp' })[0]).toHaveAttribute('href', 'https://wa.me/x?o1')
  expect(within(res).getByRole('alert')).toHaveTextContent('Álvaro: Não está mais pendente.')
  // só a que deu erro continua marcada; os cartões mostram o Pix e a etiqueta de baixa manual
  expect(screen.getByLabelText('Marcar Álvaro para cobrança')).toBeChecked()
  expect(screen.getByLabelText('Marcar Bruno Lima para cobrança')).not.toBeChecked()
  expect(gerar()).toHaveTextContent('(1 · R$ 4,50)')
  expect(screen.getAllByTestId('pix')).toHaveLength(2)
  await userEvent.click(screen.getByLabelText('Só as que aguardam baixa manual'))
  expect(nomes()).toEqual(['ana Souza', 'Bruno Lima'])
  // dar baixa do Pix: registra o pagamento do valor do Pix e a pendência sai da lista
  const bruno = screen.getAllByTestId('pendencia')[1]
  expect(within(bruno).getByTestId('pix')).toHaveTextContent('000201PIXo1')
  await userEvent.click(within(bruno).getByRole('button', { name: /Dar baixa do Pix \(R\$\s11,00\)/ }))
  expect(chamadas.at(-1)).toMatchObject({ caminho: '/cobranca/baixa-pix', corpo: { orcamento_ids: ['o1'] } })
  // enquanto grava, o botão avisa e não aceita outro toque; depois vem a mensagem de sucesso, fora do cartão que some
  expect(within(bruno).getByRole('button', { name: 'Dando baixa...' })).toBeDisabled()
  const indicadores = () => chamadas.filter((c) => c.caminho.startsWith('/cobranca/indicadores')).length
  const antes = indicadores()
  liberar()
  await waitFor(() => expect(nomes()).toEqual(['ana Souza']))
  expect(screen.getByRole('status')).toHaveTextContent('Baixa do Pix feita com sucesso: Bruno Lima · R$ 11,00.')
  expect(screen.getByRole('heading', { name: /Pendências/ })).toHaveTextContent('(3 · R$ 26,70)')
  await waitFor(() => expect(indicadores()).toBe(antes + 1))
})

test('grupo da pessoa: várias cobranças com total, cobrar tudo num Pix só e dar baixa de tudo', async () => {
  baixarRelatorioCobranca.mockClear()
  const p = (id, pessoa_id, nome, saldo, extra = {}) => ({ ...PEND, id, pessoa_id, pessoa_nome: nome, total: saldo, saldo, tem_foto: false, pix: null, baixa_manual: false, ...extra })
  const LISTA = [p('o5', 'pa', 'Ana', 13.2), p('o7', 'pb', 'Bruno', 11), p('o6', 'pa', 'Ana', 5.5, { fechado_em: '2026-12-02T10:00:00Z' })]
  const PIX = { codigo: '000201GRUPOANA', valor: 18.7, identificador: 'EPGabc', grupo_id: 'g1', orcamento_ids: ['o5', 'o6'], gerado_em: '2026-12-15T10:00:00Z', desatualizado: false }
  const cobrados = LISTA.filter((o) => o.pessoa_id === 'pa').map((o) => ({ ...o, baixa_manual: true, whatsapp_url: 'https://wa.me/x?grupo', pix: { ...PIX, valor_parte: o.saldo } }))
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /cobranca/pendencias': () => [200, { pendencias: LISTA, total_pendente: 29.7, mercadinhos: MERCS }],
    'GET /cobranca/indicadores': () => [200, { recuperado: 0, pendente: 29.7, por_mercadinho: [] }],
    'POST /cobranca/pix-lote': () => [200, { gerados: 1, erros: [], afetadas: [], pendencias: cobrados }],
    'POST /cobranca/baixa-pix': () => [200, { baixados: 2, valor: 18.7, erros: [], pendencias: cobrados.map((o) => ({ id: o.id, pessoa_nome: 'Ana', situacao: 'pago', valor: o.saldo, saldo: 0 })) }],
  })
  renderizar('/cobranca', { logadoComo: U })
  const g = await screen.findByTestId('grupo-pessoa')
  expect(g).toHaveTextContent('Ana')
  expect(g).toHaveTextContent('2 cobranças')
  expect(g).toHaveTextContent(/total\s*R\$\s18,70/)
  expect(within(g).getAllByTestId('pendencia')).toHaveLength(2)
  // marcar o grupo marca as duas
  await userEvent.click(within(g).getByLabelText('Marcar todas de Ana'))
  expect(screen.getByRole('button', { name: /Gerar cobrança das marcadas/ })).toHaveTextContent('(2 ·')
  await userEvent.click(within(g).getByLabelText('Marcar todas de Ana'))
  // cobrar tudo junto: um Pix só com o total
  await userEvent.click(within(g).getByRole('button', { name: /Cobrar tudo junto/ }))
  expect(chamadas.find((c) => c.caminho === '/cobranca/pix-lote').corpo).toEqual({ orcamento_ids: ['o5', 'o6'], agrupar: true })
  const bloco = await within(g).findByTestId('pix')
  expect(bloco).toHaveTextContent('Pix de 2 cobranças')
  expect(bloco).toHaveTextContent('000201GRUPOANA')
  expect(bloco).toHaveTextContent('Cobrado em 15/12/2026 · aguardando baixa')
  expect(within(bloco).getByRole('link', { name: 'Enviar no WhatsApp' })).toHaveAttribute('href', 'https://wa.me/x?grupo')
  expect(within(g).getAllByTestId('pix-no-grupo')).toHaveLength(2)  // cada cobrança mostra que já foi cobrada no Pix do grupo
  expect(baixarRelatorioCobranca).toHaveBeenCalledTimes(1)
  // dar baixa do Pix do grupo: as duas saem da lista
  await userEvent.click(within(bloco).getByRole('button', { name: /Dar baixa do Pix/ }))
  expect(chamadas.find((c) => c.caminho === '/cobranca/baixa-pix').corpo).toEqual({ orcamento_ids: ['o5'] })
  await waitFor(() => expect(screen.queryByTestId('grupo-pessoa')).not.toBeInTheDocument())
  expect(screen.getAllByTestId('pendencia')).toHaveLength(1)
  expect(screen.getByRole('status')).toHaveTextContent('Baixa do Pix feita com sucesso: Ana · R$ 18,70 (2 cobranças).')
})

test('orçamento: produtos do Estoque central, busca por nome ou código e sem preço não lança', async () => {
  const lista = [...PRODUTOS, { produto_codigo: '3001', produto_nome: 'Chocolate Ao Leite', preco_venda: null }]
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pessoas': () => [200, { pessoas: [{ ...PESSOA, saldo_pendente: 0 }], mercadinhos: MERCS }],
    'GET /pessoas/p1': () => [200, { pessoa: PESSOA, orcamentos: [], envios_sindico: [], sindico: { nome: 'Sr. João', telefone: '5561988887777' } }],
    'GET /pessoas/p1/orcamento': () => [200, ORC],
    'GET /pessoas/p1/midia/foto': () => [200, {}],
    'GET /orcamentos/o1/produtos': () => [200, lista],
  })
  renderizar('/pessoas', { logadoComo: U })
  await userEvent.click(await screen.findByTestId('pessoa'))
  expect(await screen.findByRole('button', { name: 'Adicionar Chocolate Ao Leite' })).toBeDisabled()
  expect(screen.getByText('sem preço')).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Produtos do Estoque central'), '200')
  expect(screen.getAllByTestId('produto-orcamento').map((li) => li.textContent)).toEqual([expect.stringContaining('Pipoca Bacon')])
  expect(screen.queryByRole('option', { name: /Chocolate/ })).toBeNull() // pago no caixa só com preço
})

test('orçamento: depois de escolher o produto, tocar de novo na busca limpa o campo; nome longo fica separado da quantidade', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pessoas': () => [200, { pessoas: [{ ...PESSOA, saldo_pendente: 0 }], mercadinhos: MERCS }],
    'GET /pessoas/p1': () => [200, { pessoa: PESSOA, orcamentos: [], envios_sindico: [], sindico: { nome: 'Sr. João', telefone: '5561988887777' } }],
    'GET /pessoas/p1/orcamento': () => [200, ORC],
    'GET /pessoas/p1/midia/foto': () => [200, {}],
    'GET /orcamentos/o1/produtos': () => [200, PRODUTOS],
    'PUT /orcamentos/o1/itens': (c) => [200, { ...ORC, itens: c.itens.map((i) => ({ ...i, produto_nome: 'Pipoca Bacon', preco_venda: 5, preco_cobrado: 5 })) }],
  })
  renderizar('/pessoas', { logadoComo: U })
  await userEvent.click(await screen.findByTestId('pessoa'))
  const busca = await screen.findByLabelText('Produtos do Estoque central')
  await userEvent.type(busca, 'pipo')
  await userEvent.click(screen.getByLabelText('Produtos do Estoque central')) // ainda não escolheu: não limpa
  expect(busca).toHaveValue('pipo')
  await userEvent.click(screen.getByRole('button', { name: 'Adicionar Pipoca Bacon' }))
  const item = await screen.findByTestId('item-orcamento')
  expect(item.querySelector('.orc-nome').textContent).toBe('Pipoca Bacon')
  expect(item.querySelector('.orc-qtd').textContent).not.toContain('Pipoca')
  await userEvent.click(busca)
  expect(busca).toHaveValue('')
})

test('base de perdas: abas com totais, lista por ocorrência e somado por produto', async () => {
  const LINHA = { ocorrencia_id: 'oc1', numero: 7, data_hora: '2026-12-04T18:00:00Z', mercadinho_nome: 'Meridian', pessoa_rotulo: 'Pessoa #3',
    produto_codigo: '2001', produto_nome: 'Pipoca Bacon', quantidade: 2, preco_venda: 5, valor: 10, situacao: 'base', saldo: 11 }
  const TOT = { base: { unidades: 2, valor: 10 }, definitiva: { unidades: 0, valor: 0 }, saiu: { unidades: 1, valor: 6 } }
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, { ...ADMIN, permissoes: ['base_perdas'] }],
    'GET /perdas': (_, c) => [200, c.includes('situacao=saiu')
      ? { linhas: [], produtos: [], totais: TOT, mercadinhos: MERCS }
      : { linhas: [LINHA], produtos: [{ produto_codigo: '2001', produto_nome: 'Pipoca Bacon', quantidade: 2, valor: 10 }], totais: TOT, mercadinhos: MERCS }],
  })
  renderizar('/base-perdas', { logadoComo: ADMIN })
  const tabela = await screen.findByTestId('perdas-linhas')
  expect(tabela).toHaveTextContent('#7')
  expect(tabela).toHaveTextContent('Pipoca Bacon')
  expect(tabela).toHaveTextContent('R$ 11,00')
  expect(screen.getByRole('tab', { name: /Na base · 2 un · R\$\s10,00/ })).toHaveAttribute('aria-selected', 'true')
  await userEvent.selectOptions(screen.getByLabelText('Ver'), 'produtos')
  expect(screen.getByTestId('perdas-produtos')).toHaveTextContent('Pipoca Bacon')
  await userEvent.click(screen.getByRole('tab', { name: /Recebidos/ }))
  expect(await screen.findByTestId('perdas-vazia')).toBeInTheDocument()
  expect(chamadas.some((c) => c.caminho.startsWith('/perdas?') && c.caminho.includes('situacao=saiu'))).toBe(true)
  // filtro Verificação (13/12/2026): Todos por padrão (não manda nada), cada opção manda a sua
  const verif = screen.getByLabelText('Verificação')
  expect(verif).toHaveValue('')
  expect([...verif.options].map((o) => o.textContent)).toEqual(['Todos', 'Verificado', 'A verificar', 'Verificado em parte'])
  expect(chamadas.some((c) => c.caminho.includes('verificacao='))).toBe(false)
  await userEvent.selectOptions(verif, 'parcial')
  await waitFor(() => expect(chamadas.some((c) => c.caminho.includes('verificacao=parcial') && c.caminho.includes('situacao=saiu'))).toBe(true))
})

test('Pessoas: quem pagou tudo fica na aba Recebidos e o reincidente aparece marcado', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pessoas': (_, caminho) => [200, caminho.includes('aba=recebidos')
      ? { pessoas: [{ ...PESSOA, id: 'p2', nome: 'Quitou', saldo_pendente: 0, recebido_em: '2026-12-06T15:00:00Z', ocorrencias: 1 }], mercadinhos: MERCS }
      : { pessoas: [{ ...PESSOA, saldo_pendente: 11, reincidente: true, ocorrencias: 2, eventos: 2, valor_eventos: 35.5, enviado_sindico_em: '2026-12-10T13:00:00Z', contato_em: '2026-12-22T13:00:00Z', contato_canal: 'whatsapp', contato_origem: 'conferencia' }], mercadinhos: MERCS }],
  })
  renderizar('/pessoas', { logadoComo: U })
  const cartao = await screen.findByTestId('pessoa')
  expect(cartao).toHaveTextContent('Deve R$ 11,00')
  expect(cartao).toHaveTextContent(`Enviado ao síndico em ${new Date('2026-12-10T13:00:00Z').toLocaleString('pt-BR')}`)
  expect(cartao).toHaveTextContent('Reincidente · 2 ocorrências')
  expect(cartao).toHaveTextContent(`Entrado em contato em ${new Date('2026-12-22T13:00:00Z').toLocaleString('pt-BR')} · WhatsApp (relatório de conferência)`)
  expect(screen.getByTestId('eventos-pessoa')).toHaveTextContent('2 eventos · total R$ 35,50')
  await userEvent.click(screen.getByRole('tab', { name: 'Recebidos' }))
  expect(await screen.findByText('Quitou')).toBeInTheDocument()
  expect(screen.getByTestId('pessoa')).toHaveTextContent('Pago em')
  expect(screen.getByTestId('pessoa')).not.toHaveTextContent('Enviado ao síndico')
  expect(chamadas.some((c) => c.caminho.startsWith('/pessoas?') && c.caminho.includes('aba=recebidos'))).toBe(true)
})

test('contato: ícones ao lado do nome da pessoa, também no grupo; sem telefone levam ao cadastro', async () => {
  const p = (id, pessoa, extra = {}) => ({ ...PEND, id, pessoa_id: pessoa, tem_foto: false, pix: null, contatos: [], ...extra })
  let lista = [p('o1', 'p1', { pessoa_nome: 'Ana' }), p('o2', 'p2', { pessoa_nome: 'Bruno', ocorrencia_numero: 7 }),
    p('o3', 'p2', { pessoa_nome: 'Bruno', ocorrencia_numero: 8, saldo: 5, itens: [{ quantidade: 1, produto_nome: 'Pipoca Bacon' }] }),
    p('o4', 'p4', { pessoa_nome: 'Caio', pessoa_telefone: null }), p('o5', 'p4', { pessoa_nome: 'Caio', pessoa_telefone: null })]
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /cobranca/pendencias': () => [200, { pendencias: lista, total_pendente: 57.8, mercadinhos: MERCS }],
    'GET /cobranca/indicadores': () => [200, { recuperado: 0, pendente: 57.8, por_mercadinho: [] }],
    'POST /cobranca/contatos': (c) => {
      const novo = { id: `c-${c.orcamento_ids[0]}`, canal: c.canal, data: '2026-12-22T13:00:00Z', funcionario_nome: 'Admin Teste', orcamento_ids: c.orcamento_ids }
      lista = lista.map((o) => (c.orcamento_ids.includes(o.id) ? { ...o, contatos: [novo] } : o))
      return [201, { pendencias: lista.filter((o) => c.orcamento_ids.includes(o.id)) }]
    },
    'DELETE /cobranca/contatos/c-o1': () => [200, { pendencias: [p('o1', 'p1', { pessoa_nome: 'Ana' })] }],
  })
  renderizar('/cobranca', { logadoComo: U })
  const ana = (await screen.findAllByTestId('pendencia'))[0]
  const [bruno, caio] = screen.getAllByTestId('grupo-pessoa')
  const zap = within(ana).getByRole('link', { name: 'Cobrar Ana pelo WhatsApp' })
  expect(zap).toHaveAttribute('href', PEND.whatsapp_url)
  await userEvent.click(zap)
  expect(chamadas.at(-1)).toMatchObject({ metodo: 'POST', caminho: '/cobranca/contatos', corpo: { orcamento_ids: ['o1'], canal: 'whatsapp' } })
  expect(await within(ana).findByTestId('marca-contato')).toHaveTextContent('Entrado em contato em')
  await userEvent.click(within(ana).getByRole('button', { name: 'Desfazer' }))
  await waitFor(() => expect(within(ana).queryByTestId('marca-contato')).not.toBeInTheDocument())

  // grupo: um par de ícones só, no cabeçalho, com a mensagem de todas as cobranças
  const zapGrupo = within(bruno).getByRole('link', { name: 'Cobrar Bruno pelo WhatsApp' })
  expect(zapGrupo.closest('.grupo-topo')).toHaveTextContent('Bruno')
  const texto = decodeURIComponent(zapGrupo.getAttribute('href').split('text=')[1])
  expect(zapGrupo.getAttribute('href')).toMatch(/^https:\/\/wa\.me\/5561999991234\?text=/)
  expect(texto).toContain('• 2x Coca-Cola 350ml')
  expect(texto).toContain('• 1x Pipoca Bacon')
  expect(texto.replace(/\u00a0/g, ' ')).toContain('Total: R$ 18,20.')
  const tel = within(bruno).getByRole('link', { name: 'Ligar para Bruno' })
  expect(tel).toHaveAttribute('href', 'tel:+5561999991234')
  await userEvent.click(tel)
  expect(chamadas.at(-1).corpo).toEqual({ orcamento_ids: ['o2', 'o3'], canal: 'telefone' })
  expect(await within(bruno).findAllByTestId('marca-contato')).toHaveLength(1)

  // sem telefone: os ícones aparecem e levam ao cadastro da pessoa
  expect(within(caio).getByRole('link', { name: 'Cadastrar telefone de Caio' })).toHaveAttribute('href', '/pessoas?id=p4')
})

test('observação livre em cada ocorrência, também dentro do grupo; se falhar, o texto digitado fica', async () => {
  const p = (id, extra = {}) => ({ ...PEND, id, tem_foto: false, pix: null, contatos: [], ...extra })
  const LISTA = [p('o1', { observacao_cobranca: { texto: 'Pediu prazo', em: '2026-12-26T13:00:00Z', por_nome: 'Admin Teste' } }), p('o2')]
  let falhar = true
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /cobranca/pendencias': () => [200, { pendencias: LISTA, total_pendente: 26.4, mercadinhos: MERCS }],
    'GET /cobranca/indicadores': () => [200, { recuperado: 0, pendente: 26.4, por_mercadinho: [] }],
    'PUT /cobranca/orcamentos/o2/observacao': (c) => (falhar ? [500, null]
      : [200, { ...LISTA[1], observacao_cobranca: { texto: c.texto, em: '2026-12-27T13:00:00Z', por_nome: 'Admin Teste' } }]),
    'PUT /cobranca/orcamentos/o1/observacao': () => [200, { ...LISTA[0], observacao_cobranca: null }],
  })
  renderizar('/cobranca', { logadoComo: U })
  const [um, dois] = await screen.findAllByTestId('observacao-cobranca')
  const campo1 = within(um).getByLabelText('Observação da ocorrência')
  const campo2 = within(dois).getByLabelText('Observação da ocorrência')
  expect(campo1).toHaveValue('Pediu prazo')
  expect(um).toHaveTextContent('Admin Teste')
  expect(campo2).toHaveValue('')
  expect(screen.queryByRole('button', { name: 'Salvar observação' })).not.toBeInTheDocument()

  await userEvent.type(campo2, 'Paga na sexta')
  await userEvent.click(within(dois).getByRole('button', { name: 'Salvar observação' }))
  expect(await within(dois).findByRole('alert')).toHaveTextContent('A observação não foi salva')
  expect(campo2).toHaveValue('Paga na sexta')
  falhar = false
  await userEvent.click(within(dois).getByRole('button', { name: 'Salvar observação' }))
  expect(await within(dois).findByRole('status')).toHaveTextContent('Observação salva.')
  expect(chamadas.at(-1).corpo).toEqual({ texto: 'Paga na sexta' })
  expect(campo2).toHaveValue('Paga na sexta')
  expect(campo1).toHaveValue('Pediu prazo')

  await userEvent.clear(campo1)
  await userEvent.click(within(um).getByRole('button', { name: 'Salvar observação' }))
  expect(await within(um).findByRole('status')).toHaveTextContent('Observação apagada.')
})
