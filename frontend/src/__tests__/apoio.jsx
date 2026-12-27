import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'
import App from '../App'
import { AuthProvider } from '../auth'

export const ADMIN = { id: 'a1', nome: 'Admin Teste', login: 'admin', perfil_id: 'administrador', perfil_nome: 'Administrador',
  permissoes: ['funcionarios', 'perfis', 'mercadinhos', 'parametros', 'auditoria'] }
export const COMPRADOR = { id: 'c1', nome: 'Comprador Teste', login: 'comp', perfil_id: 'operador_mercadinho', perfil_nome: 'Operador de mercadinho', permissoes: [] }

// Simula o backend: rotas = { 'GET /auth/eu': (corpo) => [status, json] }
export function simularApi(rotas) {
  const chamadas = []
  global.fetch = vi.fn(async (url, opts = {}) => {
    const caminho = url.replace(/^.*\/api/, '')
    const metodo = opts.method || 'GET'
    const corpo = opts.body instanceof FormData ? Object.fromEntries(opts.body.entries()) : opts.body ? JSON.parse(opts.body) : undefined
    chamadas.push({ metodo, caminho, corpo })
    const chave = Object.keys(rotas).find((k) => {
      const [m, c] = k.split(' ')
      return m === metodo && (c === caminho || caminho.startsWith(c + '?'))
    })
    const [status, json] = chave ? await rotas[chave](corpo, caminho) : [404, { detail: 'não encontrado' }]
    return { ok: status < 400, status, json: async () => json, blob: async () => new Blob(['img'], { type: 'image/png' }) }
  })
  return chamadas
}

export function renderizar(rota = '/', { logadoComo } = {}) {
  if (logadoComo) localStorage.setItem('estoqprev_token', 'tok')
  return render(
    <MemoryRouter initialEntries={[rota]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AuthProvider><App /></AuthProvider>
    </MemoryRouter>,
  )
}
