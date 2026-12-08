import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, renderizar, simularApi } from './apoio'

// Pesquisa nas câmeras: agenda com os mercadinhos coloridos dentro de cada dia (03/12/2026).
const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'ocorrencias'] }
const MERCS = [{ id: 'L', nome: 'Lago' }, { id: 'M', nome: 'Meridian' }]
const LISTA = { ocorrencias: [], mercadinhos: MERCS, reconhecimento: true }
const agenda = (extra = {}) => ({ mes: '2026-12', hoje: '2026-12-04', mercadinhos: MERCS, dias: {}, meu_dia: null, admin: false, ...extra })
const DIA = { id: 'pd1', mercadinho_id: 'L', mercadinho_nome: 'Lago', dia: '2026-12-01', situacao: 'em_andamento', inicio: '2026-12-03T11:00:00Z', minutos_trabalhados: 95, eventos: [] }

test('agenda: cada dia passado mostra os mercadinhos com a cor; hoje e futuro não têm botão', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, LISTA],
    'GET /pesquisa/agenda': () => [200, agenda({ dias: {
      '2026-12-01': { L: { id: 'pd1', situacao: 'em_andamento', cor: 'amarelo', operador_nome: 'Ana Souza' } },
      '2026-12-02': { M: { id: 'pd2', situacao: 'terminado', cor: 'vermelho', operador_nome: 'Beto' } },
    } })],
  })
  renderizar('/ocorrencias', { logadoComo: U })
  const d1 = await screen.findByTestId('dia-2026-12-01')
  const lago = within(d1).getByRole('button', { name: /Lago/ })
  expect(lago).toHaveClass('amarelo')
  expect(lago).toHaveTextContent('Ana')
  expect(within(d1).getByRole('button', { name: /Meridian: livre/ })).toHaveClass('verde')
  expect(within(screen.getByTestId('dia-2026-12-02')).getByRole('button', { name: /Meridian/ })).toHaveClass('vermelho')
  expect(within(screen.getByTestId('dia-2026-12-04')).queryAllByRole('button')).toHaveLength(0)  // hoje
  expect(within(screen.getByTestId('dia-2026-12-20')).queryAllByRole('button')).toHaveLength(0)  // futuro
  expect(screen.getByRole('heading', { name: 'Dezembro de 2026' })).toBeInTheDocument()
})

test('tocar num mercadinho verde pede confirmação e pega o dia', async () => {
  let a = agenda()
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, LISTA],
    'GET /pesquisa/agenda': () => [200, a],
    'POST /pesquisa/pegar': () => { a = agenda({ meu_dia: DIA, dias: { '2026-12-01': { L: { id: 'pd1', situacao: 'em_andamento', cor: 'amarelo', operador_nome: 'Admin' } } } }); return [201, DIA] },
  })
  renderizar('/ocorrencias', { logadoComo: U })
  await userEvent.click(within(await screen.findByTestId('dia-2026-12-01')).getByRole('button', { name: /Lago: livre/ }))
  const confirmar = screen.getByRole('dialog', { name: 'Confirmar que você pegou o dia' })
  expect(confirmar).toHaveTextContent('Lago · 01/12/2026')
  await userEvent.click(within(confirmar).getByRole('button', { name: 'Pegar o dia' }))
  expect(chamadas.find((c) => c.caminho === '/pesquisa/pegar').corpo).toEqual({ mercadinho_id: 'L', dia: '2026-12-01' })
  const meu = await screen.findByTestId('meu-dia')
  expect(meu).toHaveTextContent('Você está com Lago · 01/12/2026')
  expect(meu).toHaveTextContent('1h35 trabalhados')
  expect(within(meu).getByRole('button', { name: 'Nova ocorrência' })).toBeInTheDocument()
})

test('a janela de confirmação fecha com Cancelar, com Esc e tocando fora, sem pegar o dia', async () => {
  const chamadas = simularApi({ 'GET /auth/eu': () => [200, U], 'GET /ocorrencias': () => [200, LISTA], 'GET /pesquisa/agenda': () => [200, agenda()] })
  renderizar('/ocorrencias', { logadoComo: U })
  const chip = within(await screen.findByTestId('dia-2026-12-01')).getByRole('button', { name: /Lago: livre/ })
  const nome = { name: 'Confirmar que você pegou o dia' }
  await userEvent.click(chip)
  await userEvent.click(within(screen.getByRole('dialog', nome)).getByRole('button', { name: 'Cancelar' }))
  expect(screen.queryByRole('dialog', nome)).toBeNull()
  await userEvent.click(chip)
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', nome)).toBeNull()
  await userEvent.click(chip)
  await userEvent.click(screen.getByTestId('janela-fundo'))
  expect(screen.queryByRole('dialog', nome)).toBeNull()
  expect(chamadas.find((c) => c.caminho === '/pesquisa/pegar')).toBeUndefined()
})

test('com um dia aberto não pega outro', async () => {
  simularApi({ 'GET /auth/eu': () => [200, U], 'GET /ocorrencias': () => [200, LISTA], 'GET /pesquisa/agenda': () => [200, agenda({ meu_dia: DIA })] })
  renderizar('/ocorrencias', { logadoComo: U })
  await userEvent.click(within(await screen.findByTestId('dia-2026-12-02')).getByRole('button', { name: /Meridian: livre/ }))
  expect(screen.getByRole('alert')).toHaveTextContent('Você já está com Lago em 01/12/2026. Termine esse antes de pegar outro.')
  expect(screen.queryByRole('dialog', { name: 'Confirmar que você pegou o dia' })).toBeNull()
})

test('botões em par: almoço e expediente; terminar pede confirmação', async () => {
  let dia = DIA
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, LISTA],
    'GET /pesquisa/agenda': () => [200, agenda({ meu_dia: dia })],
    'POST /pesquisa/pd1/almoco': (c) => { dia = { ...dia, situacao: 'almoco', horario_gravacao: c.horario_gravacao }; return [200, dia] },
    'POST /pesquisa/pd1/voltar-almoco': () => { dia = { ...dia, situacao: 'em_andamento', eventos: [{ tipo: 'voltou_almoco' }] }; return [200, dia] },
    'POST /pesquisa/pd1/fim-expediente': (c) => { dia = { ...dia, situacao: 'fora_expediente', horario_gravacao: c.horario_gravacao }; return [200, dia] },
    'POST /pesquisa/pd1/inicio-expediente': () => { dia = { ...dia, situacao: 'em_andamento', eventos: [{ tipo: 'inicio_expediente' }] }; return [200, dia] },
    'POST /pesquisa/pd1/terminar': () => { dia = null; return [200, {}] },
  })
  renderizar('/ocorrencias', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Saí para o almoço' }))
  // pede o horário da gravação em que parou (08/12/2026)
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar saída' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Informe o horário da gravação')
  await userEvent.type(screen.getByLabelText(/Em que horário da gravação/), '14:35')
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar saída' }))
  const voltar = await screen.findByRole('button', { name: 'Voltei do almoço' })
  expect(screen.getByTestId('gravacao-parou')).toHaveTextContent('Você parou a gravação às 14:35')
  expect(screen.queryByRole('button', { name: 'Nova ocorrência' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Fim do expediente' })).toBeNull()
  await userEvent.click(voltar)
  // ao voltar, mostra de onde continuar
  expect(await screen.findByTestId('continuar-gravacao')).toHaveTextContent('Continue a gravação a partir das 14:35')
  await userEvent.click(await screen.findByRole('button', { name: 'Fim do expediente' }))
  await userEvent.type(screen.getByLabelText(/Em que horário da gravação/), '18:10')
  await userEvent.click(screen.getByRole('button', { name: 'Confirmar fim do expediente' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Início do expediente' }))
  expect(await screen.findByTestId('continuar-gravacao')).toHaveTextContent('Continue a gravação a partir das 18:10')
  await userEvent.click(await screen.findByRole('button', { name: 'Terminei o dia' }))
  await userEvent.click(screen.getByRole('button', { name: 'Sim, terminei' }))
  await screen.findByText(/toque num mercadinho/)
  expect(screen.queryByTestId('meu-dia')).toBeNull()
  expect(chamadas.filter((c) => c.metodo === 'POST').map((c) => c.caminho)).toEqual([
    '/pesquisa/pd1/almoco', '/pesquisa/pd1/voltar-almoco', '/pesquisa/pd1/fim-expediente', '/pesquisa/pd1/inicio-expediente', '/pesquisa/pd1/terminar'])
  expect(chamadas.find((c) => c.caminho === '/pesquisa/pd1/almoco').corpo).toEqual({ horario_gravacao: '14:35' })
  expect(chamadas.find((c) => c.caminho === '/pesquisa/pd1/fim-expediente').corpo).toEqual({ horario_gravacao: '18:10' })
})

const DETALHE = {
  id: 'pd1', mercadinho_nome: 'Lago', dia: '2026-12-01', situacao: 'em_andamento', cor: 'amarelo', operador_nome: 'Ana Souza', minutos_trabalhados: 125,
  eventos: [{ tipo: 'pegou', nome: 'Pegou o dia', em: '2026-12-03T11:00:00Z', por_nome: 'Ana Souza' },
    { tipo: 'saiu_almoco', nome: 'Saiu para o almoço', em: '2026-12-03T15:00:00Z', por_nome: 'Ana Souza' }],
  ocorrencias: [{ id: 'oc1', numero: 7 }],
}

test('tocar num dia pego mostra o histórico; o administrador cancela o dia do operador (ocorrências continuam)', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, LISTA],
    'GET /pesquisa/agenda': () => [200, agenda({ admin: true, dias: { '2026-12-01': { L: { id: 'pd1', situacao: 'em_andamento', cor: 'amarelo', operador_nome: 'Ana Souza' } } } })],
    'GET /pesquisa/pd1': () => [200, DETALHE],
    'POST /pesquisa/pd1/cancelar': () => [200, { ...DETALHE, situacao: 'livre' }],
  })
  renderizar('/ocorrencias', { logadoComo: U })
  await userEvent.click(within(await screen.findByTestId('dia-2026-12-01')).getByRole('button', { name: /Lago/ }))
  const det = await screen.findByRole('dialog', { name: 'Histórico de Lago em 01/12/2026' })
  expect(det).toHaveTextContent('com Ana Souza · 2h05 trabalhados')
  expect(within(det).getAllByRole('listitem')).toHaveLength(2)
  expect(det).toHaveTextContent('Saiu para o almoço · Ana Souza')
  expect(det).toHaveTextContent('Ocorrências registradas neste dia: #7')
  await userEvent.click(within(det).getByRole('button', { name: 'Cancelar o dia de Ana Souza' }))
  expect(det).toHaveTextContent('Os horários de Ana Souza neste dia são apagados')
  expect(det).toHaveTextContent('As ocorrências já registradas continuam.')
  await userEvent.type(within(det).getByLabelText('Motivo (opcional)'), 'Pegou o dia errado')
  await userEvent.click(within(det).getByRole('button', { name: 'Sim, cancelar' }))
  expect(chamadas.find((c) => c.caminho === '/pesquisa/pd1/cancelar').corpo).toEqual({ motivo: 'Pegou o dia errado' })
  expect(await screen.findByTestId('agenda')).toBeInTheDocument()
  expect(screen.queryByRole('dialog', { name: /Histórico de Lago/ })).toBeNull()
})

test('operador comum vê o histórico mas não libera', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, LISTA],
    'GET /pesquisa/agenda': () => [200, agenda({ dias: { '2026-12-01': { L: { id: 'pd1', situacao: 'em_andamento', cor: 'amarelo', operador_nome: 'Ana Souza' } } } })],
    'GET /pesquisa/pd1': () => [200, DETALHE],
  })
  renderizar('/ocorrencias', { logadoComo: U })
  await userEvent.click(within(await screen.findByTestId('dia-2026-12-01')).getByRole('button', { name: /Lago/ }))
  const det = await screen.findByRole('dialog', { name: /Histórico de Lago/ })
  expect(within(det).queryByRole('button', { name: /Cancelar o dia/ })).toBeNull()
})

test('aba Histórico: consulta por período, mercadinho e operador', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, LISTA],
    'GET /pesquisa/agenda': () => [200, agenda()],
    'GET /pesquisa/historico': () => [200, { operadores: [{ id: 'f1', nome: 'Ana Souza' }], dias: [{ ...DETALHE, situacao: 'terminado', cor: 'vermelho', inicio: '2026-12-03T11:00:00Z', termino: '2026-12-03T20:00:00Z', ocorrencias: 2 }] }],
  })
  renderizar('/ocorrencias', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Histórico' }))
  const linha = await screen.findByTestId('linha-historico')
  expect(linha).toHaveTextContent('01/12/2026')
  expect(linha).toHaveTextContent('Terminado')
  expect(linha).toHaveTextContent('Ana Souza')
  expect(linha).toHaveTextContent('2h05')
  await userEvent.selectOptions(screen.getByLabelText('Operador'), 'f1')
  await userEvent.selectOptions(screen.getAllByLabelText('Mercadinho')[0], 'L')  // o primeiro é o do histórico
  expect(chamadas.at(-1).caminho).toBe('/pesquisa/historico?mercadinho_id=L&operador_id=f1')
})

// 05/12/2026: botão azul "Não houve quebra" na janela do dia verde e ao lado de "Terminei o dia"
test('janela do dia verde: Não houve quebra marca o dia de azul sem pegar', async () => {
  let a = agenda()
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, LISTA],
    'GET /pesquisa/agenda': () => [200, a],
    'POST /pesquisa/sem-quebra': () => { a = agenda({ dias: { '2026-12-01': { L: { id: 'pd9', situacao: 'sem_quebra', cor: 'azul', operador_nome: 'Admin' } } } }); return [201, {}] },
  })
  renderizar('/ocorrencias', { logadoComo: U })
  expect(await screen.findByText('Não houve quebra', { selector: 'span' })).toBeInTheDocument()  // legenda
  await userEvent.click(within(screen.getByTestId('dia-2026-12-01')).getByRole('button', { name: /Lago: livre/ }))
  const janela = screen.getByRole('dialog', { name: 'Confirmar que você pegou o dia' })
  const botao = within(janela).getByRole('button', { name: 'Não houve quebra' })
  expect(botao).toHaveClass('azul')
  await userEvent.click(botao)
  expect(chamadas.find((c) => c.caminho === '/pesquisa/sem-quebra').corpo).toEqual({ mercadinho_id: 'L', dia: '2026-12-01' })
  expect(await screen.findByText('Lago em 01/12/2026 marcado como sem quebra.')).toBeInTheDocument()
  expect(screen.queryByRole('dialog', { name: 'Confirmar que você pegou o dia' })).toBeNull()
  expect(within(screen.getByTestId('dia-2026-12-01')).getByRole('button', { name: /Lago: Não houve quebra/ })).toHaveClass('azul')
  expect(chamadas.find((c) => c.caminho === '/pesquisa/pegar')).toBeUndefined()
})

test('ao lado de Terminei o dia: Não houve quebra pede confirmação e termina o dia', async () => {
  let dia = DIA
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /ocorrencias': () => [200, LISTA],
    'GET /pesquisa/agenda': () => [200, agenda({ meu_dia: dia })],
    'POST /pesquisa/pd1/sem-quebra': () => { dia = null; return [200, {}] },
  })
  renderizar('/ocorrencias', { logadoComo: U })
  const meu = await screen.findByTestId('meu-dia')
  expect(within(meu).getByRole('button', { name: 'Terminei o dia' })).toBeInTheDocument()
  await userEvent.click(within(meu).getByRole('button', { name: 'Não houve quebra' }))
  expect(meu).toHaveTextContent('Terminou de ver as câmeras e não houve quebra neste dia?')
  await userEvent.click(within(meu).getByRole('button', { name: 'Não' }))
  await userEvent.click(within(meu).getByRole('button', { name: 'Não houve quebra' }))
  await userEvent.click(within(meu).getByRole('button', { name: 'Sim, não houve quebra' }))
  await screen.findByText(/toque num mercadinho/)
  expect(chamadas.filter((c) => c.metodo === 'POST').map((c) => c.caminho)).toEqual(['/pesquisa/pd1/sem-quebra'])
})
