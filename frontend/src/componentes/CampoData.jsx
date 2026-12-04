import { useEffect, useRef, useState } from 'react'

// Campo de data digitável (DD/MM/AAAA, só números: as barras entram sozinhas) com o ícone de calendário ao lado.
// Recebe e devolve a data no formato AAAA-MM-DD (ou '' enquanto incompleta/ inválida).
export function paraTela(iso) {
  return iso && /^\d{4}-\d{2}-\d{2}$/.test(iso) ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : ''
}

export function paraIso(texto) {
  const m = /^(\d{2})\/(\d{2})\/(\d{4})$/.exec(texto || '')
  if (!m) return ''
  const [, d, mes, a] = m
  const dt = new Date(Number(a), Number(mes) - 1, Number(d))
  if (dt.getFullYear() !== Number(a) || dt.getMonth() !== Number(mes) - 1 || dt.getDate() !== Number(d)) return ''
  return `${a}-${mes}-${d}`
}

function mascara(texto) {
  const n = texto.replace(/\D/g, '').slice(0, 8)
  return [n.slice(0, 2), n.slice(2, 4), n.slice(4, 8)].filter(Boolean).join('/')
}

export default function CampoData({ id, value, onChange, disabled, rotuloCalendario = 'Abrir calendário' }) {
  const [texto, setTexto] = useState(paraTela(value))
  const calendario = useRef(null)
  // valor trocado por fora (ex.: pelo calendário): mostra no campo
  useEffect(() => { if (paraIso(texto) !== value) setTexto(paraTela(value)) }, [value]) // eslint-disable-line react-hooks/exhaustive-deps
  const completo = texto.length === 10
  const invalido = completo && !paraIso(texto)
  function digitar(e) {
    const t = mascara(e.target.value)
    setTexto(t)
    onChange(paraIso(t))
  }
  function abrir() {
    const c = calendario.current
    if (!c) return
    try { c.showPicker() } catch { c.focus(); c.click() }
  }
  return (
    <div className="campo-data">
      <input id={id} type="text" inputMode="numeric" placeholder="DD/MM/AAAA" autoComplete="off" maxLength={10}
        value={texto} onChange={digitar} disabled={disabled} aria-invalid={invalido || undefined} />
      <button type="button" className="secundario icone-data" onClick={abrir} disabled={disabled}
        aria-label={rotuloCalendario} title={rotuloCalendario}>📅</button>
      <input ref={calendario} type="date" className="data-escondida" tabIndex={-1} aria-hidden="true"
        value={value || ''} onChange={(e) => { setTexto(paraTela(e.target.value)); onChange(e.target.value) }} disabled={disabled} />
      {invalido && <span className="vermelho-texto data-invalida" role="alert">Data inválida</span>}
    </div>
  )
}
