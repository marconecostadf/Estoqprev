import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { api, token } from './api'
import { esquecerMiniaturas } from './componentes/Midia'

const Ctx = createContext(null)

export function AuthProvider({ children }) {
  const [usuario, setUsuario] = useState(null)
  const [carregando, setCarregando] = useState(!!token.ler())

  const sair = useCallback(() => { token.apagar(); esquecerMiniaturas(); setUsuario(null) }, [])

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

  // 27/12/2026: modelo novo da prevenção de perdas (Câmeras, Pessoas e cobrança, Resultados). Sem o aviso do servidor
  // vale o modelo anterior. O administrador troca em Parâmetros; nada é apagado na troca.
  const novo = usuario?.modelo_prevencao === 'novo'
  const trocarModelo = (modelo_prevencao) => setUsuario((u) => ({ ...u, modelo_prevencao }))

  return <Ctx.Provider value={{ usuario, carregando, entrar, sair, pode, novo, trocarModelo }}>{children}</Ctx.Provider>
}

export const useAuth = () => useContext(Ctx)
