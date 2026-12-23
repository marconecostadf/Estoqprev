import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import Telefone from '../componentes/Telefone'
import { ADMIN, renderizar, simularApi } from './apoio'

const U = { ...ADMIN, permissoes: [...ADMIN.permissoes, 'pessoas', 'ocorrencias', 'sindicos', 'cobranca'] }

function conferir(area, quem, numero) {
  expect(within(area).getByRole('link', { name: `WhatsApp de ${quem}` })).toHaveAttribute('href', `https://wa.me/${numero}`)
  expect(within(area).getByRole('link', { name: `Ligar para ${quem}` })).toHaveAttribute('href', `tel:+${numero}`)
}

test('telefone: número na máscara e os dois ícones; sem número não mostra nada', () => {
  const { container, rerender } = render(<Telefone numero="61988887777" de="Ana" />)
  expect(container).toHaveTextContent('(61) 98888-7777')
  conferir(container, 'Ana', '5561988887777')
  rerender(<Telefone numero={null} de="Ana" />)
  expect(container).toBeEmptyDOMElement()
})

test('Pessoas: ícones no telefone da pessoa, do responsável e do síndico; o toque marca o contato, com Desfazer', async () => {
  const chamadas = simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /pessoas/p3': () => [200, {
      pessoa: { id: 'p3', rotulo: 'Bia', nome: 'Bia', telefone: '5561911112222', responsavel_nome: 'Maria', responsavel_telefone: '5561933334444',
        mercadinho_id: 'P', mercadinho_nome: 'Meridian', tem_foto: false, criado_em: '2026-12-01T10:00:00Z', criado_por_nome: 'Ana', outras_fotos: [] },
      orcamentos: [{ id: 'o1', situacao: 'pendente', unidades: 1, total: 5, saldo: 5 }], ocorrencias: [], sindico: { nome: 'João', telefone: '5561955556666' },
      envios_sindico: [{ id: 'e1', data: '2026-12-02T10:00:00Z', funcionario_nome: 'Ana', sindico_nome: 'João', sindico_telefone: '5561955556666', situacao: 'aguardando' }] }],
    'POST /pessoas/p3/contatos': (c) => [201, { marcado: true, contatos: [{ id: 'k1', canal: c.canal, data: '2026-12-23T20:00:00Z', funcionario_nome: 'Ana' }] }],
    'DELETE /pessoas/p3/contatos/k1': () => [200, { contatos: [] }],
    'GET /pessoas/p3/orcamento': () => [200, { id: 'o2', situacao: 'aberto', itens: [], total: 0 }],
  })
  renderizar('/pessoas?id=p3', { logadoComo: U })
  await screen.findByRole('heading', { name: 'Bia' })
  conferir(document.body, 'Bia', '5561911112222')
  conferir(document.body, 'Maria', '5561933334444')
  conferir(screen.getByTestId('envio-sindico'), 'João', '5561955556666')
  // o do síndico só abre: ele não é devedor
  await userEvent.click(within(screen.getByTestId('envio-sindico')).getByRole('link', { name: 'Ligar para João' }))
  expect(chamadas.some((c) => c.metodo === 'POST')).toBe(false)
  await userEvent.click(screen.getByRole('link', { name: 'Ligar para Bia' }))
  const marca = await screen.findByTestId('marca-contato')
  expect(marca).toHaveTextContent('Entrado em contato em')
  expect(marca).toHaveTextContent('telefone')
  await userEvent.click(within(marca).getByRole('button', { name: 'Desfazer' }))
  await waitFor(() => expect(screen.queryByTestId('marca-contato')).not.toBeInTheDocument())
  await userEvent.click(screen.getByRole('link', { name: 'WhatsApp de Maria' }))
  expect(await screen.findByTestId('marca-contato')).toHaveTextContent('WhatsApp')
})

test('Mercadinhos: ícones no telefone do síndico', async () => {
  simularApi({
    'GET /auth/eu': () => [200, U],
    'GET /mercadinhos': () => [200, [{ id: 'P', nome: 'Meridian', ativo: true, sindico_nome: 'João', sindico_telefone: '5561955556666' }]],
  })
  renderizar('/mercadinhos', { logadoComo: U })
  expect(await screen.findByText(/Síndico: João/)).toHaveTextContent('(61) 95555-6666')
  conferir(document.body, 'João', '5561955556666')
})
