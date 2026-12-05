/** Janela sobreposta logo abaixo do botão tocado (05/12/2026).
 * Abre sempre embaixo do botão; se não couber na tela, a página rola até mostrá-la inteira.
 * Fecha com Esc ou tocando fora. */
import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

export default function JanelaAncorada({ ancora, aoFechar, className = '', children, ...props }) {
  const ref = useRef(null)
  const [pos, setPos] = useState(null)
  useEffect(() => {
    const tecla = (e) => { if (e.key === 'Escape') aoFechar() }
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  }, [aoFechar])
  useLayoutEffect(() => {
    const el = ref.current
    if (!ancora || !el) return
    const larg = el.offsetWidth, alt = el.offsetHeight, m = 8
    const left = Math.max(m, Math.min(ancora.left, window.innerWidth - larg - m))
    const top = ancora.bottom + 6
    setPos({ top: top + window.scrollY, left: left + window.scrollX })
  }, [ancora])
  useEffect(() => {
    // depois de posicionada: se a janela passou do fim da tela, rola a página até ela aparecer inteira
    const el = ref.current
    if (!pos || !el || !ancora) return
    const r = el.getBoundingClientRect()
    const sobra = r.bottom + 8 - window.innerHeight
    if (sobra > 0) window.scrollBy?.({ top: Math.min(sobra, Math.max(0, ancora.top - 8)), behavior: 'smooth' })
  }, [pos]) // eslint-disable-line
  return createPortal(
    <>
      <div className="janela-fundo" data-testid="janela-fundo" onClick={aoFechar} />
      <div ref={ref} className={`janela ${className}`.trim()} {...props}
        style={pos ? { top: pos.top, left: pos.left } : { visibility: ancora ? 'hidden' : 'visible' }}>
        {children}
      </div>
    </>,
    document.body,
  )
}
