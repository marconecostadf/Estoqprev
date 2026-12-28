import { useEffect, useRef, useState } from 'react'
import { apiArquivo } from '../api'

// Miniaturas já baixadas (28/12/2026): voltar à lista não baixa de novo. Ficam só na memória, nunca gravadas no
// aparelho, e somem ao sair da conta ou fechar o app.
const MAX_GUARDADAS = 300
const guardadas = new Map()
export const esquecerMiniaturas = () => guardadas.clear()
function guardar(caminho, blob) {
  guardadas.set(caminho, blob)
  if (guardadas.size > MAX_GUARDADAS) guardadas.delete(guardadas.keys().next().value)
}

// Baixa um arquivo protegido com o token e devolve um endereço local. Ao sair da tela, o download é cancelado.
// `esperar` adia o download; `lembrar` guarda o arquivo na memória.
export function useArquivo(caminho, versao = 0, { esperar = false, lembrar = false } = {}) {
  const [url, setUrl] = useState(null)
  const [falhou, setFalhou] = useState(false)
  useEffect(() => {
    if (esperar) return undefined
    const controle = new AbortController()
    const { signal: sinal } = controle
    let criado = null
    const mostrar = (b) => { criado = URL.createObjectURL(b); setUrl(criado) }
    setFalhou(false)
    const pronta = lembrar && guardadas.get(caminho)
    if (pronta) mostrar(pronta)
    else {
      apiArquivo(caminho, { sinal })
        .then((b) => { if (sinal.aborted) return; if (lembrar) guardar(caminho, b); mostrar(b) })
        .catch(() => !sinal.aborted && setFalhou(true))
    }
    return () => { controle.abort(); if (criado) URL.revokeObjectURL(criado) }
  }, [caminho, versao, esperar, lembrar])
  return { url, falhou }
}

// Verdadeiro quando o elemento chega perto da parte visível da tela (e continua verdadeiro depois).
function usePerto(ligado) {
  const ref = useRef(null)
  const [perto, setPerto] = useState(!ligado || typeof IntersectionObserver === 'undefined')
  useEffect(() => {
    if (perto || !ref.current) return undefined
    const obs = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) setPerto(true) }, { rootMargin: '300px' })
    obs.observe(ref.current)
    return () => obs.disconnect()
  }, [perto])
  return [ref, perto]
}

// Foto pequena para as listas: só baixa quando aparece na tela. `v` é a versão da foto (foto_v): com ela, a
// miniatura fica guardada na memória até a foto ser trocada.
export function Miniatura({ caminho, v, className = 'mini-foto', alt = 'Foto da pessoa' }) {
  const [ref, perto] = usePerto(true)
  const { url, falhou } = useArquivo(`${caminho}?mini=true${v ? `&v=${v}` : ''}`, 0, { esperar: !perto, lembrar: !!v })
  if (url && !falhou) return <img src={url} alt={alt} className={`foto-pessoa ${className}`} />
  return <div ref={ref} className={`midia-vazia ${className}`}>{falhou ? 'Sem foto' : 'Carregando…'}</div>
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
