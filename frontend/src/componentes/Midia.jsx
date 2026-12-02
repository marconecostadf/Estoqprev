import { useEffect, useState } from 'react'
import { apiArquivo } from '../api'

// Foto ou vídeo protegido: baixa com o token e mostra por um endereço local.
export function MidiaProtegida({ caminho, tipo = 'foto', versao = 0, className = '', alt = 'Foto' }) {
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
  if (falhou) return <div className={`midia-vazia ${className}`}>{tipo === 'foto' ? 'Sem foto' : 'Sem vídeo'}</div>
  if (!url) return <div className={`midia-vazia ${className}`}>Carregando…</div>
  return tipo === 'foto'
    ? <img src={url} alt={alt} className={`foto-pessoa ${className}`} />
    : <video src={url} controls className={`video-pessoa ${className}`} />
}

// Foto ou vídeo da pessoa.
export default function Midia({ pessoaId, tipo = 'foto', versao = 0, className = '', alt = 'Foto da pessoa' }) {
  return <MidiaProtegida caminho={`/pessoas/${pessoaId}/midia/${tipo}`} tipo={tipo} versao={versao} className={className} alt={alt} />
}
