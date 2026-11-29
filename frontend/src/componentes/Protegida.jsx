import { useAuth } from '../auth'

export default function Protegida({ permissao, children }) {
  const { pode } = useAuth()
  if (!pode(permissao)) {
    return (
      <section className="cartao">
        <h2>Acesso negado</h2>
        <p>Seu perfil não tem acesso a esta tela. Fale com o administrador se precisar dela.</p>
      </section>
    )
  }
  return children
}
