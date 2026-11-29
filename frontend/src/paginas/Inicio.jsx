import { Link } from 'react-router-dom'
import { useAuth } from '../auth'
import { TELAS } from '../telas'
import AlertaValidade from '../componentes/AlertaValidade'

export default function Inicio() {
  const { usuario, pode } = useAuth()
  const telas = TELAS.filter((t) => pode(t.permissao))
  return (
    <section>
      <h2>Olá, {usuario.nome}</h2>
      <p className="sutil">Perfil: {usuario.perfil_nome}</p>
      {pode('estoque_central') && <AlertaValidade />}
      {telas.length === 0 ? (
        <p className="cartao">Ainda não há telas liberadas para o seu perfil.</p>
      ) : (
        <div className="grade">
          {telas.map((t) => <Link key={t.caminho} to={t.caminho} className="cartao atalho">{t.nome}</Link>)}
        </div>
      )}
    </section>
  )
}
