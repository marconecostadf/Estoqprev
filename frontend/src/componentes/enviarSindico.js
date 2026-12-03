import { api, apiArquivo } from '../api'

export const ehPC = () => typeof window !== 'undefined' && window.matchMedia?.('(min-width: 900px) and (pointer: fine)').matches

// Envia a foto ao síndico pelo WhatsApp.
// Celular: abre o compartilhar com a foto e o texto (escolha o WhatsApp e o síndico).
// PC: baixa a foto e abre o WhatsApp do síndico com o texto pronto (anexe a foto baixada).
// `registrar(canal)` grava o envio no servidor e devolve { texto, whatsapp_url }.
export async function enviarAoSindico({ caminhoFoto, nomeArquivo = 'foto.jpg', registrar }) {
  const blob = await apiArquivo(caminhoFoto)
  const arquivo = new File([blob], 'foto.jpg', { type: blob.type || 'image/jpeg' })
  const podeCompartilhar = !ehPC() && navigator.canShare?.({ files: [arquivo] })
  const r = await registrar(podeCompartilhar ? 'compartilhar' : 'whatsapp_pc')
  if (podeCompartilhar) {
    await navigator.share({ files: [arquivo], text: r.texto }).catch(() => {})
  } else {
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob); a.download = nomeArquivo; a.click()
    window.open(r.whatsapp_url, '_blank', 'noopener')
  }
  return r
}

// Envio novo de uma pessoa (opcionalmente ligado a uma ocorrência: a mensagem diz o dia e a hora).
export function enviarFotoDaPessoa(pessoa, ocorrenciaId = null) {
  return enviarAoSindico({
    caminhoFoto: `/pessoas/${pessoa.id}/midia/foto`,
    nomeArquivo: `foto-${pessoa.mercadinho_nome || 'pessoa'}.jpg`,
    registrar: (canal) => api(`/pessoas/${pessoa.id}/envios-sindico`, { metodo: 'POST', corpo: { canal, ...(ocorrenciaId ? { ocorrencia_id: ocorrenciaId } : {}) } }),
  })
}
