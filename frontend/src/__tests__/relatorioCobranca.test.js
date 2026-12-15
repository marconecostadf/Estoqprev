import { montarPdf, montarRelatorio } from '../relatorioCobranca'

const ev = (id, pessoa_id, nome, evento_em, itens, extra = {}) => ({
  id, pessoa_id, pessoa_nome: nome, evento_em, mercadinho_nome: 'Meridian', ocorrencia_numero: Number(id.slice(1)),
  itens, saldo: itens.reduce((t, i) => t + i.quantidade * i.preco_cobrado, 0), pago: 0, valor_abatido: 0, ...extra,
})
const COCA = { produto_nome: 'Coca-Cola 350ml', quantidade: 2, preco_cobrado: 6.6 }
const PIPOCA = { produto_nome: 'Pipoca Bacon', quantidade: 1, preco_cobrado: 5.5 }
const LISTA = [
  ev('o3', 'p2', 'Bruno', '2026-12-10T15:00:00Z', [PIPOCA]),
  ev('o2', 'p1', 'Ana', '2026-12-12T10:00:00Z', [PIPOCA]),
  ev('o1', 'p1', 'Ana', '2026-12-01T10:00:00Z', [COCA, { produto_nome: 'Água', quantidade: 1, preco_cobrado: 3, tipo: 'pago' }],
    { pix: { valor: 13.2, codigo: '000201TESTEPIX', identificador: 'EPo1', desatualizado: false } }),
]

test('agrupa por pessoa, eventos pela data e soma o total geral', () => {
  const r = montarRelatorio(LISTA)
  expect(r.pessoas.map((p) => [p.nome, p.eventos.map((e) => e.id), p.total])).toEqual([['Ana', ['o1', 'o2'], 18.7], ['Bruno', ['o3'], 5.5]])
  expect(r.total).toBeCloseTo(24.2)
})

test('PDF tem os produtos, as datas dos eventos, os valores e o total', async () => {
  const { doc, arquivo } = await montarPdf({ pendencias: LISTA, gerado_em: '2026-12-15T12:00:00Z', gerado_por_nome: 'Admin Teste',
    recebedor: { nome: 'Mercadinhos Prev', cidade: 'Brasilia', chave: '12345678000195' } })
  expect(arquivo).toBe('cobranca-2026-12-15.pdf')
  const texto = doc.output()
  for (const t of ['Relatório de cobrança', 'Ana', 'Bruno', 'Coca-Cola 350ml', 'Pipoca Bacon', 'Evento #1 em 01/12/2026',
    '13,20', 'Total geral cobrado: R$', '24,20', '000201TESTEPIX']) {
    expect(texto).toContain(t)
  }
  expect(texto).not.toContain('Água')  // pagou no caixa não entra como produto cobrado
})

test('Pix do grupo da pessoa sai uma vez só, com o total', async () => {
  const px = { valor: 18.7, codigo: '000201GRUPOUNICO', identificador: 'EPGabc', grupo_id: 'g1', desatualizado: false }
  const lista = [ev('o5', 'p1', 'Ana', '2026-12-01T10:00:00Z', [COCA], { pix: { ...px, valor_parte: 13.2 } }),
    ev('o6', 'p1', 'Ana', '2026-12-02T10:00:00Z', [PIPOCA], { pix: { ...px, valor_parte: 5.5 } })]
  expect(montarRelatorio(lista).total).toBeCloseTo(18.7)
  const texto = (await montarPdf({ pendencias: lista, gerado_em: '2026-12-15T12:00:00Z' })).doc.output()
  expect(texto.split('000201GRUPOUNICO').length - 1).toBe(1)
  expect(texto).toContain('para 2 cobranças')
})
