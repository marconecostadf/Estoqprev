import { useEffect, useState } from 'react'
import { apiArquivo } from '../api'

// Baixa um arquivo protegido com o token e devolve um endereço local.
export function useArquivo(caminho, versao = 0) {
  const [url, setUrl] = useState(null)
  const [falhou, setFalhou] = useState(false)
  useEffect(() => {
    let vivo = true
    let criado = null
    setFalhou(false)
    apiArquivo(caminho)
      .then((b) => { criado = URL.createObjectURL(b); if (vivo) setUrl(criado) })
      .catch(() => vivo && setFalhou(true))
    return () => { vivo = false; if (criado) URL.revokeObjectURL(criado) }
  }, [caminho, versao])
  return { url, falhou }
}

// Foto ou vídeo protegido. Com aoAmpliar, a foto vira um botão que abre a foto ampliada.
export function MidiaProtegida({ caminho, tipo = 'foto', versao = 0, className = '', alt = 'Foto', aoAmpliar }) {
  const { url, falhou } = useArquivo(caminho, versao)
  if (falhou) return <div className={`midia-vazia ${className}`}>{tipo === 'foto' ? 'Sem foto' : 'Sem vídeo'}</div>
  if (!url) return <div className={`midia-vazia ${className}`}>Carregando…</div>
  if (tipo !== 'foto') return <video src={url} controls className={`video-pessoa ${className}`} />
  const img = <img src={url} alt={alt} className={`foto-pessoa ${className}`} />
  if (!aoAmpliar) return img
  return (
    <button type="button" className="foto-ampliar" onClick={aoAmpliar} aria-label={`Ampliar ${alt}`} title="Clique para ampliar">
      {img}<span className="foto-ampliar-lupa" aria-hidden="true">🔍</span>
    </button>
  )
}

// Foto ou vídeo da pessoa.
export default function Midia({ pessoaId, tipo = 'foto', versao = 0, className = '', alt = 'Foto da pessoa' }) {
  return <MidiaProtegida caminho={`/pessoas/${pessoaId}/midia/${tipo}`} tipo={tipo} versao={versao} className={className} alt={alt} />
}
