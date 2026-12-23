// Relatório de conferência para o cliente (pedido do Marcone, 23/12/2026): os produtos, o valor total e a data e hora
// da ocorrência, em PDF, para enviar pelo WhatsApp. Não é cobrança: não leva Pix, foto nem dados internos.
// As contas são as mesmas da tela do orçamento: valor real de venda, Subtotal, Taxa de serviço e Valor total.
import { real } from './formatos'
import { contasOrcamento, valorReal } from './orcamento'

const partes = (iso) => {
  const d = new Date(iso)
  return { dia: d.toLocaleDateString('pt-BR'), hora: d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) }
}
export const quando = (iso) => { const { dia, hora } = partes(iso); return `${dia} às ${hora}` }

// Junta as linhas repetidas do mesmo produto (ex.: da conferência e lançado à mão).
function juntar(itens) {
  const por = new Map()
  for (const i of itens) {
    const k = `${i.produto_codigo ?? i.produto_nome}:${i.preco_venda}`
    por.set(k, por.has(k) ? { ...por.get(k), quantidade: por.get(k).quantidade + i.quantidade, quantidade_paga: (por.get(k).quantidade_paga || 0) + (i.quantidade_paga || 0) } : { ...i })
  }
  return [...por.values()]
}

/** O que já foi pago sai indicado no próprio produto: no caixa, marcado como pago depois ou com a dívida quitada. */
export function situacaoPago(i, quitado) {
  if (i.tipo === 'pago') return 'Foi pago no caixa'
  const pagas = quitado ? i.quantidade : i.quantidade_paga || 0
  if (!pagas) return ''
  return pagas >= i.quantidade ? 'Foi pago' : `${pagas} de ${i.quantidade} foi pago`
}

/** `total`, `pago` e `quitado` só vêm no orçamento já fechado. */
export function montarConferencia({ ocorrencia, pessoa, itens, total, pago = 0, quitado = false }) {
  const linhas = [...juntar(itens.filter((i) => i.tipo !== 'pago')), ...juntar(itens.filter((i) => i.tipo === 'pago'))]
  return {
    numero: ocorrencia.numero, data_hora: ocorrencia.data_hora, mercadinho: ocorrencia.mercadinho_nome,
    nome: pessoa?.nome || null, apartamento: pessoa?.apartamento || null, responsavel: pessoa?.responsavel_nome || null,
    telefone: pessoa?.responsavel_telefone || pessoa?.telefone || null,
    itens: linhas.map((i) => ({ ...i, situacao: situacaoPago(i, quitado) })),
    contas: contasOrcamento(itens, total), pago,
  }
}

const falta = (c) => Math.max(c.contas.total - c.pago, 0)

export function mensagemConferencia(c) {
  const ola = c.responsavel || c.nome
  return `Olá${ola ? `, ${ola}` : ''}! Segue o relatório para sua conferência${c.responsavel && c.nome ? `, sobre ${c.nome}` : ''}.\n`
    + `Ocorrência de ${quando(c.data_hora)} (${c.mercadinho}):\n`
    + `${c.itens.map((i) => `• ${i.quantidade}x ${i.produto_nome}${i.situacao ? ` (${i.situacao.toLowerCase()})` : ''}`).join('\n')}\n`
    + `Valor total: ${real(c.contas.total)}.${c.pago > 0 ? ` Já pago: ${real(c.pago)}. Falta pagar: ${real(falta(c))}.` : ''}\n`
    + 'Se algo não estiver certo, responda esta mensagem.'
}

export const linksWhatsApp = (telefone, texto) => {
  const fone = String(telefone || '').replace(/\D/g, '')
  const t = encodeURIComponent(texto)
  return { whatsapp_url: `https://wa.me/${fone}?text=${t}`, whatsapp_web_url: `https://web.whatsapp.com/send?${fone ? `phone=${fone}&` : ''}text=${t}` }
}

export const carregarPdf = () => Promise.all([import('jspdf'), import('jspdf-autotable')])

export async function pdfConferencia(c, geradoEm = new Date()) {
  const [{ jsPDF }, { default: autoTable }] = await carregarPdf()
  const doc = new jsPDF({ unit: 'mm', format: 'a4' })
  const larg = doc.internal.pageSize.getWidth()
  let y = 20
  doc.setFontSize(17); doc.text('Relatório de conferência', 14, y); y += 9
  doc.setFontSize(11)
  const linha = (rotulo, valor) => {
    if (!valor) return
    doc.setFont('helvetica', 'bold'); doc.text(rotulo, 14, y)
    doc.setFont('helvetica', 'normal')
    const v = doc.splitTextToSize(String(valor), larg - 14 - 68)
    doc.text(v, 68, y); y += 6 * v.length
  }
  linha('Data e hora da ocorrência', quando(c.data_hora))
  linha('Mercadinho', c.mercadinho)
  linha('Ocorrência', c.numero ? `#${c.numero}` : null)
  linha('Cliente', [c.nome, c.apartamento && `apto ${c.apartamento}`].filter(Boolean).join(' · '))
  linha('Responsável', c.responsavel)

  const dir = (content, extra) => ({ content, styles: { halign: 'right', ...extra } })
  const pe = []
  const conta = (rotulo, valor, forte) => {
    const e = { fontStyle: forte ? 'bold' : 'normal', ...(forte ? { fontSize: 12 } : {}) }
    pe.push([{ content: rotulo, colSpan: 4, styles: e }, dir(valor, e)])
  }
  conta('Subtotal', real(c.contas.subtotal))
  if (c.contas.taxa) conta('Taxa de serviço', real(c.contas.taxa))
  conta('Valor total', real(c.contas.total), true)
  if (c.pago > 0) {
    conta('Já pago', real(c.pago))
    conta('Falta pagar', real(falta(c)), true)
  }
  autoTable(doc, {
    startY: y + 2,
    head: [['Produto', 'Situação', dir('Qtd'), dir('Preço'), dir('Valor')]],
    body: c.itens.map((i) => [i.produto_nome, { content: i.situacao, styles: { textColor: [22, 101, 52], fontStyle: 'bold' } },
      String(i.quantidade), real(i.preco_venda || 0), `${i.tipo === 'pago' ? '- ' : ''}${real(valorReal(i))}`]),
    foot: pe, showFoot: 'lastPage', theme: 'grid', styles: { fontSize: 10, cellPadding: 2 },
    headStyles: { fillColor: [33, 33, 33] }, footStyles: { fillColor: [245, 245, 245], textColor: 20 },
    columnStyles: { 1: { cellWidth: 38 }, 2: { halign: 'right', cellWidth: 13 }, 3: { halign: 'right', cellWidth: 25 }, 4: { halign: 'right', cellWidth: 28 } },
    margin: { left: 14, right: 14 },
  })
  y = doc.lastAutoTable.finalY + 8
  if (y > doc.internal.pageSize.getHeight() - 20) { doc.addPage(); y = 20 }
  doc.setFontSize(9); doc.setTextColor(90)
  doc.text('Documento somente para conferência. Se algo não estiver certo, responda pelo WhatsApp.', 14, y)
  doc.text(`Gerado em ${quando(geradoEm)}`, 14, y + 5)
  const arquivo = `conferencia${c.numero ? `-${c.numero}` : ''}-${partes(c.data_hora).dia.split('/').reverse().join('-')}.pdf`
  return { doc, arquivo }
}
