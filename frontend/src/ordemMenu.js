import { useEffect, useState } from 'react'
import { api } from './api'

// Avisa o menu lateral que a arrumação mudou (sem precisar recarregar a página).
export const EVENTO_ORDEM_MENU = 'estoqprev:ordem-menu'

export function avisarOrdemMenu(grupos) {
  window.dispatchEvent(new CustomEvent(EVENTO_ORDEM_MENU, { detail: grupos }))
}

// Grupos salvos no servidor ([] = usar os grupos padrão).
export function useGruposSalvos() {
  const [grupos, setGrupos] = useState([])
  useEffect(() => {
    let vivo = true
    api('/menu/ordem').then((d) => { if (vivo) setGrupos(d?.grupos || []) }).catch(() => {})
    const ouvir = (e) => setGrupos(e.detail || [])
    window.addEventListener(EVENTO_ORDEM_MENU, ouvir)
    return () => { vivo = false; window.removeEventListener(EVENTO_ORDEM_MENU, ouvir) }
  }, [])
  return grupos
}
