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
