import { act, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, vi } from 'vitest'
import { ADMIN, renderizar, simularApi } from './apoio'

const UA = window.navigator.userAgent
function api() { simularApi({ 'GET /auth/eu': () => [200, ADMIN], 'GET /dashboard': () => [200, {}] }) }
afterEach(() => {
  Object.defineProperty(window.navigator, 'userAgent', { value: UA, configurable: true })
  delete window.matchMedia
  localStorage.clear()
})

test('quem não instalou vê o cartão; o botão abre o pedido de instalação do navegador', async () => {
  api()
  renderizar('/', { logadoComo: ADMIN })
  expect(await screen.findByTestId('instalar-app')).toHaveTextContent('Instale o EstoqPrev no seu celular')
  const pedido = new Event('beforeinstallprompt')
  pedido.prompt = vi.fn()
  pedido.userChoice = Promise.resolve({ outcome: 'accepted' })
  await act(async () => { window.dispatchEvent(pedido) })
  await userEvent.click(screen.getByRole('button', { name: 'Instalar o app' }))
  expect(pedido.prompt).toHaveBeenCalled()
  await act(async () => {})
  expect(screen.queryByTestId('instalar-app')).not.toBeInTheDocument()
})

test('sem pedido do navegador, o botão mostra o passo a passo', async () => {
  api()
  renderizar('/', { logadoComo: ADMIN })
  await userEvent.click(await screen.findByRole('button', { name: 'Instalar o app' }))
  expect(screen.getByTestId('passos-instalar')).toHaveTextContent('Instalar app')
})

test('no iPhone mostra as instruções do Safari', async () => {
  Object.defineProperty(window.navigator, 'userAgent', { value: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)', configurable: true })
  api()
  renderizar('/', { logadoComo: ADMIN })
  expect(await screen.findByTestId('passos-instalar')).toHaveTextContent('Adicionar à Tela de Início')
  expect(screen.queryByRole('button', { name: 'Instalar o app' })).not.toBeInTheDocument()
})

test('aberto como app instalado, o cartão não aparece; "Agora não" esconde', async () => {
  window.matchMedia = (q) => ({ matches: q === '(display-mode: standalone)' })
  api()
  renderizar('/', { logadoComo: ADMIN })
  await screen.findByText(/Olá/)
  expect(screen.queryByTestId('instalar-app')).not.toBeInTheDocument()
})

test('"Agora não" esconde por 7 dias', async () => {
  api()
  renderizar('/', { logadoComo: ADMIN })
  await userEvent.click(await screen.findByRole('button', { name: 'Agora não' }))
  expect(screen.queryByTestId('instalar-app')).not.toBeInTheDocument()
  expect(Number(localStorage.getItem('estoqprev_instalar_adiado_ate'))).toBeGreaterThan(Date.now())
})
