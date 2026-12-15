// Relatório da cobrança em lote em PDF (pedido do Marcone, 15/12/2026): por pessoa, cada evento (ocorrência) com a
// data, os produtos, as quantidades, os valores e o total; no fim, o total geral cobrado.
import { real } from './formatos'

const dataHora = (d) => (d ? new Date(d).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : '—')

const nomeDe = (o) => o.pessoa_nome || 'Pessoa não identificada'

// Agrupa as pendências cobradas por pessoa, na ordem do nome, e os eventos pela data.
export function montarRelatorio(pendencias) {
  const por = new Map()
  for (const o of pendencias) {
    const chave = o.pessoa_id || o.id
    if (!por.has(chave)) por.set(chave, { nome: nomeDe(o), apartamento: o.pessoa_apartamento, telefone: o.pessoa_telefone, eventos: [] })
    por.get(chave).eventos.push(o)
  }
  const pessoas = [...por.values()].sort((a, b) => {
    const sa = a.nome === 'Pessoa não identificada', sb = b.nome === 'Pessoa não identificada'
    return sa !== sb ? (sa ? 1 : -1) : a.nome.localeCompare(b.nome, 'pt-BR', { sensitivity: 'base' })
  })
  for (const p of pessoas) {
    p.eventos.sort((a, b) => String(a.evento_em || '').localeCompare(String(b.evento_em || '')))
    p.total = p.eventos.reduce((t, o) => t + valorCobrado(o), 0)
  }
  return { pessoas, total: pessoas.reduce((t, p) => t + p.total, 0) }
}

export const valorCobrado = (o) => (o.pix && !o.pix.desatualizado ? (o.pix.valor_parte ?? o.pix.valor) : o.saldo)

export function linhasDoEvento(o) {
  return o.itens.filter((i) => i.tipo !== 'pago').map((i) => {
    const preco = i.preco_cobrado ?? i.preco_venda ?? 0
    return [i.produto_nome, String(i.quantidade), real(preco), real(i.quantidade * preco)]
  })
}

export async function montarPdf({ pendencias, gerado_em, gerado_por_nome, recebedor }) {
  const [{ jsPDF }, { default: autoTable }] = await Promise.all([import('jspdf'), import('jspdf-autotable')])
  const doc = new jsPDF({ unit: 'mm', format: 'a4' })
  const rel = montarRelatorio(pendencias)
  const larg = doc.internal.pageSize.getWidth()
  let y = 16
  doc.setFontSize(15); doc.text('Relatório de cobrança', 14, y)
  doc.setFontSize(9); y += 6
  doc.text(`Gerado em ${dataHora(gerado_em)}${gerado_por_nome ? ` por ${gerado_por_nome}` : ''}`, 14, y); y += 5
  if (recebedor?.nome) { doc.text(`Pix para ${recebedor.nome} (${recebedor.cidade}) · chave ${recebedor.chave}`, 14, y); y += 5 }
  doc.text(`${rel.pessoas.length} pessoa(s) · ${pendencias.length} evento(s) · baixa manual`, 14, y); y += 4

  const novaPagina = (alt) => { if (y + alt > doc.internal.pageSize.getHeight() - 14) { doc.addPage(); y = 16 } }
  for (const p of rel.pessoas) {
    novaPagina(24)
    y += 6
    doc.setFontSize(12); doc.text(p.nome, 14, y)
    doc.setFontSize(9)
    const info = [p.apartamento && `apto ${p.apartamento}`, p.telefone].filter(Boolean).join(' · ')
    if (info) doc.text(info, larg - 14, y, { align: 'right' })
    for (const o of p.eventos) {
      novaPagina(20)
      y += 5
      doc.setFontSize(9)
      doc.text(`Evento${o.ocorrencia_numero ? ` #${o.ocorrencia_numero}` : ''} em ${dataHora(o.evento_em)} · ${o.mercadinho_nome || ''}`, 14, y)
      const pe = []
      if (o.valor_abatido > 0) pe.push([{ content: 'Pagou no caixa', colSpan: 3 }, { content: `- ${real(o.valor_abatido)}`, styles: { halign: 'right' } }])
      if (o.pago > 0) pe.push([{ content: 'Já recebido', colSpan: 3 }, { content: `- ${real(o.pago)}`, styles: { halign: 'right' } }])
      pe.push([{ content: 'Valor cobrado', colSpan: 3, styles: { fontStyle: 'bold' } }, { content: real(valorCobrado(o)), styles: { fontStyle: 'bold', halign: 'right' } }])
      autoTable(doc, {
        startY: y + 2, head: [['Produto', ...['Qtd', 'Preço', 'Valor'].map((t) => ({ content: t, styles: { halign: 'right' } }))]], body: linhasDoEvento(o), foot: pe,
        theme: 'grid', styles: { fontSize: 8, cellPadding: 1.2 }, headStyles: { fillColor: [33, 33, 33] },
        footStyles: { fillColor: [245, 245, 245], textColor: 20 }, showFoot: 'lastPage',
        columnStyles: { 1: { halign: 'right', cellWidth: 14 }, 2: { halign: 'right', cellWidth: 26 }, 3: { halign: 'right', cellWidth: 28 } },
        margin: { left: 14, right: 14 },
      })
      y = doc.lastAutoTable.finalY
      if (o.pix && !o.pix.desatualizado && !o.pix.grupo_id) {
        const cod = doc.splitTextToSize(`Pix copia e cola (${o.pix.identificador}): ${o.pix.codigo}`, larg - 28)
        novaPagina(cod.length * 3.5 + 4)
        doc.setFontSize(7); y += 4; doc.text(cod, 14, y); y += (cod.length - 1) * 3
      }
    }
    // Pix único das cobranças da pessoa (grupo): sai uma vez só, depois dos eventos
    const vistos = new Set()
    for (const o of p.eventos) {
      if (!o.pix?.grupo_id || o.pix.desatualizado || vistos.has(o.pix.grupo_id)) continue
      vistos.add(o.pix.grupo_id)
      const n = p.eventos.filter((x) => x.pix?.grupo_id === o.pix.grupo_id).length
      const cod = doc.splitTextToSize(`Pix único de ${real(o.pix.valor)} para ${n} cobranças (${o.pix.identificador}): ${o.pix.codigo}`, larg - 28)
      novaPagina(cod.length * 3.5 + 6)
      doc.setFontSize(7); y += 5; doc.text(cod, 14, y); y += (cod.length - 1) * 3
    }
    novaPagina(8)
    y += 5
    doc.setFontSize(10); doc.text(`Total de ${p.nome}: ${real(p.total)}`, larg - 14, y, { align: 'right' })
    y += 3; doc.setDrawColor(200); doc.line(14, y, larg - 14, y)
  }
  novaPagina(12)
  y += 9
  doc.setFontSize(13); doc.text(`Total geral cobrado: ${real(rel.total)}`, larg - 14, y, { align: 'right' })
  const dia = String(gerado_em || new Date().toISOString()).slice(0, 10)
  return { doc, arquivo: `cobranca-${dia}.pdf` }
}

export async function baixarRelatorioCobranca(dados) {
  const { doc, arquivo } = await montarPdf(dados)
  doc.save(arquivo)
}
