import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'

// Verificação de validade do estoque central (usa o prazo de alerta dos parâmetros).
export default function AlertaValidade({ aoVer }) {
  const [a, setA] = useState(null)
  useEffect(() => { api('/central/alertas').then(setA).catch(() => setA(null)) }, [])
  if (!a || (a.vencidos.length === 0 && a.vencendo.length === 0)) return null
  const partes = []
  if (a.vencidos.length) partes.push(`${a.vencidos.length} produto(s) vencido(s)`)
  if (a.vencendo.length) partes.push(`${a.vencendo.length} vencendo em até ${a.prazo_alerta_dias} dias`)
  return (
    <div className={`alerta-validade ${a.vencidos.length ? 'grave' : ''}`} role="alert" aria-label="Verificação de validade">
      <span><strong>Validade no estoque central:</strong> {partes.join(' e ')}.</span>
      {aoVer
        ? <button className="pequeno" onClick={aoVer}>Ver produtos</button>
        : <Link to="/estoque-central?alerta=1">Ver produtos</Link>}
    </div>
  )
}
