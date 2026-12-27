import { useAuth } from '../auth'
import { NOME_ABA_WHATSAPP, avisoEnvio, ehCelular } from './enviarSindico'

// Depois do envio ao síndico: o que fazer agora e um botão para abrir o WhatsApp (Web no PC) de novo,
// caso o navegador tenha bloqueado a aba ou a pessoa tenha fechado sem querer.
export default function ResultadoWhatsApp({ r }) {
  const novo = useAuth()?.novo
  if (!r) return null
  const web = !ehCelular() && r.whatsapp_web_url
  return (
    <div className="resultado-whatsapp" role="status">
      <p>{avisoEnvio(r)} {novo ? 'Quando o síndico responder, anote em Câmeras, aba Identificar.' : 'Acompanhe a resposta na tela Síndicos.'}</p>
      <a className="botao whatsapp" href={web || r.whatsapp_url} target={web ? NOME_ABA_WHATSAPP : '_blank'} rel="noreferrer">
        {web ? 'Abrir o WhatsApp Web' : 'Abrir o WhatsApp'}
      </a>
    </div>
  )
}
