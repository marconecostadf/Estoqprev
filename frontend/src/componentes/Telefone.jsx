import { mascaraTelefone } from '../formatos'
import { IconeTelefone, IconeWhatsApp } from './IconesTelefone'

// Número com o DDI 55, como o WhatsApp e a ligação precisam (o servidor já guarda assim).
const comDDI = (numero) => {
  const d = String(numero).replace(/\D/g, '')
  return d.length <= 11 ? `55${d}` : d
}

// Ícones de WhatsApp e de ligação de um telefone (23/12/2026). Abrem a conversa ou a ligação. aoContatar(canal), se
// vier, é chamado no toque: em Pessoas e Ocorrências marca "Entrado em contato" em quem está devendo.
export function IconesTelefone({ numero, de, aoContatar }) {
  if (!numero) return null
  const fone = mascaraTelefone(numero)
  const quem = de || fone
  return (
    <span className="icones-contato">
      <a className="icone-contato whatsapp" href={`https://wa.me/${comDDI(numero)}`} target="_blank" rel="noreferrer" onClick={() => aoContatar?.('whatsapp')}
        aria-label={`WhatsApp de ${quem}`} title={`WhatsApp ${fone}`}><IconeWhatsApp /></a>
      <a className="icone-contato telefone" href={`tel:+${comDDI(numero)}`} onClick={() => aoContatar?.('telefone')}
        aria-label={`Ligar para ${quem}`} title={`Ligar para ${fone}`}><IconeTelefone /></a>
    </span>
  )
}

// O número na máscara com os ícones ao lado.
export default function Telefone({ numero, de, aoContatar }) {
  if (!numero) return null
  return <span className="telefone-contato">{mascaraTelefone(numero)}<IconesTelefone numero={numero} de={de} aoContatar={aoContatar} /></span>
}
