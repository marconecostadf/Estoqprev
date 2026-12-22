import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'planograma'] }
const RODADA = {
  id: 'r1', aberta_em: '2026-11-30T17:00:00Z', faltam: ['Lago Sul'], marcados_exclusao: 0, ultima_concluida: null,
  mercadinhos: [
    { id: 'm1', nome: 'Meridian', enviado: true, enviado_em: '2026-11-30T17:00:00Z', enviado_por: 'Admin Teste', produtos: 369 },
    { id: 'm2', nome: 'Lago Sul', enviado: false },
  ],
}
const arquivo = () => new File(['x'], 'Relatorio_estoque.xlsx', { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' })

function backend(rotas = {}) {
  return simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /planograma/rodada': () => [200, RODADA],
    'GET /planograma/central': () => [200, []],
    ...rotas,
  })
}

test('sem permissão: acesso negado', async () => {
  simularApi({ 'GET /auth/eu': () => [200, COMPRADOR] })
  renderizar('/planograma', { logadoComo: COMPRADOR })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
})

test('mostra a rodada do central e não deixa escolher mercadinho que já enviou', async () => {
  backend()
  renderizar('/planograma', { logadoComo: U })
  const r = await screen.findByTestId('rodada-central')
  expect(r).toHaveTextContent('1 de 2 mercadinhos enviaram')
  expect(within(r).getByText('Falta')).toBeInTheDocument()
  expect(screen.getByTestId('enviar-planograma')).toHaveTextContent('No TouchPay: Vendas › Planograma geral')
  expect(await screen.findByRole('option', { name: 'Meridian (já enviado nesta rodada)' })).toBeDisabled()
})

test('confere, mostra o que entra e sai da lista e confirma', async () => {
  const chamadas = backend({
    'POST /planograma/previa': () => [200, { ok: true, mercadinho: { id: 'm2', nome: 'Lago Sul' }, central: { ja_enviou_nesta_rodada: false, entram: [{ codigo: '787', nome: 'TESTE MIOJO' }] },
      lista_mercadinho: { produtos: 369, ficam: 360, entram: [{ codigo: '789', nome: 'TESTE COCA' }], saem: [{ codigo: '788', nome: 'TESTE AGUA' }] } }],
    'POST /planograma/confirmar': () => [200, { mercadinho: { id: 'm2', nome: 'Lago Sul' }, lista_mercadinho: { produtos: 369, entraram: 1, sairam: 1 }, central: { incluidos: 1, reativados: 0 },
      rodada: { ...RODADA, faltam: [], fora_dos_planogramas: [{ codigo: '5', nome: 'TESTE PIPOCA', saldo: 0 }] }, pronta_para_atualizar: true }],
  })
  renderizar('/planograma', { logadoComo: U })
  const q = await screen.findByTestId('enviar-planograma')
  await screen.findByRole('option', { name: 'Lago Sul' })
  await userEvent.selectOptions(within(q).getByLabelText('Mercadinho deste arquivo'), 'm2')
  await userEvent.upload(within(q).getByLabelText('Arquivo (.xlsx)'), arquivo())
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
  const p = await within(q).findByTestId('previa-planograma')
  expect(p).toHaveTextContent('369 produtos no arquivo. 1 entram, 1 saem e 360 continuam.')
  expect(p).toHaveTextContent('TESTE COCA')
  expect(p).toHaveTextContent('Dão entrada no estoque central (1)TESTE MIOJO')
  await userEvent.click(within(q).getByRole('button', { name: 'Confirmar importação' }))
  expect(await within(q).findByRole('status')).toHaveTextContent('1 produtos novos deram entrada, com saldo 0. Atenção: 1 produtos do estoque central não estão em nenhum planograma e precisam ser removidos. Todos os mercadinhos enviaram: toque em "Atualizar estoque central" na rodada.')
  expect(chamadas.find((c) => c.caminho === '/planograma/confirmar').corpo.mercadinho_id).toBe('m2')
})

test('exclusão no central só com confirmação, avisando quem tem saldo', async () => {
  const chamadas = backend({
    'GET /planograma/central': () => [200, [
      { codigo: '1', nome: 'TESTE PIPOCA', preco_venda: 4, saldo: 0, marcado_exclusao: true },
      { codigo: '2', nome: 'TESTE COCA', preco_venda: 12, saldo: 4, marcado_exclusao: true },
      { codigo: '3', nome: 'TESTE AGUA', preco_venda: 2.5, saldo: 0, marcado_exclusao: false },
    ]],
    'POST /planograma/central/excluir': () => [200, { excluidos: 2, com_saldo: [{ codigo: '2', nome: 'TESTE COCA', saldo: 4 }], nao_marcados: [] }],
  })
  renderizar('/planograma', { logadoComo: U })
  const ex = await screen.findByTestId('exclusoes-central')
  expect(await within(ex).findByText('Saldo 4 un')).toBeInTheDocument()
  expect(within(ex).queryByText(/TESTE AGUA/)).not.toBeInTheDocument()
  expect(within(ex).getByRole('button', { name: 'Confirmar remoção (0)' })).toBeDisabled()
  await userEvent.click(within(ex).getByLabelText('Selecionar todos'))
  expect(within(ex).getByRole('alert')).toHaveTextContent('1 selecionado(s) ainda têm saldo no central (TESTE COCA: 4 un)')
  await userEvent.click(within(ex).getByRole('button', { name: 'Confirmar remoção (2)' }))
  expect(await within(ex).findByRole('status')).toHaveTextContent('2 removidos do estoque central. Retire do central o saldo de: TESTE COCA (4 un).')
  expect(chamadas.find((c) => c.caminho === '/planograma/central/excluir').corpo).toEqual({ codigos: ['1', '2'] })
})

test('validade: arquivo único, liga o ponto na primeira vez e mostra o resumo por mercadinho', async () => {
  const RES = { no_arquivo: 210, atualizados: 200, sem_validade: 10, vencidos: 3, vencendo: 29, fora_da_lista: [{ codigo: '9', nome: 'TESTE PIPOCA' }] }
  const chamadas = backend({
    'POST /planograma/validade/previa': (c) => (JSON.parse(c.vinculos)['144480']
      ? [200, { ok: true, erros: [], pontos: [{ codigo: '144480', nome: 'MERIDIAN', mercadinho_id: 'm1', mercadinho_nome: 'Meridian', resumo: RES }] }]
      : [200, { ok: false, erros: ['não está ligado'], pontos: [{ codigo: '144480', nome: 'MERIDIAN', mercadinho_id: null }] }]),
    'POST /planograma/validade/confirmar': () => [200, { pontos: [{ codigo: '144480', mercadinho_nome: 'Meridian', resumo: { ...RES, fora_da_lista: 1 } }] }],
  })
  renderizar('/planograma', { logadoComo: U })
  await userEvent.click(await screen.findByLabelText('Lista do mercadinho'))
  const q = await screen.findByTestId('validades-planograma')
  expect(q).toHaveTextContent('No TouchPay: Estoque › Relatórios operacionais › Produtos a vencer')
  await userEvent.upload(within(q).getByLabelText('Arquivo de validade (.xlsx)'), arquivo())
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir validades' }))
  await userEvent.selectOptions(await within(q).findByLabelText('Ponto 144480 - MERIDIAN é qual mercadinho?'), 'm1')
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir validades' }))
  expect(await within(q).findByTestId('previa-validades')).toHaveTextContent('Meridian: 210 registros no arquivo, 200 com validade, 10 ficam sem validade, 3 vencidos e 29 vencendo.')
  expect(q).toHaveTextContent('Fora da lista do mercadinho (não são gravados) (1)')
  await userEvent.click(within(q).getByRole('button', { name: 'Confirmar validades' }))
  expect(await within(q).findByRole('status')).toHaveTextContent('Validades atualizadas: Meridian (200 produtos).')
  expect(JSON.parse(chamadas.find((c) => c.caminho === '/planograma/validade/confirmar').corpo.vinculos)).toEqual({ 144480: 'm1' })
})

test('depois de importar, a tela volta ao começo e permite uma nova importação', async () => {
  const chamadas = backend({
    'POST /planograma/previa': () => [200, { ok: true, mercadinho: { id: 'm2', nome: 'Lago Sul' }, central: { ja_enviou_nesta_rodada: false },
      lista_mercadinho: { produtos: 1, ficam: 1, entram: [], saem: [] } }],
    'POST /planograma/confirmar': () => [200, { mercadinho: { id: 'm2', nome: 'Lago Sul' }, lista_mercadinho: { produtos: 1, entraram: 0, sairam: 0 },
      rodada: RODADA, pronta_para_atualizar: false }],
  })
  renderizar('/planograma', { logadoComo: U })
  const q = await screen.findByTestId('enviar-planograma')
  await screen.findByRole('option', { name: 'Lago Sul' })
  for (let vez = 1; vez <= 2; vez++) {
    await userEvent.selectOptions(within(q).getByLabelText('Mercadinho deste arquivo'), 'm2')
    await userEvent.upload(within(q).getByLabelText('Arquivo (.xlsx)'), arquivo())
    await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
    await userEvent.click(await within(q).findByRole('button', { name: 'Confirmar importação' }))
    expect(await within(q).findByRole('status')).toHaveTextContent('Lago Sul: lista atualizada')
    // voltou ao começo: campo vazio e botão Conferir liberado (não fica travado)
    expect(within(q).getByLabelText('Arquivo (.xlsx)').files).toHaveLength(0)
    expect(within(q).getByRole('button', { name: 'Conferir arquivo' })).toBeEnabled()
  }
  expect(chamadas.filter((c) => c.caminho === '/planograma/confirmar')).toHaveLength(2)
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
  expect(await within(q).findByRole('alert')).toHaveTextContent('Escolha de qual mercadinho é este planograma.')
})

test('seletor de destino: estoque central mostra a rodada e a lista do central; mercadinho mostra a validade', async () => {
  backend({ 'GET /planograma/central': () => [200, [{ codigo: '789', nome: 'TESTE COCA', preco_venda: 12, saldo: 0, marcado_exclusao: false }]] })
  renderizar('/planograma', { logadoComo: U })
  expect(await screen.findByLabelText('Estoque central')).toBeChecked()
  expect(await screen.findByTestId('rodada-central')).toHaveTextContent('1 de 2 mercadinhos enviaram')
  expect(await screen.findByTestId('lista-central')).toHaveTextContent('1 produtos, compostos pelos planogramas de todos os mercadinhos.')
  expect(screen.queryByTestId('validades-planograma')).not.toBeInTheDocument()
  await userEvent.click(screen.getByLabelText('Lista do mercadinho'))
  expect(screen.getByTestId('validades-planograma')).toBeInTheDocument()
  expect(screen.getByTestId('enviar-planograma')).toBeInTheDocument()
  expect(screen.queryByTestId('rodada-central')).not.toBeInTheDocument()
})

test('validade: depois de confirmar, volta ao começo pronta para outro arquivo', async () => {
  const RES = { no_arquivo: 5, atualizados: 5, sem_validade: 0, vencidos: 0, vencendo: 0, fora_da_lista: [] }
  backend({
    'POST /planograma/validade/previa': () => [200, { ok: true, erros: [], pontos: [{ codigo: '144480', nome: 'M', mercadinho_id: 'm1', mercadinho_nome: 'Meridian', resumo: RES }] }],
    'POST /planograma/validade/confirmar': () => [200, { pontos: [{ codigo: '144480', mercadinho_nome: 'Meridian', resumo: { ...RES, fora_da_lista: 0 } }] }],
  })
  renderizar('/planograma', { logadoComo: U })
  await userEvent.click(await screen.findByLabelText('Lista do mercadinho'))
  const q = await screen.findByTestId('validades-planograma')
  for (let vez = 1; vez <= 2; vez++) {
    await userEvent.upload(within(q).getByLabelText('Arquivo de validade (.xlsx)'), arquivo())
    await userEvent.click(within(q).getByRole('button', { name: 'Conferir validades' }))
    await userEvent.click(await within(q).findByRole('button', { name: 'Confirmar validades' }))
    expect(await within(q).findByRole('status')).toHaveTextContent('Validades atualizadas: Meridian (5 produtos).')
    expect(within(q).getByLabelText('Arquivo de validade (.xlsx)').files).toHaveLength(0)
    expect(within(q).getByRole('button', { name: 'Conferir validades' })).toBeEnabled()
  }
})

test('rodada completa: botão Atualizar estoque central aparece só quando todos enviaram', async () => {
  const completa = { ...RODADA, faltam: [], pronta_para_atualizar: true,
    mercadinhos: RODADA.mercadinhos.map((m) => ({ ...m, enviado: true, produtos: 369 })) }
  let rod = RODADA
  const chamadas = backend({
    'GET /planograma/rodada': () => [200, rod],
    'POST /planograma/rodada/atualizar-central': () => [200, { incluidos: 5, reativados: 1, atualizados: 360, marcados_exclusao: 2 }],
  })
  const { unmount } = renderizar('/planograma', { logadoComo: U })
  const r1 = await screen.findByTestId('rodada-central')
  expect(within(r1).queryByRole('button', { name: 'Atualizar estoque central' })).not.toBeInTheDocument()
  unmount()
  rod = completa
  renderizar('/planograma', { logadoComo: U })
  const r = await screen.findByTestId('rodada-central')
  await userEvent.click(await within(r).findByRole('button', { name: 'Atualizar estoque central' }))
  expect(await within(r).findByRole('status')).toHaveTextContent('Estoque central atualizado: 5 incluídos, 1 reativados, 360 atualizados e 2 fora de todos os planogramas. Confirme a remoção no quadro')
  expect(chamadas.some((c) => c.caminho === '/planograma/rodada/atualizar-central')).toBe(true)
})

test('três planogramas seguidos: cada envio vai para o mercadinho escolhido e as listas mostram cada um', async () => {
  const MERCS3 = [{ id: 'm1', nome: 'Meridian', enviado: false }, { id: 'm2', nome: 'Lago Sul', enviado: false }, { id: 'm3', nome: 'Park', enviado: false }]
  const enviados = []
  const chamadas = backend({
    'GET /planograma/rodada': () => [200, { ...RODADA, faltam: [], mercadinhos: MERCS3.map((m) => ({ ...m, enviado: enviados.includes(m.id) })) }],
    'POST /planograma/previa': (c) => [200, { ok: true, mercadinho: { id: c.mercadinho_id, nome: c.mercadinho_id }, central: { ja_enviou_nesta_rodada: false },
      lista_mercadinho: { produtos: 369, ficam: 0, entram: [], saem: [] } }],
    'POST /planograma/confirmar': (c) => { enviados.push(c.mercadinho_id); return [200, { mercadinho: { id: c.mercadinho_id, nome: c.mercadinho_id },
      lista_mercadinho: { produtos: 369, entraram: 369, sairam: 0 }, rodada: RODADA, pronta_para_atualizar: false }] },
    'GET /planograma/mercadinhos': () => [200, MERCS3.map((m) => ({ id: m.id, nome: m.nome, produtos: enviados.includes(m.id) ? 369 : 0,
      com_validade: 0, ultimo_planograma_em: enviados.includes(m.id) ? '2026-12-04T00:50:00Z' : null, ultima_validade_em: null }))],
    'GET /planograma/mercadinho/m3': () => [200, [{ codigo: '789', nome: 'TESTE COCA', quantidade_estoque: 4, quantidade_desejada: 10, validade: null }]],
  })
  renderizar('/planograma', { logadoComo: U })
  await userEvent.click(await screen.findByLabelText('Lista do mercadinho'))
  const q = await screen.findByTestId('enviar-planograma')
  for (const id of ['m1', 'm2', 'm3']) {
    await waitFor(() => expect(within(q).getByRole('option', { name: MERCS3.find((m) => m.id === id).nome })).toBeEnabled())
    await userEvent.selectOptions(within(q).getByLabelText('Mercadinho deste arquivo'), id)
    await userEvent.upload(within(q).getByLabelText('Arquivo (.xlsx)'), arquivo())
    await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
    await userEvent.click(await within(q).findByRole('button', { name: 'Confirmar importação' }))
    await within(q).findByRole('status')
  }
  expect(chamadas.filter((c) => c.caminho === '/planograma/confirmar').map((c) => c.corpo.mercadinho_id)).toEqual(['m1', 'm2', 'm3'])
  const listas = screen.getByTestId('listas-mercadinhos')
  await waitFor(() => expect(listas).toHaveTextContent('Park: 369 produtos'))
  expect(listas).toHaveTextContent('Meridian: 369 produtos')
  expect(listas).toHaveTextContent('Lago Sul: 369 produtos')
  expect(within(listas).getByTestId('total-listas')).toHaveTextContent('Total: 1107 registros, 0 atualizados com validade.')
  await userEvent.click(within(listas).getByRole('button', { name: 'Park: 369 produtos' }))
  expect(await within(listas).findByTestId('itens-m3')).toHaveTextContent('TESTE COCA · 789 · estoque 4 · desejada 10 · validade —')
})

test('limpar base: só depois de digitar LIMPAR', async () => {
  const chamadas = backend({ 'POST /planograma/limpar-base': () => [200, { produtos_apagados: 1107, rodada_cancelada: true, itens_compra_zerados: 12 }] })
  renderizar('/planograma', { logadoComo: U })
  const c = await screen.findByTestId('limpar-base')
  await userEvent.click(within(c).getByRole('button', { name: 'Limpar base' }))
  const confirmar = within(c).getByRole('button', { name: 'Confirmar limpeza' })
  expect(confirmar).toBeDisabled()
  await userEvent.type(within(c).getByLabelText('Digite LIMPAR'), 'limpar')
  await userEvent.click(confirmar)
  expect(await within(c).findByRole('status')).toHaveTextContent('Base limpa: 1107 produtos apagados das listas dos mercadinhos, a rodada aberta foi cancelada e a lista do Comprar no mercado foi zerada (12 itens).')
  expect(chamadas.find((x) => x.caminho === '/planograma/limpar-base').corpo).toEqual({ confirmacao: 'limpar' })
})

test('validade: troca o mercadinho reconhecido por outro, confere de novo e grava no escolhido', async () => {
  const RES = { no_arquivo: 10, atualizados: 10, sem_validade: 0, vencidos: 0, vencendo: 0, fora_da_lista: [] }
  const chamadas = backend({
    'POST /planograma/validade/previa': (c) => {
      const v = JSON.parse(c.vinculos)['144480'] || 'm1'
      const nome = v === 'm2' ? 'Lago Sul' : 'Meridian'
      return [200, { ok: true, erros: [], pontos: [{ codigo: '144480', nome: 'MERIDIAN', mercadinho_id: v, mercadinho_nome: nome, resumo: RES }] }]
    },
    'POST /planograma/validade/confirmar': () => [200, { pontos: [{ codigo: '144480', mercadinho_nome: 'Lago Sul', resumo: { ...RES, fora_da_lista: 0 } }] }],
  })
  renderizar('/planograma', { logadoComo: U })
  await userEvent.click(await screen.findByLabelText('Lista do mercadinho'))
  const q = await screen.findByTestId('validades-planograma')
  await userEvent.upload(within(q).getByLabelText('Arquivo de validade (.xlsx)'), arquivo())
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir validades' }))
  const sel = await within(q).findByLabelText('Ponto 144480 - MERIDIAN é qual mercadinho?')
  expect(sel).toHaveValue('m1')
  expect(within(q).getByTestId('previa-validades')).toHaveTextContent('Meridian: 10 registros no arquivo, 10 com validade')
  await userEvent.selectOptions(sel, 'm2')
  // trocou: precisa conferir de novo antes de confirmar
  expect(within(q).queryByRole('button', { name: 'Confirmar validades' })).not.toBeInTheDocument()
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir validades' }))
  expect(await within(q).findByTestId('previa-validades')).toHaveTextContent('Lago Sul: 10 registros no arquivo, 10 com validade')
  await userEvent.click(within(q).getByRole('button', { name: 'Confirmar validades' }))
  expect(await within(q).findByRole('status')).toHaveTextContent('Validades atualizadas: Lago Sul (10 produtos).')
  expect(JSON.parse(chamadas.find((c) => c.caminho === '/planograma/validade/confirmar').corpo.vinculos)).toEqual({ 144480: 'm2' })
})

test('base não vazia: a conferência do planograma avisa para limpar a base', async () => {
  backend({
    'POST /planograma/previa': () => [409, { detail: 'A base não está vazia: já há lista gravada de Meridian. Toque em "Limpar base" antes de importar o planograma.' }],
  })
  renderizar('/planograma', { logadoComo: U })
  const q = await screen.findByTestId('enviar-planograma')
  expect(q).toHaveTextContent('A base precisa estar vazia: antes do primeiro planograma da rodada, toque em Limpar base.')
  await screen.findByRole('option', { name: 'Lago Sul' })
  await userEvent.selectOptions(within(q).getByLabelText('Mercadinho deste arquivo'), 'm2')
  await userEvent.upload(within(q).getByLabelText('Arquivo (.xlsx)'), arquivo())
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir arquivo' }))
  expect(await within(q).findByRole('alert')).toHaveTextContent('Toque em "Limpar base" antes de importar o planograma.')
  expect(within(q).queryByTestId('previa-planograma')).not.toBeInTheDocument()
})

test('validade sem o planograma de hoje: mostra o erro e não deixa confirmar', async () => {
  backend({
    'POST /planograma/validade/previa': () => [200, { ok: false, erros: ['Meridian: importe o planograma de hoje antes das datas de validade. A validade só pode subir depois do planograma, no mesmo dia.'],
      pontos: [{ codigo: '144480', nome: 'MERIDIAN', mercadinho_id: 'm1', mercadinho_nome: 'Meridian', produtos: 3 }] }],
  })
  renderizar('/planograma', { logadoComo: U })
  await userEvent.click(await screen.findByLabelText('Lista do mercadinho'))
  const q = await screen.findByTestId('validades-planograma')
  expect(q).toHaveTextContent('Envie depois do planograma, no mesmo dia: cada mercadinho do arquivo precisa ter recebido o planograma hoje.')
  await userEvent.upload(within(q).getByLabelText('Arquivo de validade (.xlsx)'), arquivo())
  await userEvent.click(within(q).getByRole('button', { name: 'Conferir validades' }))
  expect(await within(q).findByRole('alert')).toHaveTextContent('Meridian: importe o planograma de hoje antes das datas de validade.')
  expect(within(q).queryByRole('button', { name: 'Confirmar validades' })).not.toBeInTheDocument()
})

test('avisa os produtos do central fora de todos os planogramas, com e sem saldo', async () => {
  backend({ 'GET /planograma/rodada': () => [200, { ...RODADA, faltam: [], pronta_para_atualizar: true,
    fora_dos_planogramas: [{ codigo: '1', nome: 'TESTE MIOJO', saldo: 5 }, { codigo: '2', nome: 'TESTE PIPOCA', saldo: 0 }] }] })
  renderizar('/planograma', { logadoComo: U })
  const aviso = await screen.findByTestId('fora-dos-planogramas')
  expect(aviso).toHaveTextContent('2 produtos do estoque central não estão em nenhum planograma.')
  expect(aviso).toHaveTextContent('TESTE MIOJO · 1 · saldo 5 un')
  expect(aviso).toHaveTextContent('TESTE PIPOCA · 2 · sem saldo')
  // na outra opção o aviso também aparece e leva para o estoque central
  await userEvent.click(screen.getByLabelText('Lista do mercadinho'))
  await userEvent.click(within(screen.getByTestId('aviso-remover-central')).getByRole('button', { name: 'Ver no estoque central' }))
  expect(screen.getByTestId('fora-dos-planogramas')).toBeInTheDocument()
})
