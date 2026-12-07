import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, token } from './api'

const Ctx = createContext(null)

export function AuthProvider({ children }) {
  const [usuario, setUsuario] = useState(null)
  const [carregando, setCarregando] = useState(!!token.ler())

  const sair = useCallback(() => { token.apagar(); setUsuario(null) }, [])

  useEffect(() => {
    if (!token.ler()) return
    api('/auth/eu').then(setUsuario).catch(sair).finally(() => setCarregando(false))
  }, [sair])

  useEffect(() => {
    window.addEventListener('estoqprev:sessao-expirada', sair)
    return () => window.removeEventListener('estoqprev:sessao-expirada', sair)
  }, [sair])

  async function entrar(login, senha) {
    const r = await api('/auth/login', { metodo: 'POST', corpo: { login, senha } })
    token.salvar(r.token)
    setUsuario(r.usuario)
  }

  // 'administrador' = tela só do perfil Administrador (não é uma permissão que se dá a outro perfil)
  const tem = (x) => (x === 'administrador' ? usuario.perfil_id === 'administrador' : usuario.permissoes.includes(x))
  const pode = (perm) => !!usuario && (Array.isArray(perm) ? perm.some(tem) : tem(perm))

  return <Ctx.Provider value={{ usuario, carregando, entrar, sair, pode }}>{children}</Ctx.Provider>
}

export const useAuth = () => useContext(Ctx)
