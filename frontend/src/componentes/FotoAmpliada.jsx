import { useEffect, useRef, useState } from 'react'
import { useArquivo } from './Midia'

const MIN = 1
const MAX = 6
const limitar = (z) => Math.min(MAX, Math.max(MIN, z))

/**
 * Foto em tela cheia com zoom (pedido 14/12/2026).
 * PC: roda do mouse aproxima, arrastar move, duplo clique alterna 1x/2,5x, setas trocam de foto, Esc fecha.
 * Celular: pinça com dois dedos aproxima, um dedo move, toque duplo alterna 1x/2,5x.
 * fotos: [{ caminho, nome }]; indice: foto aberta.
 */
export default function FotoAmpliada({ fotos, indice, aoTrocar, aoFechar }) {
  const foto = fotos[indice]
  const { url, falhou } = useArquivo(foto.caminho)
  const [zoom, setZoom] = useState(1)
  const [pos, setPos] = useState({ x: 0, y: 0 })
  const ponteiros = useRef(new Map())
  const gesto = useRef(null)
  const ultimoToque = useRef(0)

  const zerar = () => { setZoom(1); setPos({ x: 0, y: 0 }) }
  const aplicarZoom = (z) => { const n = limitar(z); setZoom(n); if (n === 1) setPos({ x: 0, y: 0 }) }
  const ir = (passo) => {
    const n = indice + passo
    if (n >= 0 && n < fotos.length) { zerar(); aoTrocar(n) }
  }

  useEffect(() => {
    const tecla = (e) => {
      if (e.key === 'Escape') aoFechar()
      else if (e.key === 'ArrowRight') ir(1)
      else if (e.key === 'ArrowLeft') ir(-1)
      else if (e.key === '+' || e.key === '=') setZoom((z) => limitar(z * 1.5))
      else if (e.key === '-') aplicarZoom(zoom / 1.5)
    }
    window.addEventListener('keydown', tecla)
    const rolagem = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { window.removeEventListener('keydown', tecla); document.body.style.overflow = rolagem }
  })

  const roda = (e) => aplicarZoom(zoom * (e.deltaY < 0 ? 1.2 : 1 / 1.2))
  const alternar = () => (zoom > 1 ? zerar() : setZoom(2.5))

  const distancia = () => {
    const [a, b] = [...ponteiros.current.values()]
    return Math.hypot(a.x - b.x, a.y - b.y)
  }
  const baixar = (e) => {
    e.currentTarget.setPointerCapture?.(e.pointerId)
    ponteiros.current.set(e.pointerId, { x: e.clientX, y: e.clientY })
    if (ponteiros.current.size === 2) gesto.current = { tipo: 'pinca', dist: distancia(), zoom }
    else gesto.current = { tipo: 'mover', x: e.clientX, y: e.clientY, pos }
    if (e.pointerType === 'touch' && ponteiros.current.size === 1) {
      const agora = Date.now()
      if (agora - ultimoToque.current < 300) { alternar(); ultimoToque.current = 0 } else ultimoToque.current = agora
    }
  }
  const mover = (e) => {
    if (!ponteiros.current.has(e.pointerId)) return
    ponteiros.current.set(e.pointerId, { x: e.clientX, y: e.clientY })
    const g = gesto.current
    if (!g) return
    if (g.tipo === 'pinca' && ponteiros.current.size === 2) aplicarZoom(g.zoom * (distancia() / g.dist))
    else if (g.tipo === 'mover' && zoom > 1) setPos({ x: g.pos.x + (e.clientX - g.x) / zoom, y: g.pos.y + (e.clientY - g.y) / zoom })
  }
  const soltar = (e) => {
    ponteiros.current.delete(e.pointerId)
    const resta = [...ponteiros.current.values()][0]
    gesto.current = resta ? { tipo: 'mover', x: resta.x, y: resta.y, pos } : null
  }

  return (
    <div className="foto-ampliada" role="dialog" aria-modal="true" aria-label={`Foto ampliada: ${foto.nome}`}>
      <div className="foto-ampliada-barra">
        <span className="foto-ampliada-nome">{fotos.length > 1 ? `${indice + 1} de ${fotos.length} · ` : ''}{foto.nome}</span>
        <button type="button" onClick={() => aplicarZoom(zoom / 1.5)} disabled={zoom <= MIN} aria-label="Diminuir zoom">−</button>
        <span className="foto-ampliada-zoom" data-testid="zoom">{Math.round(zoom * 100)}%</span>
        <button type="button" onClick={() => setZoom((z) => limitar(z * 1.5))} disabled={zoom >= MAX} aria-label="Aumentar zoom">+</button>
        <button type="button" onClick={zerar} disabled={zoom === 1} aria-label="Tamanho original">1:1</button>
        <button type="button" className="foto-ampliada-fechar" onClick={aoFechar} aria-label="Fechar foto">✕</button>
      </div>
      <div className="foto-ampliada-area" onWheel={roda} onDoubleClick={alternar}
        onPointerDown={baixar} onPointerMove={mover} onPointerUp={soltar} onPointerCancel={soltar}
        style={{ cursor: zoom > 1 ? 'grab' : 'zoom-in' }}>
        {falhou ? <div className="midia-vazia">Sem foto</div>
          : !url ? <div className="midia-vazia">Carregando…</div>
          : <img src={url} alt={foto.nome} draggable={false}
              style={{ transform: `scale(${zoom}) translate(${pos.x}px, ${pos.y}px)` }} />}
      </div>
      {fotos.length > 1 && (
        <>
          <button type="button" className="foto-ampliada-seta esq" onClick={() => ir(-1)} disabled={indice === 0} aria-label="Foto anterior">‹</button>
          <button type="button" className="foto-ampliada-seta dir" onClick={() => ir(1)} disabled={indice === fotos.length - 1} aria-label="Próxima foto">›</button>
        </>
      )}
    </div>
  )
}
