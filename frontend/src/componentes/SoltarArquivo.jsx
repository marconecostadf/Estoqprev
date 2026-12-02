import { useRef, useState } from 'react'

// Área de arrastar e soltar para a foto ou o vídeo exportado das câmeras (SIM Next).
// Também funciona tocando na área: abre o seletor de arquivos (ou a câmera, no celular).
export default function SoltarArquivo({ rotulo, accept, capture, dica, aoEscolher, nomeAtual }) {
  const entrada = useRef(null)
  const [sobre, setSobre] = useState(false)
  const [erro, setErro] = useState('')
  const tipoBase = accept.split('/')[0]
  const toque = typeof window !== 'undefined' && window.matchMedia?.('(pointer: coarse)').matches

  function escolher(arquivo) {
    setErro('')
    if (!arquivo) return
    if (!arquivo.type.startsWith(`${tipoBase}/`)) {
      setErro(tipoBase === 'video' ? 'Este arquivo não é um vídeo.' : 'Este arquivo não é uma imagem.')
      return
    }
    aoEscolher(arquivo)
  }

  return (
    <div className="soltar-campo">
      <span className="soltar-rotulo">{rotulo}</span>
      <div
        className={`soltar-area ${sobre ? 'sobre' : ''}`}
        data-testid="soltar-area"
        role="button"
        tabIndex={0}
        onClick={() => entrada.current?.click()}
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); entrada.current?.click() } }}
        onDragOver={(e) => { e.preventDefault(); setSobre(true) }}
        onDragLeave={() => setSobre(false)}
        onDrop={(e) => { e.preventDefault(); setSobre(false); escolher(e.dataTransfer?.files?.[0]) }}
      >
        <strong>{nomeAtual || (toque ? 'Toque para tirar ou escolher' : 'Arraste o arquivo para cá')}</strong>
        <span className="sutil">{nomeAtual ? (toque ? 'Toque para trocar' : 'Arraste outro para trocar') : (toque ? 'a câmera ou a galeria do celular' : 'ou clique para escolher')}{dica && !toque ? ` · ${dica}` : ''}</span>
      </div>
      <input
        ref={entrada}
        type="file"
        aria-label={rotulo}
        accept={accept}
        capture={capture}
        className="soltar-entrada"
        onChange={(e) => { escolher(e.target.files[0]); e.target.value = '' }}
      />
      {erro && <span className="erro-campo" role="alert">{erro}</span>}
    </div>
  )
}
