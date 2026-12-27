import { useEffect, useState } from 'react'
import { doisNomes } from '../formatos'
import { NavLink, useLocation } from 'react-router-dom'
import { useAuth } from '../auth'
import { montarGrupos, telasDoModelo } from '../telas'
import { useGruposSalvos } from '../ordemMenu'

export default function Layout({ children }) {
  const { usuario, sair, pode, novo } = useAuth()
  const [aberto, setAberto] = useState(false)
  const local = useLocation()
  const salvos = useGruposSalvos()
  const grupos = montarGrupos(salvos, telasDoModelo(novo).filter((t) => pode(t.permissao)), { novo })
  const [abertos, setAbertos] = useState(() => new Set())
  const grupoAtual = grupos.find((g) => g.telas.some((t) => local.pathname.startsWith(t.caminho)))?.nome

  useEffect(() => { setAberto(false) }, [local.pathname]) // fecha o menu ao trocar de tela no celular
  useEffect(() => { // o grupo da tela atual fica aberto
    if (grupoAtual) setAbertos((a) => (a.has(grupoAtual) ? a : new Set(a).add(grupoAtual)))
  }, [grupoAtual])

  function alternar(nome) {
    setAbertos((a) => { const n = new Set(a); if (n.has(nome)) n.delete(nome); else n.add(nome); return n })
  }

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
          {grupos.map((g) => {
            const estaAberto = abertos.has(g.nome)
            return (
              <div key={g.nome} className="grupo-menu">
                <button type="button" className={`titulo-grupo ${g.nome === grupoAtual ? 'atual' : ''}`} aria-expanded={estaAberto} onClick={() => alternar(g.nome)}>
                  <span>{g.nome}</span><span className="seta" aria-hidden="true">{estaAberto ? '▾' : '▸'}</span>
                </button>
                <div className="links-grupo" hidden={!estaAberto}>
                  {g.telas.map((t) => <NavLink key={t.caminho} to={t.caminho}>{t.nome}</NavLink>)}
                </div>
              </div>
            )
          })}
          <NavLink to="/minha-senha">Minha senha</NavLink>
        </nav>
        <div className="lateral-rodape">
          <div className="quem"><strong>{doisNomes(usuario.nome)}</strong><span>{usuario.perfil_nome}</span></div>
          <button className="secundario" onClick={sair}>Sair</button>
        </div>
      </aside>
      <main className="conteudo">{children}</main>
    </div>
  )
}
