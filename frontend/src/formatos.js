export const real = (v) => (v == null ? '—' : Number(v).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' }))
export const dataBR = (iso) => (iso ? iso.slice(0, 10).split('-').reverse().join('/') : 'Sem validade')
export const dataHora = (d) => (d ? new Date(d).toLocaleString('pt-BR') : '—')
export const numeroBR = (t) => Number(String(t).replace(/\./g, '').replace(',', '.'))

// Só os dois primeiros nomes do operador (08/12/2026). Partícula de ligação vai com o nome seguinte:
// "João da Silva Santos" -> "João da Silva". A API já manda assim nos registros; aqui é para o nome do usuário.
const LIGACOES = new Set(['da', 'de', 'do', 'das', 'dos', 'e', 'di', 'du', 'del'])
export function doisNomes(nome) {
  if (typeof nome !== 'string') return nome
  const partes = nome.trim().split(/\s+/)
  if (partes.length <= 2) return partes.join(' ')
  const saida = [partes[0]]
  for (const p of partes.slice(1)) {
    saida.push(p)
    if (!LIGACOES.has(p.toLowerCase())) break
  }
  return saida.join(' ')
}

// Máscara do telefone da pessoa (16/12/2026): (61) 99999-9999 para celular, (61) 3333-4444 para fixo.
// Guarda só até 11 dígitos (DDD + número); um "55" do país na frente é tirado.
export function mascaraTelefone(texto) {
  let d = String(texto || '').replace(/\D/g, '')
  if (d.length > 11 && d.startsWith('55')) d = d.slice(2)
  d = d.slice(0, 11)
  if (!d) return ''
  if (d.length <= 2) return `(${d}`
  const ddd = d.slice(0, 2), n = d.slice(2)
  if (n.length <= 4) return `(${ddd}) ${n}`
  const corte = n.length === 9 ? 5 : 4
  return `(${ddd}) ${n.slice(0, corte)}-${n.slice(corte)}`
}

// Mensagem depois do Transferir. Do estoque central, vai para a Separação e envio (27/12/2026).
export function avisoTransferencia(t) {
  if (!t.pendente) return `Transferido: ${t.quantidade} un de ${t.produto_nome}, de ${t.origem_nome} para ${t.destino_nome}.`
  const mudou = (t.separacao_ajustada || []).map((m) => `${m.mercadinho_nome}: separação da lista ${m.de} → ${m.para}${m.para_compra ? `, +${m.para_compra} a comprar` : ''}`)
  return `Na Separação e envio: ${t.quantidade} un de ${t.produto_nome} para ${t.destino_nome}. Só conta como transferido quando for enviado.${mudou.length ? ` ${mudou.join('; ')}.` : ''}`
}
