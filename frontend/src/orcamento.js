// Contas do orçamento na tela (23/12/2026): o produto aparece pelo valor real de venda × quantidade; o acréscimo dos
// Parâmetros aparece só no fim, como "Taxa de serviço". Valor total = Subtotal + Taxa de serviço, e é sempre o mesmo
// valor cobrado (preco_cobrado, arredondado por unidade no back-end).
const centavos = (v) => Math.round(v * 100) / 100
const soma = (itens, preco) => centavos(itens.reduce((t, i) => t + i.quantidade * preco(i), 0))

export const valorReal = (i) => centavos(i.quantidade * (i.preco_venda || 0))

/** `total` só é informado quando já vem gravado no orçamento; senão é calculado pelos itens. */
export function contasOrcamento(itens, total) {
  const levou = itens.filter((i) => i.tipo !== 'pago')
  const pagos = itens.filter((i) => i.tipo === 'pago')
  const valorLevou = soma(levou, (i) => i.preco_venda || 0)
  const abatido = soma(pagos, (i) => i.preco_venda || 0)
  const cobrado = total ?? Math.max(centavos(soma(levou, (i) => i.preco_cobrado ?? i.preco_venda ?? 0) - abatido), 0)
  const subtotal = Math.max(centavos(valorLevou - abatido), 0)
  return { valorLevou, abatido, subtotal, taxa: centavos(cobrado - subtotal), total: cobrado }
}
