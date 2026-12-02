export const real = (v) => (v == null ? '—' : Number(v).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' }))
export const dataBR = (iso) => (iso ? iso.slice(0, 10).split('-').reverse().join('/') : 'Sem validade')
export const dataHora = (d) => (d ? new Date(d).toLocaleString('pt-BR') : '—')
export const numeroBR = (t) => Number(String(t).replace(/\./g, '').replace(',', '.'))
