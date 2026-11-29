const BASE = (import.meta.env.VITE_API_URL || '') + '/api'
const CHAVE_TOKEN = 'estoqprev_token'

export const token = {
  ler: () => localStorage.getItem(CHAVE_TOKEN),
  salvar: (t) => localStorage.setItem(CHAVE_TOKEN, t),
  apagar: () => localStorage.removeItem(CHAVE_TOKEN),
}

export class ErroApi extends Error {
  constructor(status, mensagem) {
    super(mensagem)
    this.status = status
  }
}

function mensagemDe(corpo, status) {
  const d = corpo && corpo.detail
  if (typeof d === 'string') return d
  if (Array.isArray(d)) return 'Dados inválidos: verifique os campos preenchidos.'
  if (status === 0) return 'Sem conexão com o servidor.'
  return 'Ocorreu um erro. Tente novamente.'
}

export async function api(caminho, { metodo = 'GET', corpo } = {}) {
  const headers = { 'Content-Type': 'application/json' }
  const t = token.ler()
  if (t) headers.Authorization = `Bearer ${t}`
  let resp
  try {
    resp = await fetch(BASE + caminho, { method: metodo, headers, body: corpo ? JSON.stringify(corpo) : undefined })
  } catch {
    throw new ErroApi(0, 'Sem conexão com o servidor.')
  }
  const dados = await resp.json().catch(() => null)
  if (!resp.ok) {
    if (resp.status === 401 && caminho !== '/auth/login') window.dispatchEvent(new Event('estoqprev:sessao-expirada'))
    throw new ErroApi(resp.status, mensagemDe(dados, resp.status))
  }
  return dados
}
