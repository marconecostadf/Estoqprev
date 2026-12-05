import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import Aviso from '../componentes/Aviso'

function Titulo({ texto, sub }) {
  return (
    <header className="titulo-login">
      <h1>{texto}</h1>
      {sub && <p>{sub}</p>}
    </header>
  )
}

function Voltar({ ir }) {
  return <button type="button" className="link voltar-login" onClick={() => ir('entrar')}>← Voltar para entrar</button>
}

function CampoSenha({ id, value, onChange, autoComplete }) {
  const [ver, setVer] = useState(false)
  return (
    <div className="campo-senha">
      <input id={id} type={ver ? 'text' : 'password'} value={value} onChange={(e) => onChange(e.target.value)} autoComplete={autoComplete} required />
      <button type="button" className="ver-senha" onClick={() => setVer(!ver)} aria-label={ver ? 'Esconder senha' : 'Mostrar senha'}>
        {ver ? 'Esconder' : 'Mostrar'}
      </button>
    </div>
  )
}

const DESTAQUES = [
  'Lista de compra montada pelo planograma do TouchPay',
  'Validade e transferências entre mercadinhos',
  'Levantamento de quebras e controle de perdas',
]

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
    <>
      <Titulo texto="Bem-vindo" sub="Entre com o seu e-mail e a sua senha." />
      <form onSubmit={enviar} aria-label="Entrar" className="form-login">
        <label>E-mail
          <input type="text" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username"
            autoCapitalize="none" placeholder="voce@email.com" required />
        </label>
        <div>
          <label htmlFor="senha-login">Senha</label>
          <CampoSenha id="senha-login" value={senha} onChange={setSenha} autoComplete="current-password" />
          <div className="esqueci-linha">
            <button type="button" className="link" onClick={() => ir('esqueci')}>Esqueci a senha</button>
          </div>
        </div>
        <Aviso erro={erro} ok={aviso} />
        <button type="submit" className="botao-principal" disabled={enviando}>{enviando ? 'Entrando…' : 'Entrar'}</button>
      </form>
      <div className="divisor"><span>Ainda não tem acesso?</span></div>
      <button type="button" className="secundario botao-principal" onClick={() => ir('criar')}>Criar minha conta</button>
    </>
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
      <Voltar ir={ir} />
      <Titulo texto="Esqueci a senha" sub={!protegido ? 'Passo 1 de 2: informe o e-mail da sua conta.' : 'Passo 2 de 2: confirme seus dados e crie uma senha nova.'} />
      <div className="passos" aria-hidden="true"><span className="feito" /><span className={protegido ? 'feito' : ''} /></div>
      {!protegido ? (
        <form onSubmit={buscar} aria-label="Informar e-mail" className="form-login">
          <label>Seu e-mail<input type="text" inputMode="email" value={email} onChange={(e) => setEmail(e.target.value)} autoCapitalize="none" required /></label>
          <Aviso erro={erro} />
          <button type="submit" className="botao-principal">Continuar</button>
        </form>
      ) : (
        <form onSubmit={redefinir} aria-label="Criar senha nova" className="form-login">
          <p className="conta-encontrada">Conta encontrada<strong data-testid="email-protegido">{protegido.email_protegido}</strong></p>
          {!protegido.tem_data_nascimento && (
            <p className="aviso erro">Esta conta não tem data de nascimento cadastrada. Peça ao administrador para trocar sua senha.</p>
          )}
          <label>Confirme o e-mail completo<input type="text" inputMode="email" value={confirma} onChange={(e) => setConfirma(e.target.value)} autoCapitalize="none" autoComplete="off" required /></label>
          <label>Data de nascimento<input type="date" value={nasc} onChange={(e) => setNasc(e.target.value)} required /></label>
          <div>
            <label htmlFor="senha-nova">Senha nova</label>
            <CampoSenha id="senha-nova" value={senha} onChange={setSenha} autoComplete="new-password" />
          </div>
          <Aviso erro={erro} />
          <button type="submit" className="botao-principal">Criar senha nova</button>
        </form>
      )}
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
      <Voltar ir={ir} />
      <Titulo texto="Criar minha conta" sub="Preencha seus dados. O administrador aprova o seu acesso e define o que você pode usar." />
      <form onSubmit={enviar} aria-label="Criar minha conta" className="form-login">
        <label>Nome<input value={f.nome} onChange={campo('nome')} autoComplete="name" required /></label>
        <label>E-mail<input type="text" inputMode="email" value={f.email} onChange={campo('email')} autoCapitalize="none" autoComplete="email" placeholder="voce@email.com" required /></label>
        <div className="dois-campos">
          <label>Data de nascimento<input type="date" value={f.data_nascimento} onChange={campo('data_nascimento')} required /></label>
          <div>
            <label htmlFor="senha-criar">Senha</label>
            <CampoSenha id="senha-criar" value={f.senha} onChange={(v) => setF({ ...f, senha: v })} autoComplete="new-password" />
          </div>
        </div>
        <Aviso erro={erro} />
        <button type="submit" className="botao-principal">Criar conta</button>
      </form>
    </>
  )
}

export default function Login() {
  const [tela, setTela] = useState('entrar')
  const [aviso, setAviso] = useState('')
  const ir = (t, msg = '') => { setTela(t); setAviso(msg) }
  return (
    <main className="tela-login">
      <div className="login-caixa">
        <aside className="login-marca">
          <img src="/banner.jpg" alt="EstoqPrev — Gestão de Estoque e Prevenção de Perdas" className="banner" />
          <ul className="destaques">
            {DESTAQUES.map((d) => <li key={d}>{d}</li>)}
          </ul>
        </aside>
        <section className="login-painel">
          <div className="login-conteudo">
            {tela === 'entrar' && <Entrar ir={ir} aviso={aviso} />}
            {tela === 'esqueci' && <Esqueci ir={ir} />}
            {tela === 'criar' && <CriarConta ir={ir} />}
          </div>
          <p className="rodape-login">EstoqPrev · Gestão de Estoque e Prevenção de Perdas</p>
        </section>
      </div>
    </main>
  )
}
