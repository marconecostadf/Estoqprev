import { useEffect, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { useAuth } from '../auth'
import { TELAS } from '../telas'

export default function Layout({ children }) {
  const { usuario, sair, pode } = useAuth()
  const [aberto, setAberto] = useState(false)
  const local = useLocation()
  const telas = TELAS.filter((t) => pode(t.permissao))

  useEffect(() => { setAberto(false) }, [local.pathname]) // fecha o menu ao trocar de tela no celular

  const marca = (
    <NavLink to="/" className="marca">
      <img src="/icone-192.png" alt="" width="32" height="32" /><span>Estoq<span className="ouro">Prev</span></span>
    </NavLink>
  )

  return (
    <div className={aberto ? 'app menu-aberto' : 'app'}>
      <header className="topo-celular">
        {marca}
        <button className="botao-menu" aria-label="Abrir menu" aria-expanded={aberto} aria-controls="menu-lateral" onClick={() => setAberto(!aberto)}>☰</button>
      </header>
      {aberto && <div className="fundo-menu" data-testid="fundo-menu" onClick={() => setAberto(false)} />}
      <aside id="menu-lateral" className="lateral">
        <div className="lateral-marca">{marca}</div>
        <nav className="menu" aria-label="Menu principal">
          <NavLink to="/" end>Início</NavLink>
          {telas.map((t) => <NavLink key={t.caminho} to={t.caminho}>{t.nome}</NavLink>)}
          <NavLink to="/minha-senha">Minha senha</NavLink>
        </nav>
        <div className="lateral-rodape">
          <div className="quem"><strong>{usuario.nome}</strong><span>{usuario.perfil_nome}</span></div>
          <button className="secundario" onClick={sair}>Sair</button>
        </div>
      </aside>
      <main className="conteudo">{children}</main>
    </div>
  )
}
