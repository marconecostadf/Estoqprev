import { useEffect, useState } from 'react'
import { apiArquivo } from '../api'

// Foto ou vídeo da pessoa: o arquivo é protegido, então baixa com o token e mostra por um endereço local.
export default function Midia({ pessoaId, tipo = 'foto', versao = 0, className = '', alt = 'Foto da pessoa' }) {
  const [url, setUrl] = useState(null)
  const [falhou, setFalhou] = useState(false)
  useEffect(() => {
    let vivo = true
    let criado = null
    setFalhou(false)
    apiArquivo(`/pessoas/${pessoaId}/midia/${tipo}`)
      .then((b) => { criado = URL.createObjectURL(b); if (vivo) setUrl(criado) })
      .catch(() => vivo && setFalhou(true))
    return () => { vivo = false; if (criado) URL.revokeObjectURL(criado) }
  }, [pessoaId, tipo, versao])
  if (falhou) return <div className={`midia-vazia ${className}`}>{tipo === 'foto' ? 'Sem foto' : 'Sem vídeo'}</div>
  if (!url) return <div className={`midia-vazia ${className}`}>Carregando…</div>
  return tipo === 'foto'
    ? <img src={url} alt={alt} className={`foto-pessoa ${className}`} />
    : <video src={url} controls className={`video-pessoa ${className}`} />
}
