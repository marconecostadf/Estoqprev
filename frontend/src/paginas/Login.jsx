import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import Aviso from '../componentes/Aviso'

function Entrar({ ir, aviso }) {
  const { entrar } = useAuth()
  const [email, setEmail] = useState('')
  const [senha, setSenha] = useState('')
  const [erro, setErro] = useState('')
  const [enviando, setEnviando] = useState(false)

  async function enviar(e) {
    e.preventDefault()
    setErro(''); setEnviando(true)
    try { await entrar(email, senha) } catch (err) { setErro(err.message) } finally { setEnviando(false) }
  }

  return (
    <form onSubmit={enviar} aria-label="Entrar">
      <label>E-mail
        <input type="text" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" autoCapitalize="none" required />
      </label>
      <label>Senha
        <input type="password" value={senha} onChange={(e) => setSenha(e.target.value)} autoComplete="current-password" required />
      </label>
      <Aviso erro={erro} ok={aviso} />
      <button type="submit" disabled={enviando}>{enviando ? 'Entrando…' : 'Entrar'}</button>
      <div className="links-login">
        <button type="button" className="link" onClick={() => ir('esqueci')}>Esqueci a senha</button>
        <button type="button" className="link" onClick={() => ir('criar')}>Criar minha conta</button>
      </div>
    </form>
  )
}

function Esqueci({ ir }) {
  const [email, setEmail] = useState('')
  const [protegido, setProtegido] = useState(null)
  const [nasc, setNasc] = useState('')
  const [confirma, setConfirma] = useState('')
  const [senha, setSenha] = useState('')
  const [erro, setErro] = useState('')

  async function buscar(e) {
    e.preventDefault(); setErro('')
    try { setProtegido(await api('/auth/esqueci-senha', { metodo: 'POST', corpo: { email } })) } catch (err) { setErro(err.message) }
  }
  async function redefinir(e) {
    e.preventDefault(); setErro('')
    try {
      const r = await api('/auth/redefinir-senha', { metodo: 'POST', corpo: { email, confirmacao_email: confirma, data_nascimento: nasc, nova_senha: senha } })
      ir('entrar', r.mensagem)
    } catch (err) { setErro(err.message) }
  }

  return (
    <>
      <h2>Esqueci a senha</h2>
      {!protegido ? (
        <form onSubmit={buscar} aria-label="Informar e-mail">
          <label>Seu e-mail<input type="text" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} autoCapitalize="none" required /></label>
          <Aviso erro={erro} />
          <button type="submit">Continuar</button>
        </form>
      ) : (
        <form onSubmit={redefinir} aria-label="Criar senha nova">
          <p>Conta encontrada: <strong data-testid="email-protegido">{protegido.email_protegido}</strong></p>
          {!protegido.tem_data_nascimento && (
            <p className="aviso erro">Esta conta não tem data de nascimento cadastrada. Peça ao administrador para trocar sua senha.</p>
          )}
          <label>Confirme o e-mail completo<input type="text" inputMode="email" value={confirma} onChange={(e) => setConfirma(e.target.value)} autoCapitalize="none" autoComplete="off" required /></label>
          <label>Data de nascimento<input type="date" value={nasc} onChange={(e) => setNasc(e.target.value)} required /></label>
          <label>Senha nova<input type="password" value={senha} onChange={(e) => setSenha(e.target.value)} autoComplete="new-password" required /></label>
          <Aviso erro={erro} />
          <button type="submit">Criar senha nova</button>
        </form>
      )}
      <button type="button" className="link" onClick={() => ir('entrar')}>Voltar para entrar</button>
    </>
  )
}

function CriarConta({ ir }) {
  const [f, setF] = useState({ nome: '', email: '', data_nascimento: '', senha: '' })
  const [erro, setErro] = useState('')
  const campo = (k) => (e) => setF({ ...f, [k]: e.target.value })

  async function enviar(e) {
    e.preventDefault(); setErro('')
    try {
      const r = await api('/auth/criar-conta', { metodo: 'POST', corpo: f })
      ir('entrar', r.mensagem)
    } catch (err) { setErro(err.message) }
  }

  return (
    <>
      <h2>Criar minha conta</h2>
      <form onSubmit={enviar} aria-label="Criar minha conta">
        <label>Nome<input value={f.nome} onChange={campo('nome')} required /></label>
        <label>E-mail<input type="text" inputMode="email" value={f.email} onChange={campo('email')} autoCapitalize="none" required /></label>
        <label>Data de nascimento<input type="date" value={f.data_nascimento} onChange={campo('data_nascimento')} required /></label>
        <label>Senha<input type="password" value={f.senha} onChange={campo('senha')} autoComplete="new-password" required /></label>
        <p className="sutil">Depois de criar, o administrador aprova o seu acesso e define o que você pode usar.</p>
        <Aviso erro={erro} />
        <button type="submit">Criar conta</button>
      </form>
      <button type="button" className="link" onClick={() => ir('entrar')}>Voltar para entrar</button>
    </>
  )
}

export default function Login() {
  const [tela, setTela] = useState('entrar')
  const [aviso, setAviso] = useState('')
  const ir = (t, msg = '') => { setTela(t); setAviso(msg) }
  return (
    <main className="tela-login">
      <div className="cartao">
        <img src="/banner.jpg" alt="EstoqPrev — Gestão de Estoque e Prevenção de Perdas" className="banner" />
        {tela === 'entrar' && <Entrar ir={ir} aviso={aviso} />}
        {tela === 'esqueci' && <Esqueci ir={ir} />}
        {tela === 'criar' && <CriarConta ir={ir} />}
      </div>
    </main>
  )
}
