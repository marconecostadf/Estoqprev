import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ADMIN, renderizar, simularApi } from './apoio'

function backend() {
  let p = { percentual_custo: 60, prazo_alerta_validade_dias: 30, dias_alerta_importacao: 2, percentual_acrescimo_cobranca: 10, dias_apagar_midia: 90, endereco_cameras: '' }
  return simularApi({
    'GET /auth/eu': () => [200, ADMIN],
    'GET /parametros/custo-exemplo': (_, caminho) => {
      const v = Number(new URLSearchParams(caminho.split('?')[1]).get('valor_venda'))
      return [200, { valor_venda: v, percentual_custo: p.percentual_custo, custo: Math.round(v * p.percentual_custo) / 100 }]
    },
    'GET /parametros': () => [200, p],
    'PUT /parametros': (c) => {
      if (![30, 40].includes(c.prazo_alerta_validade_dias)) return [422, { detail: 'O prazo de alerta de validade deve ser 30 ou 40 dias.' }]
      if (!(c.percentual_custo > 0 && c.percentual_custo <= 100)) return [422, { detail: 'O percentual de custo deve ser maior que 0 e no máximo 100.' }]
      p = { ...p, ...c }
      return [200, p]
    },
  })
}

test('mostra os valores padrão e o exemplo 15,99 -> R$ 9,59', async () => {
  backend()
  renderizar('/parametros', { logadoComo: ADMIN })
  expect(await screen.findByDisplayValue('60')).toBeInTheDocument()
  expect(screen.getByLabelText('Prazo de alerta de validade')).toHaveValue('30')
  expect(await screen.findByTestId('custo-exemplo')).toHaveTextContent('R$ 9,59')
})

test('o prazo de alerta só oferece 30 ou 40 dias', async () => {
  backend()
  renderizar('/parametros', { logadoComo: ADMIN })
  const sel = await screen.findByLabelText('Prazo de alerta de validade')
  expect([...sel.options].map((o) => o.value)).toEqual(['30', '40'])
})

test('alterar e salvar parâmetros envia os valores e confirma', async () => {
  const chamadas = backend()
  renderizar('/parametros', { logadoComo: ADMIN })
  const pct = await screen.findByLabelText(/Percentual do custo/)
  await userEvent.clear(pct)
  await userEvent.type(pct, '55,5')
  await userEvent.selectOptions(screen.getByLabelText('Prazo de alerta de validade'), '40')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar parâmetros' }))
  expect(await screen.findByRole('status')).toHaveTextContent('Parâmetros salvos.')
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo).toEqual({ percentual_custo: 55.5, prazo_alerta_validade_dias: 40, dias_alerta_importacao: 2, percentual_acrescimo_cobranca: 10, dias_apagar_midia: 90, semelhanca_minima: 75, dias_apagar_nao_identificado: 180, usar_vencidos_central: true, pix_chave: '', pix_nome: '', pix_cidade: '' })
})

test('percentual inválido mostra o erro do servidor', async () => {
  backend()
  renderizar('/parametros', { logadoComo: ADMIN })
  const pct = await screen.findByLabelText(/Percentual do custo/)
  await userEvent.clear(pct)
  await userEvent.type(pct, '150')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar parâmetros' }))
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('no máximo 100'))
})

test('opção de usar vencidos do central vem marcada e pode ser desmarcada', async () => {
  const chamadas = backend()
  renderizar('/parametros', { logadoComo: ADMIN })
  const caixa = await screen.findByLabelText(/Usar produtos vencidos do estoque central/)
  expect(caixa).toBeChecked()
  await userEvent.click(caixa)
  await userEvent.click(screen.getByRole('button', { name: 'Salvar parâmetros' }))
  await screen.findByRole('status')
  expect(chamadas.find((c) => c.metodo === 'PUT').corpo.usar_vencidos_central).toBe(false)
})

test('Pix da cobrança: chave, nome e cidade de quem recebe vão para o servidor', async () => {
  const chamadas = backend()
  renderizar('/parametros', { logadoComo: ADMIN })
  await userEvent.type(await screen.findByLabelText(/Chave Pix de quem recebe/), '12.345.678/0001-95')
  await userEvent.type(screen.getByLabelText(/Nome de quem recebe/), 'Mercadinhos Prev')
  await userEvent.type(screen.getByLabelText(/Cidade de quem recebe/), 'Brasília')
  await userEvent.click(screen.getByRole('button', { name: 'Salvar parâmetros' }))
  await screen.findByRole('status')
  const corpo = chamadas.find((c) => c.metodo === 'PUT').corpo
  expect([corpo.pix_chave, corpo.pix_nome, corpo.pix_cidade]).toEqual(['12.345.678/0001-95', 'Mercadinhos Prev', 'Brasília'])
})
