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

function baixar(blob, nome) {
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
export async function enviarAoSindico({ caminhoFoto, nomeArquivo = 'foto.jpg', registrar }) {
  const celular = ehCelular()
  const aba = celular ? null : window.open('', '_blank')
  if (aba) {
    try { aba.document.title = 'Abrindo o WhatsApp Web…'; aba.document.body.innerHTML = '<p style="font-family:sans-serif">Abrindo o WhatsApp Web…</p>' } catch { /* outra origem */ }
  }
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
    if (aba && !aba.closed) {
      try { aba.opener = null } catch { /* ignora */ }
      aba.location.href = url
      return { ...r, copiada, bloqueado: false }
    }
    // o navegador bloqueou a aba nova: tenta de novo (às vezes passa); se não, a tela mostra o link
    const nova = window.open(url, '_blank')
    return { ...r, copiada, bloqueado: !nova }
  } catch (e) {
    if (aba && !aba.closed) aba.close()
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
  if (r.bloqueado) return 'O navegador bloqueou a abertura automática. Clique em "Abrir o WhatsApp Web" abaixo.'
  if (ehCelular() && r.canal !== 'compartilhar') return 'Abrindo o WhatsApp com a mensagem pronta. Anexe a foto e envie.'
  if (r.canal === 'compartilhar') return 'Foto enviada para o compartilhar. Escolha o WhatsApp e o síndico.'
  return r.copiada
    ? 'WhatsApp Web aberto na conversa do síndico. A foto já foi copiada: clique na conversa e aperte Ctrl+V para colar, depois Enviar.'
    : 'WhatsApp Web aberto na conversa do síndico. A foto foi baixada: arraste o arquivo para a conversa (ou use o clipe) e envie.'
}
