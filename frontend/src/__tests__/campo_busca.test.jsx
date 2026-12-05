import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import CampoBusca from '../componentes/CampoBusca'

function Teste({ comLimpar }) {
  const [v, setV] = useState('')
  const [limpo, setLimpo] = useState(false)
  return (
    <>
      <CampoBusca aria-label="Busca" value={v} onChange={(e) => setV(e.target.value)} aoLimpar={comLimpar ? () => { setV(''); setLimpo(true) } : undefined} />
      {limpo && <p>limpou</p>}
    </>
  )
}

test('X aparece só com texto e esvazia pelo onChange', async () => {
  render(<Teste />)
  const campo = screen.getByLabelText('Busca')
  expect(screen.queryByRole('button', { name: 'Limpar busca' })).toBeNull()
  await userEvent.type(campo, 'abc')
  await userEvent.click(screen.getByRole('button', { name: 'Limpar busca' }))
  expect(campo).toHaveValue('')
  expect(campo).toHaveFocus()
})

test('X usa aoLimpar quando informado', async () => {
  render(<Teste comLimpar />)
  await userEvent.type(screen.getByLabelText('Busca'), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Limpar busca' }))
  expect(screen.getByLabelText('Busca')).toHaveValue('')
  expect(screen.getByText('limpou')).toBeInTheDocument()
})
