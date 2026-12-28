import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'estoque_central'] }
const SALDO = {
  prazo_alerta_dias: 30, total_unidades: 15, valor_total: 130,
  produtos: [{
    produto_codigo: '1001', produto_nome: 'TESTE Coca', quantidade: 15, valor_total: 130, situacao: 'vencido',
    lotes: [
      { id: 'l1', numero: 3, validade: '2026-11-27', quantidade: 1, custo_unitario: 8, situacao: 'vencido', dias_para_vencer: -2, valor_total: 8 },
      { id: 'l2', numero: 2, validade: '2026-12-09', quantidade: 4, custo_unitario: 8, situacao: 'alerta', dias_para_vencer: 10, valor_total: 32 },
      { id: 'l3', numero: 1, validade: '2027-02-27', quantidade: 10, custo_unitario: 9, situacao: 'ok', dias_para_vencer: 90, valor_total: 90 },
    ],
  }],
}

function backend(extra = {}) {
  return simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /central/saldo': () => [200, SALDO],
    'GET /central/produtos': () => [200, [{ codigo: '1001', nome: 'TESTE Coca', codigo_barras: '789', preco_venda: 15.99, custo_sugerido: 9.59, origem_custo: 'percentual' }]],
    'POST /central/entradas': (c) => [201, { somou_em_lote_existente: false, lote: { quantidade: c.quantidade } }],
    'POST /central/ajustes': () => [201, { lote: {}, movimentacao: {} }],
    'GET /central/historico': () => [200, {
      total: 1, tipos: { entrada_manual: 'Entrada manual', ajuste_saida: 'Ajuste para menos' },
      itens: [{ id: 'm1', tipo: 'ajuste_saida', produto_codigo: '1001', produto_nome: 'TESTE Coca', validade: '2027-02-27', quantidade: 2,
        custo_unitario: 9, valor_total: 18, origem: 'Estoque central', destino: 'Ajuste manual', motivo: 'Quebra',
        funcionario_nome: 'Operador Central', data: '2026-11-29T13:00:00Z' }],
    }],
    ...extra,
  })
}

test('sem permissão: acesso negado e fora do menu', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/estoque-central', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  expect(screen.getByRole('navigation', { name: 'Menu principal' })).not.toHaveTextContent('Estoque central')
})

test('saldo por produto e por lote com destaque de validade', async () => {
  backend()
  renderizar('/estoque-central', { logadoComo: U })
  const produto = await screen.findByRole('button', { name: /TESTE Coca/ })
  expect(produto).toHaveTextContent('15 un')
  await userEvent.click(produto)
  const linhas = screen.getAllByRole('row').slice(1)
  expect(linhas).toHaveLength(3)
  expect(linhas[0]).toHaveClass('vencido')
  expect(linhas[0]).toHaveTextContent('27/11/2026 (venceu há 2 dias) Vencido')
  expect(linhas[1]).toHaveClass('alerta')
  expect(linhas[1]).toHaveTextContent('Vence em breve')
  expect(linhas[2]).toHaveTextContent('No prazo')
})

test('ajuste de lote: informa quanto ficou no lote e aceita 0', async () => {
  const chamadas = backend()
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  await userEvent.click(screen.getAllByRole('button', { name: 'Ajustar' })[2])
  const form = screen.getByRole('form', { name: 'Ajuste de lote' })
  const campo = within(form).getByLabelText('Quantidade que ficou no lote (0 zera o lote)')
  await userEvent.type(within(form).getByLabelText('Motivo'), 'Quebra')
  // igual ao saldo (10) não vale
  await userEvent.type(campo, '10')
  await userEvent.click(within(form).getByRole('button', { name: 'Salvar ajuste' }))
  expect(await screen.findByText('O lote já tem 10 unidade(s). Informe uma quantidade ou um preço de compra diferente.')).toBeInTheDocument()
  await userEvent.clear(campo)
  await userEvent.type(campo, '0')
  await userEvent.click(within(form).getByRole('button', { name: 'Salvar ajuste' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Ajuste registrado: -10 unidade(s). O lote ficou com 0.')
  expect(chamadas.find((c) => c.caminho === '/central/ajustes').corpo).toEqual({ lote_id: 'l3', quantidade_final: 0, motivo: 'Quebra' })
})

test('ajuste de lote: troca só o preço de compra, sem mexer na quantidade', async () => {
  const chamadas = backend()
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  await userEvent.click(screen.getAllByRole('button', { name: 'Ajustar' })[2])
  const form = screen.getByRole('form', { name: 'Ajuste de lote' })
  const preco = within(form).getByLabelText('Preço de compra (un.)')
  expect(preco).toHaveValue('9,00')
  // sem quantidade e com o mesmo preço: nada a ajustar
  await userEvent.click(within(form).getByRole('button', { name: 'Salvar ajuste' }))
  expect(await screen.findByText('Informe quantas unidades ficaram no lote (pode ser 0) ou um novo preço de compra.')).toBeInTheDocument()
  await userEvent.clear(preco)
  await userEvent.type(preco, '10,50')
  await userEvent.click(within(form).getByRole('button', { name: 'Salvar ajuste' }))
  expect(await screen.findByRole('status')).toHaveTextContent(/Ajuste registrado: Preço de compra: R\$\s9,00 → R\$\s10,50\./)
  expect(chamadas.find((c) => c.caminho === '/central/ajustes').corpo).toEqual({ lote_id: 'l3', quantidade_final: 10, custo_unitario: 10.5, motivo: '' })
})

test('nova entrada: busca o produto, sugere o custo e registra', async () => {
  const chamadas = backend()
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Nova entrada' }))
  await userEvent.type(screen.getByLabelText('Produto'), 'coca')
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  const form = screen.getByRole('form', { name: 'Nova entrada' })
  expect(within(form).getByLabelText(/Custo de compra/)).toHaveValue('9,59')
  expect(form).toHaveTextContent('Sugestão pelo percentual')
  await userEvent.type(within(form).getByLabelText(/Quantidade/), '12')
  await userEvent.type(within(form).getByLabelText('Validade'), '10032027')
  await userEvent.type(within(form).getByLabelText('Motivo'), 'Saldo inicial')
  await userEvent.click(within(form).getByRole('button', { name: 'Registrar entrada' }))
  expect(await screen.findByRole('status')).toHaveTextContent('novo lote com 12 un')
  expect(chamadas.find((c) => c.caminho === '/central/entradas').corpo).toEqual({
    produto_codigo: '1001', quantidade: 12, custo_unitario: 9.59, motivo: 'Saldo inicial', validade: '2027-03-10' })
})

test('pesquisa dinâmica: o saldo filtra a cada letra digitada, sem botão Buscar e sem lista suspensa', async () => {
  const chamadas = backend()
  renderizar('/estoque-central', { logadoComo: U })
  await screen.findByRole('button', { name: /TESTE Coca/ })
  expect(screen.queryByRole('button', { name: 'Buscar' })).not.toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Buscar produto'), 'co')
  await waitFor(() => expect(chamadas.some((c) => c.caminho === '/central/saldo?busca=co')).toBe(true))
  // a lista de produtos é que filtra; nada fica sobreposto a ela
  expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /TESTE Coca/ })).toBeInTheDocument()
})

test('filtro Todos mostra os produtos cadastrados no central, inclusive sem saldo', async () => {
  const comZero = { ...SALDO, produtos: [...SALDO.produtos, { produto_codigo: '1002', produto_nome: 'TESTE Pipoca', quantidade: 0,
    valor_total: 0, situacao: 'sem_saldo', lotes: [] }] }
  const chamadas = backend({ 'GET /central/saldo': (_c, url) => [200, String(url).includes('todos=true') ? comZero : SALDO] })
  renderizar('/estoque-central', { logadoComo: U })
  await screen.findByRole('button', { name: /TESTE Coca/ })
  expect(screen.getByLabelText('Mostrar')).toHaveValue('saldo')
  expect(screen.queryByRole('button', { name: /TESTE Pipoca/ })).not.toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Mostrar'), 'todos')
  await waitFor(() => expect(chamadas.some((c) => c.caminho === '/central/saldo?todos=true')).toBe(true))
  const pipoca = await screen.findByRole('button', { name: /TESTE Pipoca/ })
  expect(pipoca).toHaveTextContent('0 un')
  expect(pipoca).toHaveTextContent('Sem saldo')
  await userEvent.click(pipoca)
  expect(screen.getByText(/Sem saldo no estoque central/)).toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Mostrar'), 'alerta')
  await waitFor(() => expect(chamadas.some((c) => c.caminho === '/central/saldo?so_alerta=true')).toBe(true))
})

test('nova entrada: janela com rolagem mostra todos os produtos encontrados', async () => {
  const muitos = Array.from({ length: 8 }, (_, i) => ({ codigo: `10${i}`, nome: `TESTE Produto ${i}`, preco_venda: 1, custo_sugerido: 0.6 }))
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /central/saldo': () => [200, { produtos: [], total_unidades: 0, valor_total: 0, prazo_alerta_dias: 30 }],
    'GET /central/produtos': () => [200, muitos],
  })
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Nova entrada' }))
  await userEvent.type(screen.getByLabelText('Produto'), 'tes')
  const janela = await screen.findByRole('listbox', { name: 'Produtos encontrados' })
  expect(within(janela).getAllByRole('option')).toHaveLength(8) // altura de 5; o resto aparece rolando
  expect(janela).toHaveClass('janela-pesquisa')
})

test('nova entrada e ajuste sem motivo', async () => {
  const chamadas = backend()
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  await userEvent.click(screen.getAllByRole('button', { name: 'Ajustar' })[2])
  const form = screen.getByRole('form', { name: 'Ajuste de lote' })
  await userEvent.type(within(form).getByLabelText('Quantidade que ficou no lote (0 zera o lote)'), '7')
  await userEvent.click(within(form).getByRole('button', { name: 'Salvar ajuste' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Ajuste registrado: -3 unidade(s)')
  expect(chamadas.find((c) => c.caminho === '/central/ajustes').corpo).toEqual({ lote_id: 'l3', quantidade_final: 7, motivo: '' })
})

test('nova entrada exige validade ou "sem validade" e aceita produto sem validade', async () => {
  const chamadas = backend()
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Nova entrada' }))
  await userEvent.type(screen.getByLabelText('Produto'), 'coca')
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  const form = screen.getByRole('form', { name: 'Nova entrada' })
  await userEvent.type(within(form).getByLabelText(/Quantidade/), '5')
  await userEvent.type(within(form).getByLabelText('Motivo'), 'Saldo inicial')
  await userEvent.click(within(form).getByRole('button', { name: 'Registrar entrada' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Informe a validade')
  expect(chamadas.some((c) => c.caminho === '/central/entradas')).toBe(false)
  await userEvent.click(within(form).getByLabelText('Produto sem validade'))
  await userEvent.click(within(form).getByRole('button', { name: 'Registrar entrada' }))
  await screen.findByRole('status')
  expect(chamadas.find((c) => c.caminho === '/central/entradas').corpo.validade).toBeNull()
})

test('histórico mostra tipo, quantidade, custo, origem, destino, motivo e funcionário', async () => {
  backend()
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('tab', { name: 'Histórico' }))
  const m = await screen.findByTestId('movimentacao')
  expect(m).toHaveTextContent('Ajuste para menos')
  expect(m).toHaveTextContent('-2 un · R$ 18,00')
  expect(m).toHaveTextContent('Estoque central → Ajuste manual · Quebra')
  expect(m).toHaveTextContent('Operador Central')
})

const ALERTAS = { prazo_alerta_dias: 30, vencidos: [{ lote_id: 'l1', produto_codigo: '1001' }], vencendo: [{ lote_id: 'l9' }, { lote_id: 'l8' }] }

test('aviso de validade no estoque central, com o prazo dos parâmetros', async () => {
  backend({ 'GET /central/alertas': () => [200, ALERTAS] })
  renderizar('/estoque-central', { logadoComo: U })
  const aviso = await screen.findByRole('alert', { name: 'Verificação de validade' })
  expect(aviso).toHaveTextContent('1 produto(s) vencido(s) e 2 vencendo em até 30 dias')
  expect(within(aviso).getByRole('button', { name: 'Ver produtos' })).toBeInTheDocument()
})

test('sem vencidos nem vencendo não mostra aviso', async () => {
  backend({ 'GET /central/alertas': () => [200, { prazo_alerta_dias: 30, vencidos: [], vencendo: [] }] })
  renderizar('/estoque-central', { logadoComo: U })
  await screen.findByRole('button', { name: /TESTE Coca/ })
  expect(screen.queryByRole('alert', { name: 'Verificação de validade' })).toBeNull()
})

test('alterar validade exige a conferência e envia a nova data', async () => {
  const saldo = structuredClone(SALDO)
  saldo.produtos[0].lotes = [{ ...SALDO.produtos[0].lotes[0], validades_posteriores: ['2027-02-27'] }]
  const chamadas = backend({ 'GET /central/saldo': () => [200, saldo], 'PUT /central/lotes/l1/validade': () => [200, { lote: {} }] })
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Alterar validade' }))
  const form = screen.getByRole('form', { name: 'Alterar validade' })
  expect(form).toHaveTextContent('Validades que já entraram depois: 27/02/2027')
  expect(within(form).getByLabelText('Nova validade')).toHaveValue('27/02/2027')
  expect(within(form).getByLabelText('Nova validade')).toHaveAttribute('inputmode', 'numeric')
  await userEvent.type(within(form).getByLabelText('Motivo'), 'Vencidos retirados')
  await userEvent.click(within(form).getByRole('button', { name: 'Salvar validade' }))
  expect(screen.getAllByRole('alert').at(-1)).toHaveTextContent('Confirme que conferiu')
  expect(chamadas.some((c) => c.metodo === 'PUT')).toBe(false)
  await userEvent.click(within(form).getByLabelText(/Conferi o estoque central/))
  await userEvent.click(within(form).getByRole('button', { name: 'Salvar validade' }))
  expect(await screen.findByRole('status')).toHaveTextContent('alterada para 27/02/2027')
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ validade: '2027-02-27', motivo: 'Vencidos retirados', conferido_sem_vencidos: true })
})

test('lista mostra os 6 últimos dígitos do código na frente do nome', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /central/saldo': () => [200, { produtos: [{ produto_codigo: '7891234567890', produto_nome: 'TESTE Biscoito', quantidade: 3, valor_total: 6,
      situacao: 'ok', lotes: [] }], total_unidades: 3, valor_total: 6, prazo_alerta_dias: 30 }],
  })
  renderizar('/estoque-central', { logadoComo: U })
  const linha = await screen.findByRole('button', { name: /TESTE Biscoito/ })
  expect(linha).toHaveTextContent(/^567890 TESTE Biscoito/)
  expect(linha).not.toHaveTextContent('7891234567890')
})

test('Ajustar abre janela sobreposta logo abaixo do botão; fecha tocando fora ou com Esc', async () => {
  backend()
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  const botao = screen.getAllByRole('button', { name: 'Ajustar' })[1]
  botao.getBoundingClientRect = () => ({ top: 200, bottom: 240, left: 100, right: 180, width: 80, height: 40 })
  await userEvent.click(botao)
  const form = screen.getByRole('form', { name: 'Ajuste de lote' })
  const janela = form.closest('.janela')
  expect(janela).toHaveClass('janela-ajuste')
  expect(janela.style.top).toBe('246px') // 6px abaixo do botão
  expect(janela.style.left).toBe('100px')
  expect(within(form).getByLabelText('Quantidade que ficou no lote (0 zera o lote)')).toHaveFocus()
  // erro aparece dentro da janela
  await userEvent.click(within(form).getByRole('button', { name: 'Salvar ajuste' }))
  expect(within(form).getByRole('alert')).toHaveTextContent('Informe quantas unidades ficaram no lote')
  await userEvent.click(screen.getByTestId('janela-fundo'))
  expect(screen.queryByRole('form', { name: 'Ajuste de lote' })).not.toBeInTheDocument()
  await userEvent.click(botao)
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('form', { name: 'Ajuste de lote' })).not.toBeInTheDocument()
})

test('busca do saldo: campo largo e X apaga o que foi digitado', async () => {
  backend()
  renderizar('/estoque-central', { logadoComo: U })
  await screen.findByRole('button', { name: /TESTE Coca/ })
  const campo = screen.getByLabelText('Buscar produto')
  expect(campo.closest('.busca-saldo')).not.toBeNull()
  expect(screen.queryByRole('button', { name: 'Limpar busca' })).not.toBeInTheDocument()
  await userEvent.type(campo, 'coca')
  await userEvent.click(screen.getByRole('button', { name: 'Limpar busca' }))
  expect(campo).toHaveValue('')
  expect(campo).toHaveFocus()
  expect(screen.queryByRole('button', { name: 'Limpar busca' })).not.toBeInTheDocument()
  expect(screen.queryByRole('listbox', { name: 'Produtos encontrados' })).not.toBeInTheDocument()
})

test('prazo de transferência próprio do produto: mostra o geral, altera e volta ao geral', async () => {
  let prazo = null
  const chamadas = backend({
    'GET /central/saldo': () => [200, { ...SALDO, produtos: [{ ...SALDO.produtos[0], prazo_transferencia_dias: prazo }] }],
    'PUT /central/produtos/1001/prazo-transferencia': (c) => { prazo = c.dias; return [200, {}] },
  })
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  expect(screen.getByTestId('prazo-transferencia')).toHaveTextContent(`Prazo de transferência: ${SALDO.prazo_alerta_dias} dias (geral)`)
  await userEvent.click(screen.getByRole('button', { name: 'alterar' }))
  const campo = screen.getByLabelText('Prazo de transferência (dias antes de vencer)')
  expect(campo).toHaveAttribute('inputmode', 'numeric')
  await userEvent.type(campo, '45')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar' }))
  expect(await screen.findByText('TESTE Coca: prazo de transferência de 45 dias.')).toBeInTheDocument()
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ dias: 45 })
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  expect(await screen.findByText('45 dias (deste produto)')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'alterar' }))
  await userEvent.clear(screen.getByLabelText('Prazo de transferência (dias antes de vencer)'))
  await userEvent.click(screen.getByRole('button', { name: 'Salvar' }))
  expect(chamadas.filter((c) => c.metodo === 'PUT').at(-1).corpo).toEqual({ dias: null })
})

test('lotes numerados; lote vencido tem Retirar e Transferir', async () => {
  const chamadas = backend({
    'GET /central/mercadinhos': () => [200, [{ id: 'M1', nome: 'Mercadinho P' }]],
    'POST /central/lotes/l1/retirar': () => [200, { lote: {} }],
    'POST /central/lotes/l1/transferir': (c) => [201, { pendente: true, quantidade: c.quantidade, produto_nome: 'TESTE Coca', destino_nome: 'Mercadinho P' }],
  })
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  const linhas = screen.getAllByRole('row').slice(1)
  expect(linhas.map((l) => l.cells[0].textContent)).toEqual(['Lote 3', 'Lote 2', 'Lote 1'])
  expect(within(linhas[1]).queryByRole('button', { name: 'Retirar' })).not.toBeInTheDocument()
  await userEvent.click(within(linhas[0]).getByRole('button', { name: 'Retirar' }))
  let form = screen.getByRole('form', { name: 'Retirar lote vencido' })
  expect(form).toHaveTextContent('Lote 3 · venceu em 27/11/2026 · saldo 1 un')
  await userEvent.click(within(form).getByRole('button', { name: 'Confirmar retirada' }))
  expect(await screen.findByText('TESTE Coca: 1 un retiradas por vencimento (Lote 3).')).toBeInTheDocument()
  expect(chamadas.find((c) => c.caminho === '/central/lotes/l1/retirar').corpo).toEqual({ quantidade: 1 })
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  await userEvent.click(within(screen.getAllByRole('row')[1]).getByRole('button', { name: 'Transferir' }))
  form = screen.getByRole('form', { name: 'Transferir lote vencido' })
  await userEvent.click(within(form).getByRole('button', { name: 'Confirmar transferência' }))
  expect(chamadas.some((c) => c.caminho === '/central/lotes/l1/transferir')).toBe(false)
  await userEvent.selectOptions(within(form).getByLabelText('Mercadinho'), 'M1')
  await userEvent.click(within(form).getByRole('button', { name: 'Confirmar transferência' }))
  expect(await screen.findByText('Na Separação e envio: 1 un de TESTE Coca para Mercadinho P. Só conta como transferido quando for enviado.')).toBeInTheDocument()
  expect(chamadas.find((c) => c.caminho === '/central/lotes/l1/transferir').corpo).toEqual({ mercadinho_id: 'M1', quantidade: 1 })
})

test.each([['Retirar', 'Retirar lote vencido'], ['Transferir', 'Transferir lote vencido']])('%s abre janela sobreposta logo abaixo do botão; fecha tocando fora ou com Esc', async (rotulo, titulo) => {
  const chamadas = backend()
  renderizar('/estoque-central', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: /TESTE Coca/ }))
  const botao = screen.getAllByRole('button', { name: rotulo })[0]
  botao.getBoundingClientRect = () => ({ top: 200, bottom: 240, left: 100, right: 180, width: 80, height: 40 })
  await userEvent.click(botao)
  const form = screen.getByRole('form', { name: titulo })
  const janela = form.closest('.janela')
  expect(janela.style.top).toBe('246px') // 6px abaixo do botão
  expect(janela.style.left).toBe('100px')
  expect(within(form).getByLabelText('Quantidade')).toHaveFocus()
  // erro aparece dentro da janela e nada é enviado
  await userEvent.clear(within(form).getByLabelText('Quantidade'))
  if (rotulo === 'Transferir') form.noValidate = true
  await userEvent.click(within(form).getByRole('button', { name: /^Confirmar/ }))
  expect(within(form).getByRole('alert')).toHaveTextContent('Informe a quantidade.')
  expect(chamadas.some((c) => c.metodo === 'POST')).toBe(false)
  await userEvent.click(screen.getByTestId('janela-fundo'))
  expect(screen.queryByRole('form', { name: titulo })).not.toBeInTheDocument()
  await userEvent.click(botao)
  expect(within(screen.getByRole('form', { name: titulo })).queryByRole('alert')).not.toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('form', { name: titulo })).not.toBeInTheDocument()
})

test('produto vencido ou vencendo mostra a validade na própria linha, sem abrir', async () => {
  const lote = (id, validade, situacao) => ({ id, validade, quantidade: 2, custo_unitario: 8, situacao, dias_para_vencer: 5, valor_total: 16 })
  backend({ 'GET /central/saldo': () => [200, { ...SALDO, produtos: [
    { ...SALDO.produtos[0] },
    { produto_codigo: '2002', produto_nome: 'TESTE Agua', quantidade: 4, valor_total: 16, situacao: 'alerta',
      lotes: [lote('a1', '2026-12-20', 'ok'), lote('a2', '2026-12-10', 'alerta')] },
    { produto_codigo: '3003', produto_nome: 'TESTE Pao', quantidade: 2, valor_total: 16, situacao: 'ok', lotes: [lote('b1', '2027-03-01', 'ok')] },
  ] }] })
  renderizar('/estoque-central', { logadoComo: U })
  expect(await screen.findByRole('button', { name: /TESTE Coca/ })).toHaveTextContent('Vencido venceu em 27/11/2026')
  expect(screen.getByRole('button', { name: /TESTE Agua/ })).toHaveTextContent('Vence em breve vence em 10/12/2026')
  expect(within(screen.getByRole('button', { name: /TESTE Pao/ })).queryByTestId('validade-linha')).toBeNull()
})
