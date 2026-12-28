import { act, render, screen, waitFor } from '@testing-library/react'
import { Miniatura } from '../componentes/Midia'
import { ADMIN, renderizar } from './apoio'

const CAMINHO = '/pessoas/p1/midia/foto'
const fotoOk = () => ({ ok: true, status: 200, blob: async () => new Blob(['x']) })

afterEach(() => { delete global.IntersectionObserver })

test('pede a foto pequena e, ao voltar à tela, não baixa de novo; foto trocada baixa a nova', async () => {
  global.fetch = vi.fn(async () => fotoOk())
  let r = render(<Miniatura caminho={CAMINHO} v="a1" />)
  await screen.findByAltText('Foto da pessoa')
  expect(global.fetch.mock.calls[0][0]).toMatch(/\/pessoas\/p1\/midia\/foto\?mini=true&v=a1$/)
  r.unmount(); r = render(<Miniatura caminho={CAMINHO} v="a1" />)
  await screen.findByAltText('Foto da pessoa')
  expect(global.fetch).toHaveBeenCalledTimes(1)
  r.unmount(); render(<Miniatura caminho={CAMINHO} v="b2" />)
  await screen.findByAltText('Foto da pessoa')
  expect(global.fetch).toHaveBeenCalledTimes(2)
})

test('só baixa quando aparece na tela e cancela o download ao sair', async () => {
  let aparecer
  global.IntersectionObserver = class { constructor(f) { aparecer = () => f([{ isIntersecting: true }]) } observe() {} disconnect() {} }
  global.fetch = vi.fn(() => new Promise(() => {}))
  const r = render(<Miniatura caminho={CAMINHO} v="a1" />)
  expect(global.fetch).not.toHaveBeenCalled()
  act(() => aparecer())
  await waitFor(() => expect(global.fetch).toHaveBeenCalledTimes(1))
  const { signal } = global.fetch.mock.calls[0][1]
  expect(signal.aborted).toBe(false)
  r.unmount()
  expect(signal.aborted).toBe(true)
})

test.each([['/ocorrencias'], ['/ocorrencias?aba=identificar'], ['/pessoas']])('%s mostra Carregando enquanto os dados não chegam', async (rota) => {
  const u = { ...ADMIN, modelo_prevencao: 'novo', permissoes: ['ocorrencias', 'sindicos', 'pessoas', 'cobranca'] }
  global.fetch = vi.fn((url) => (/auth\/eu|menu\/ordem/.test(url)
    ? Promise.resolve({ ok: true, status: 200, json: async () => (url.includes('eu') ? u : { grupos: [] }) }) : new Promise(() => {})))
  renderizar(rota, { logadoComo: u })
  await screen.findByRole('tablist')
  expect(screen.getAllByRole('status')[0]).toHaveTextContent('Carregando…')
})
