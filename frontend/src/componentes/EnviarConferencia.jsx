import { useEffect, useState } from 'react'
import { api } from '../api'
import { dataHora } from '../formatos'
import Aviso from './Aviso'
import { NOME_ABA_WHATSAPP, abrirAbaWhatsApp, baixar, ehCelular, irParaConversa } from './enviarSindico'
import { carregarPdf, linksWhatsApp, mensagemConferencia, montarConferencia, pdfConferencia } from '../relatorioConferencia'

// Envia o PDF de conferência ao cliente pelo WhatsApp.
// Celular: abre o "compartilhar" com o PDF e o texto (o WhatsApp não deixa escolher a conversa por ele).
// PC: abre o WhatsApp Web na conversa do cliente com o texto pronto e baixa o PDF, que é arrastado para a conversa
// (o WhatsApp não aceita arquivo por link).
// O envio marca "Entrado em contato" na pessoa (23/12/2026), com Desfazer. Fechar o compartilhar ou só baixar não marca.
async function enviar(c) {
  const celular = ehCelular()
  const aberta = celular ? null : abrirAbaWhatsApp()
  const texto = mensagemConferencia(c)
  const links = linksWhatsApp(c.telefone, texto)
  try {
    const { doc, arquivo } = await pdfConferencia(c)
    const blob = doc.output('blob')
    if (!celular) {
      baixar(blob, arquivo)
      return { url: links.whatsapp_web_url, canal: 'web', ...irParaConversa(aberta, links.whatsapp_web_url) }
    }
    const pdf = new File([blob], arquivo, { type: 'application/pdf' })
    if (navigator.canShare?.({ files: [pdf] })) {
      try {
        await navigator.share({ files: [pdf], text: texto })
        return { url: links.whatsapp_url, canal: 'compartilhar' }
      } catch (e) { if (e?.name === 'AbortError') return null } // a pessoa fechou o compartilhar
    }
    baixar(blob, arquivo)
    return { url: links.whatsapp_url, canal: 'app' }
  } catch (e) {
    if (aberta?.aba && !aberta.aba.closed && !aberta.reaproveitada) aberta.aba.close()
    throw e
  }
}

function aviso(r, temTelefone) {
  if (r.canal === 'compartilhar') return 'Relatório enviado para o compartilhar.'
  if (r.canal === 'app') return 'O PDF foi baixado. Abra o WhatsApp abaixo, anexe o PDF e envie.'
  if (r.bloqueado) return 'O PDF foi baixado, mas o navegador bloqueou a abertura do WhatsApp Web. Clique no botão abaixo.'
  return `WhatsApp Web aberto${temTelefone ? ' na conversa do cliente' : '. Escolha o contato'}. O PDF foi baixado: arraste o arquivo para a conversa e envie.`
}

export default function EnviarConferencia({ ocorrencia, pessoa, itens, total, pago, quitado, aoMudarConferencias }) {
  const [erro, setErro] = useState('')
  const [res, setRes] = useState(null)
  const [gerando, setGerando] = useState(false)
  // o compartilhar do celular só abre logo depois do toque: deixa a biblioteca do PDF já carregada
  useEffect(() => { if (ehCelular()) carregarPdf().catch(() => {}) }, [])
  const c = montarConferencia({ ocorrencia, pessoa, itens, total, pago, quitado })
  const envios = ocorrencia.conferencias || []
  const ultimo = envios[0]
  if (!itens.some((i) => i.tipo !== 'pago')) return null

  async function fazer(acao) {
    setErro(''); setRes(null); setGerando(true)
    try { setRes(await acao()) } catch (e) { setErro(e.message || 'Não foi possível gerar o relatório.') } finally { setGerando(false) }
  }
  async function enviarEMarcar() {
    const r = await enviar(c)
    if (!r) return null
    setRes(r)
    await marcar('POST', '', 'O relatório saiu, mas o contato não foi marcado')
    return r
  }
  async function marcar(metodo, caminho, falha) {
    // keepalive: no celular o app pode sair da tela (abre o WhatsApp)
    try { aoMudarConferencias?.((await api(`/ocorrencias/${ocorrencia.id}/conferencias${caminho}`, { metodo, keepalive: true })).conferencias) } catch (e) { setErro(`${falha}: ${e.message}`) }
  }
  async function desfazer() {
    setErro(''); setGerando(true)
    await marcar('DELETE', `/${ultimo.id}`, 'Não foi possível desfazer')
    setGerando(false)
  }
  const soBaixar = async () => { const { doc, arquivo } = await pdfConferencia(c); baixar(doc.output('blob'), arquivo); return null }

  return (
    <div className="enviar-conferencia" data-testid="enviar-conferencia">
      <p className="sutil">Relatório para o cliente conferir: produtos, valor total, data e hora da ocorrência.</p>
      {!c.telefone && <p className="sutil">Sem telefone cadastrado: você escolhe o contato no WhatsApp.</p>}
      <div className="acoes">
        <button type="button" disabled={gerando} onClick={() => fazer(enviarEMarcar)}>{gerando ? 'Gerando…' : 'Enviar conferência pelo WhatsApp'}</button>
        <button type="button" className="secundario" disabled={gerando} onClick={() => fazer(soBaixar)}>Baixar PDF</button>
      </div>
      <Aviso erro={erro} />
      {ultimo && (
        <div className="marca-contato" data-testid="marca-conferencia">
          <span className="etiqueta verde">✓ Relatório enviado em {dataHora(ultimo.data)}</span>
          <span className="sutil">{ultimo.funcionario_nome}{envios.length > 1 ? ` · ${envios.length} envios` : ''}</span>
          <button type="button" className="secundario pequeno" onClick={desfazer} disabled={gerando}>Desfazer</button>
        </div>
      )}
      {res && (
        <div className="resultado-whatsapp" role="status">
          <p>{aviso(res, !!c.telefone)}</p>
          {res.canal !== 'compartilhar' && (
            <a className="botao whatsapp" href={res.url} target={res.canal === 'web' ? NOME_ABA_WHATSAPP : '_blank'} rel="noreferrer">
              {res.canal === 'web' ? 'Abrir o WhatsApp Web' : 'Abrir o WhatsApp'}
            </a>
          )}
        </div>
      )}
    </div>
  )
}
