import { useState } from 'react'
import { NavLink } from 'react-router-dom'
import { useAuth } from '../auth'
import { TELAS } from '../telas'

export default function Layout({ children }) {
  const { usuario, sair, pode } = useAuth()
  const [aberto, setAberto] = useState(false)
  const telas = TELAS.filter((t) => pode(t.permissao))
  return (
    <div className="app">
      <header className="topo">
        <NavLink to="/" className="marca" onClick={() => setAberto(false)}>EstoqPrev</NavLink>
        <button className="botao-menu" aria-label="Abrir menu" aria-expanded={aberto} onClick={() => setAberto(!aberto)}>☰</button>
        <nav className={aberto ? 'menu aberto' : 'menu'} aria-label="Menu principal">
          <NavLink to="/" end onClick={() => setAberto(false)}>Início</NavLink>
          {telas.map((t) => (
            <NavLink key={t.caminho} to={t.caminho} onClick={() => setAberto(false)}>{t.nome}</NavLink>
          ))}
          <NavLink to="/minha-senha" onClick={() => setAberto(false)}>Minha senha</NavLink>
          <span className="quem">{usuario.nome} · {usuario.perfil_nome}</span>
          <button className="secundario" onClick={sair}>Sair</button>
        </nav>
      </header>
      <main className="conteudo">{children}</main>
    </div>
  )
}
