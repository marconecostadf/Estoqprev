import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import CampoData, { paraIso, paraTela } from '../componentes/CampoData'

function Teste({ inicial = '' }) {
  const [v, setV] = useState(inicial)
  return (<><label htmlFor="d">Validade</label><CampoData id="d" value={v} onChange={setV} /><output data-testid="valor">{v}</output></>)
}

test('digita a data pelo teclado com as barras automáticas', async () => {
  render(<Teste />)
  const campo = screen.getByLabelText('Validade')
  await userEvent.type(campo, '05032027')
  expect(campo).toHaveValue('05/03/2027')
  expect(screen.getByTestId('valor')).toHaveTextContent('2027-03-05')
})

test('data impossível avisa e não vale', async () => {
  render(<Teste />)
  await userEvent.type(screen.getByLabelText('Validade'), '31022027')
  expect(screen.getByRole('alert')).toHaveTextContent('Data inválida')
  expect(screen.getByTestId('valor')).toHaveTextContent('')
})

test('mostra a data vinda de fora e tem o botão do calendário', () => {
  render(<Teste inicial="2027-12-25" />)
  expect(screen.getByLabelText('Validade')).toHaveValue('25/12/2027')
  expect(screen.getByRole('button', { name: 'Abrir calendário' })).toBeInTheDocument()
})

test('conversões', () => {
  expect(paraIso('29/02/2028')).toBe('2028-02-29')
  expect(paraIso('29/02/2027')).toBe('')
  expect(paraTela('2027-01-09')).toBe('09/01/2027')
})
