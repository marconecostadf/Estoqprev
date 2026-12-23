import { api, apiArquivo } from '../api'

export const ehPC = () => typeof window !== 'undefined' && window.matchMedia?.('(min-width: 900px) and (pointer: fine)').matches
// Celular de verdade (não basta a janela ser estreita): só nele usamos o "compartilhar" e o app do WhatsApp.
export const ehCelular = () => typeof navigator !== 'undefined' && /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent || '')

// Copia a foto para a área de transferência (no WhatsApp Web é só colar com Ctrl+V). Melhor esforço.
async function copiarFoto(blob) {
  try {
    if (!navigator.clipboard?.write || typeof ClipboardItem === 'undefined') return false
    let png = blob
    if (blob.type !== 'image/png') {
      const img = await createImageBitmap(blob)
      const c = document.createElement('canvas'); c.width = img.width; c.height = img.height
      c.getContext('2d').drawImage(img, 0, 0)
      png = await new Promise((ok) => c.toBlob(ok, 'image/png'))
    }
    await navigator.clipboard.write([new ClipboardItem({ 'image/png': png })])
    return true
  } catch { return false }
}

export function baixar(blob, nome) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob); a.download = nome; a.click()
}

// Envia a foto ao síndico pelo WhatsApp.
// PC (prioridade): abre o WhatsApp Web na conversa do síndico com o texto pronto; a foto vai para a área de
//   transferência (Ctrl+V na conversa) e também é baixada.
//   A aba é aberta NA HORA DO CLIQUE (antes de falar com o servidor): aberta depois, o navegador bloqueia.
// Celular: abre o "compartilhar" com a foto e o texto; se não der, abre o app do WhatsApp com o texto.
// `registrar(canal)` grava o envio no servidor e devolve { texto, whatsapp_url, whatsapp_web_url }.
// Devolve { ...r, copiada, bloqueado }.
// Aba do WhatsApp Web aberta pelo app. O navegador não deixa um site ver as abas de outro site, então só dá para
// reaproveitar a aba que o PRÓPRIO app abriu: guardamos a referência e usamos um nome fixo de janela.
export const NOME_ABA_WHATSAPP = 'estoqprev_whatsapp'
let abaWhatsApp = null
export const esquecerAbaWhatsApp = () => { abaWhatsApp = null }

// Chamar NA HORA DO CLIQUE, antes de qualquer espera: aberta depois, o navegador bloqueia.
export function abrirAbaWhatsApp() {
  if (abaWhatsApp && !abaWhatsApp.closed) return { aba: abaWhatsApp, reaproveitada: true }
  // com nome fixo: se a aba que o app abriu antes ainda existe (ex.: depois de recarregar a página), o navegador
  // devolve ela em vez de abrir outra
  const aba = window.open('', NOME_ABA_WHATSAPP)
  let vazia = false
  try { vazia = !!aba && aba.location.href === 'about:blank' } catch { /* é o WhatsApp (outro site): já existia */ }
  if (vazia) {
    try { aba.document.title = 'Abrindo o WhatsApp Web…'; aba.document.body.innerHTML = '<p style="font-family:sans-serif">Abrindo o WhatsApp Web…</p>' } catch { /* outra origem */ }
  }
  return { aba, reaproveitada: !!aba && !vazia }
}

// Leva a aba aberta no clique para a conversa. Se o navegador bloqueou, tenta de novo; se não der, a tela mostra o link.
export function irParaConversa({ aba, reaproveitada }, url) {
  if (aba && !aba.closed) {
    aba.location.href = url
    try { aba.focus() } catch { /* ignora */ }
    abaWhatsApp = aba
    return { bloqueado: false, reaproveitada }
  }
  const nova = window.open(url, NOME_ABA_WHATSAPP)
  if (nova) abaWhatsApp = nova
  return { bloqueado: !nova, reaproveitada: false }
}

export async function enviarAoSindico({ caminhoFoto, nomeArquivo = 'foto.jpg', registrar }) {
  const celular = ehCelular()
  const { aba, reaproveitada } = celular ? { aba: null, reaproveitada: false } : abrirAbaWhatsApp()
  try {
    const blob = await apiArquivo(caminhoFoto)
    const arquivo = new File([blob], 'foto.jpg', { type: blob.type || 'image/jpeg' })
    const compartilhar = celular && navigator.canShare?.({ files: [arquivo] })
    const canal = compartilhar ? 'compartilhar' : 'whatsapp_pc'
    const r = { ...(await registrar(canal)), canal }
    if (celular) {
      if (compartilhar) {
        try { await navigator.share({ files: [arquivo], text: r.texto }); return { ...r, copiada: false, bloqueado: false } } catch (e) {
          if (e?.name === 'AbortError') return { ...r, copiada: false, bloqueado: false }
        }
      }
      window.location.href = r.whatsapp_url
      return { ...r, copiada: false, bloqueado: false }
    }
    const url = r.whatsapp_web_url || r.whatsapp_url
    const copiada = await copiarFoto(blob)
    baixar(blob, nomeArquivo)
    return { ...r, copiada, ...irParaConversa({ aba, reaproveitada }, url) }
  } catch (e) {
    if (aba && !aba.closed && !reaproveitada) aba.close()
    throw e
  }
}

// Envio novo de uma pessoa (opcionalmente ligado a uma ocorrência: a mensagem diz o dia e a hora).
export function enviarFotoDaPessoa(pessoa, ocorrenciaId = null) {
  return enviarAoSindico({
    caminhoFoto: `/pessoas/${pessoa.id}/midia/foto`,
    nomeArquivo: `foto-${pessoa.mercadinho_nome || 'pessoa'}.jpg`,
    registrar: (canal) => api(`/pessoas/${pessoa.id}/envios-sindico`, { metodo: 'POST', corpo: { canal, ...(ocorrenciaId ? { ocorrencia_id: ocorrenciaId } : {}) } }),
  })
}

// Mensagem de sucesso, com o que fazer em seguida.
export function avisoEnvio(r) {
  const vez = r.reenvio ? ` Já estava registrado: este é o ${r.vezes}º envio, guardado no histórico.` : ''
  if (r.bloqueado) return 'O navegador bloqueou a abertura automática. Clique em "Abrir o WhatsApp Web" abaixo.'
  if (ehCelular() && r.canal !== 'compartilhar') return `Abrindo o WhatsApp com a mensagem pronta. Anexe a foto e envie.${vez}`
  if (r.canal === 'compartilhar') return `Foto enviada para o compartilhar. Escolha o WhatsApp e o síndico.${vez}`
  const onde = r.reaproveitada ? 'WhatsApp Web (a mesma aba de antes)' : 'WhatsApp Web'
  return r.copiada
    ? `${onde} aberto na conversa do síndico. A foto já foi copiada: clique na conversa e aperte Ctrl+V para colar, depois Enviar.${vez}`
    : `${onde} aberto na conversa do síndico. A foto foi baixada: arraste o arquivo para a conversa (ou use o clipe) e envie.${vez}`
}
