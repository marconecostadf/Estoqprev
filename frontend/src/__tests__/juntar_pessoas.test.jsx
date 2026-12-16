import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'pessoas', 'ocorrencias'] }
const P3 = { id: 'p3', numero: 3, rotulo: 'Pessoa #3', nome: null, mercadinho_id: 'P', mercadinho_nome: 'Meridian', tem_foto: true,
  criado_em: '2026-12-01T10:00:00Z', criado_por_nome: 'Ana', outras_fotos: [] }
const ANA = { id: 'p7', numero: 7, rotulo: 'TESTE Ana', nome: 'TESTE Ana', apartamento: '302', mercadinho_id: 'P', tem_foto: true,
  ocorrencias: 2, saldo_pendente: 12.5 }
const detalhe = (p) => [200, { pessoa: p, orcamentos: [], envios_sindico: [], ocorrencias: [], sindico: {} }]

test('junta a pessoa com outra do mesmo mercadinho e abre a que ficou, com as duas fotos', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pessoas/p3': () => detalhe(P3),
    'GET /pessoas/p3/orcamento': () => [200, { id: 'o1', situacao: 'aberto', itens: [], total: 0 }],
    'GET /pessoas/p3/juntar-candidatas': () => [200, [ANA]],
    'GET /pessoas/p3/midia/foto': () => [200, {}],
    'GET /pessoas/p7/midia/foto': () => [200, {}],
    'POST /pessoas/juntar': () => [200, { pessoa: { ...ANA, outras_fotos: [{ id: 'f9', de: 'Pessoa #3', em: '2026-12-16T01:00:00Z' }] },
      movidos: { ocorrencias: 1, orcamentos: 1 } }],
    'GET /pessoas/p7': () => detalhe({ ...ANA, criado_em: '2026-11-20T10:00:00Z', criado_por_nome: 'Ana',
      outras_fotos: [{ id: 'f9', de: 'Pessoa #3', em: '2026-12-16T01:00:00Z' }] }),
    'GET /pessoas/p7/orcamento': () => [200, { id: 'o2', situacao: 'aberto', itens: [], total: 0 }],
    'GET /pessoas/p7/outras-fotos/f9': () => [200, {}],
  })
  renderizar('/pessoas?id=p3', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Juntar com outra pessoa' }))
  const cand = await screen.findByTestId('juntar-candidata')
  expect(cand).toHaveTextContent('TESTE Ana')
  expect(cand).toHaveTextContent('2 ocorrências')
  await userEvent.click(within(cand).getByRole('button', { name: 'É a mesma pessoa' }))
  // a que tem nome fica por padrão
  const lados = screen.getAllByTestId('juntar-lado')
  expect(lados[0]).toHaveTextContent('Fica')
  expect(lados[0]).toHaveTextContent('TESTE Ana')
  expect(lados[1]).toHaveTextContent('Pessoa #3')
  await userEvent.click(screen.getByRole('button', { name: 'Juntar: tudo vai para TESTE Ana' }))
  expect(chamadas.find((c) => c.caminho === '/pessoas/juntar').corpo).toEqual({ fica_id: 'p7', sai_id: 'p3' })
  const outra = await screen.findByTestId('outra-foto')
  expect(outra).toHaveTextContent('era Pessoa #3')
  expect(screen.getByRole('heading', { name: 'TESTE Ana' })).toBeInTheDocument()
})

test('pode escolher que fica esta pessoa', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pessoas/p3': () => detalhe(P3),
    'GET /pessoas/p3/orcamento': () => [200, { id: 'o1', situacao: 'aberto', itens: [], total: 0 }],
    'GET /pessoas/p3/juntar-candidatas': () => [200, [ANA]],
    'POST /pessoas/juntar': () => [200, { pessoa: { ...P3, nome: 'TESTE Ana', rotulo: 'TESTE Ana' }, movidos: { ocorrencias: 2, orcamentos: 1 } }],
  })
  renderizar('/pessoas?id=p3', { logadoComo: U })
  await userEvent.click(await screen.findByRole('button', { name: 'Juntar com outra pessoa' }))
  await userEvent.click(within(await screen.findByTestId('juntar-candidata')).getByRole('button', { name: 'É a mesma pessoa' }))
  await userEvent.click(screen.getByRole('radio', { name: /Pessoa #3/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Juntar: tudo vai para Pessoa #3' }))
  expect(chamadas.find((c) => c.caminho === '/pessoas/juntar').corpo).toEqual({ fica_id: 'p3', sai_id: 'p7' })
  expect(await screen.findByText(/2 ocorrência\(s\) e 1 dívida\(s\) passaram para TESTE Ana/)).toBeInTheDocument()
})
