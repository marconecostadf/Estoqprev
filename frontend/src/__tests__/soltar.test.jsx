import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import SoltarArquivo from '../componentes/SoltarArquivo'

describe('Área de arrastar e soltar', () => {
  it('aceita a foto solta na área e recusa outro tipo de arquivo', () => {
    const aoEscolher = vi.fn()
    render(<SoltarArquivo rotulo="Foto" accept="image/*" aoEscolher={aoEscolher} />)
    const area = screen.getByTestId('soltar-area')
    const foto = new File(['x'], 'camera.jpg', { type: 'image/jpeg' })
    fireEvent.dragOver(area, { dataTransfer: { files: [foto] } })
    expect(area.className).toContain('sobre')
    fireEvent.drop(area, { dataTransfer: { files: [foto] } })
    expect(aoEscolher).toHaveBeenCalledWith(foto)

    const pdf = new File(['x'], 'nota.pdf', { type: 'application/pdf' })
    fireEvent.drop(area, { dataTransfer: { files: [pdf] } })
    expect(aoEscolher).toHaveBeenCalledTimes(1)
    expect(screen.getByRole('alert').textContent).toContain('não é uma imagem')
  })
})
