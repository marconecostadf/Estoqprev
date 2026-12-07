import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, COMPRADOR, renderizar, simularApi } from './apoio'

// Desempenho na pesquisa (07/12/2026): só o administrador vê.
const conf = (x) => ({ mercadinho_nome: 'Lago', dia_conferido: '2026-12-01', situacao: 'terminado', direto: false,
  almoco_minutos_no_dia: 0, almoco_longo: false, ...x })
const DADOS = {
  desde: '2026-12-07', de: '2026-12-07', ate: null, almoco_limite_minutos: 60,
  operadores: [{ id: 'op1', nome: 'Ana' }, { id: 'op2', nome: 'Bruno' }],
  funcionarios: [
    { operador_id: 'op2', operador_nome: 'Bruno', conferencias: 1, ocorrencias: 10, minutos: 50, dias_trabalhados: 1, dias_almoco_longo: 0, media_por_conferencia: 50, media_por_dia: 50, media_por_ocorrencia: 5 },
    { operador_id: 'op1', operador_nome: 'Ana', conferencias: 2, ocorrencias: 4, minutos: 140, dias_trabalhados: 2, dias_almoco_longo: 1, media_por_conferencia: 70, media_por_dia: 70, media_por_ocorrencia: 30 },
  ],
  mais_rapidas: [conf({ id: 'c3', data: '2026-12-08', operador_nome: 'Bruno', ocorrencias: 10, minutos: 50, minutos_por_ocorrencia: 5 })],
  mais_demoradas: [conf({ id: 'c1', data: '2026-12-08', operador_nome: 'Ana', ocorrencias: 4, minutos: 120, minutos_por_ocorrencia: 30, almoco_minutos_no_dia: 90, almoco_longo: true })],
  conferencias: [
    conf({ id: 'c2', data: '2026-12-09', operador_nome: 'Ana', mercadinho_nome: 'Bosque', situacao: 'sem_quebra', ocorrencias: 0, minutos: 20, minutos_por_ocorrencia: null }),
    conf({ id: 'c1', data: '2026-12-08', operador_nome: 'Ana', ocorrencias: 4, minutos: 120, minutos_por_ocorrencia: 30, almoco_minutos_no_dia: 90, almoco_longo: true }),
  ],
}

test('administrador vê resumo, ranking e histórico com o almoço acima de 1 h', async () => {
  const chamadas = simularApi({ 'GET /auth/eu': () => [200, ADMIN], 'GET /pesquisa-desempenho': () => [200, DADOS] })
  renderizar('/desempenho-pesquisa', { logadoComo: ADMIN })
  const func = await screen.findByTestId('tabela-funcionarios')
  const linhas = within(func).getAllByRole('row')
  expect(linhas[1]).toHaveTextContent('Bruno')
  expect(linhas[1]).toHaveTextContent('5 min')
  expect(linhas[2]).toHaveTextContent('Ana')
  expect(linhas[2]).toHaveTextContent('1h10')
  expect(linhas[2]).toHaveTextContent('1 dia')
  expect(screen.getByTestId('mais-rapidas')).toHaveTextContent('5 min por ocorrência · Bruno')
  expect(screen.getByTestId('mais-demoradas')).toHaveTextContent('30 min por ocorrência · Ana')
  const hist = screen.getAllByTestId('linha-desempenho')
  expect(hist[0]).toHaveTextContent('Não houve quebra')
  expect(hist[0]).not.toHaveTextContent('Almoço acima de 1 h')
  expect(hist[1]).toHaveTextContent('1h30')
  expect(hist[1]).toHaveTextContent('Almoço acima de 1 h')
  await userEvent.selectOptions(screen.getByLabelText('Funcionário'), 'op1')
  expect(chamadas.some((c) => c.caminho === '/pesquisa-desempenho?operador_id=op1')).toBe(true)
})

test('a tela aparece no menu só para o administrador', async () => {
  simularApi({ 'GET /auth/eu': () => [200, ADMIN], 'GET /pesquisa-desempenho': () => [200, DADOS] })
  renderizar('/desempenho-pesquisa', { logadoComo: ADMIN })
  const menu = await screen.findByRole('navigation', { name: 'Menu principal' })
  expect(await within(menu).findByRole('link', { name: 'Desempenho na pesquisa' })).toHaveClass('active')
})

test('quem não é administrador não vê a tela, mesmo com todas as permissões', async () => {
  const U = { ...COMPRADOR, permissoes: [...ADMIN.permissoes, 'ocorrencias'] }
  simularApi({ 'GET /auth/eu': () => [200, U] })
  renderizar('/desempenho-pesquisa', { logadoComo: U })
  expect(await screen.findByText('Acesso negado')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Prevenção de perdas/ }))
  expect(screen.getByRole('link', { name: 'Ocorrências' })).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'Desempenho na pesquisa' })).toBeNull()
})
