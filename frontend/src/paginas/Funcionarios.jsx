import { useEffect, useState } from 'react'
import { doisNomes } from '../formatos'
import { api } from '../api'
import Aviso from '../componentes/Aviso'

const VAZIO = { id: null, nome: '', email: '', data_nascimento: '', senha: '', perfil_id: '', ativo: true }

export default function Funcionarios() {
  const [lista, setLista] = useState([])
  const [perfis, setPerfis] = useState([])
  const [form, setForm] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  async function carregar() {
    try {
      const [f, p] = await Promise.all([api('/funcionarios'), api('/perfis')])
      setLista(f)
      setPerfis(p.perfis)
    } catch (e) { setErro(e.message) }
  }
  useEffect(() => { carregar() }, [])

  const nomePerfil = (id) => perfis.find((p) => p.id === id)?.nome || id

  async function salvar(e) {
    e.preventDefault()
    setErro(''); setOk('')
    try {
      if (form.id) {
        const corpo = { nome: form.nome, perfil_id: form.perfil_id, ativo: form.ativo }
        if (form.senha) corpo.senha = form.senha
        if (form.email) corpo.email = form.email
        if (form.data_nascimento) corpo.data_nascimento = form.data_nascimento
        await api(`/funcionarios/${form.id}`, { metodo: 'PUT', corpo })
        setOk('Funcionário atualizado.')
      } else {
        const { id, ...corpo } = form
        if (!corpo.data_nascimento) delete corpo.data_nascimento
        await api('/funcionarios', { metodo: 'POST', corpo })
        setOk('Funcionário cadastrado.')
      }
      setForm(null)
      carregar()
    } catch (e) { setErro(e.message) }
  }

  const campo = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  return (
    <section>
      <div className="cabecalho">
        <h2>Funcionários</h2>
        {!form && <button onClick={() => { setOk(''); setErro(''); setForm({ ...VAZIO, perfil_id: perfis[0]?.id || '' }) }}>Novo funcionário</button>}
      </div>
      <Aviso erro={erro} ok={ok} />
      {form && (
        <form className="cartao formulario" onSubmit={salvar} aria-label="Formulário de funcionário">
          <h3>{form.id ? 'Editar funcionário' : 'Novo funcionário'}</h3>
          <label>Nome<input value={form.nome} onChange={campo('nome')} required /></label>
          <label>E-mail (usado para entrar)<input type="text" inputMode="email" value={form.email || ''} onChange={campo('email')} autoCapitalize="none" required={!form.id} /></label>
          {form.id && !form.email && <p className="sutil">Ainda entra pelo usuário antigo "{form.login}". Cadastre o e-mail para entrar por ele.</p>}
          <label>Data de nascimento (para "Esqueci a senha")<input type="date" value={form.data_nascimento || ''} onChange={campo('data_nascimento')} /></label>
          <label>{form.id ? 'Nova senha (deixe em branco para manter)' : 'Senha'}
            <input type="password" value={form.senha} onChange={campo('senha')} required={!form.id} autoComplete="new-password" />
          </label>
          <label>Perfil
            <select value={form.perfil_id} onChange={campo('perfil_id')} required>
              {perfis.map((p) => <option key={p.id} value={p.id}>{p.nome}</option>)}
            </select>
          </label>
          <label className="linha"><input type="checkbox" checked={form.ativo} onChange={campo('ativo')} /> Ativo</label>
          <div className="acoes">
            <button type="submit">Salvar</button>
            <button type="button" className="secundario" onClick={() => setForm(null)}>Cancelar</button>
          </div>
        </form>
      )}
      <ul className="lista">
        {lista.map((f) => (
          <li key={f.id} className="cartao item">
            <div>
              <strong title={f.nome}>{doisNomes(f.nome)}</strong>{' '}
              {f.acesso === 'pendente' ? <span className="etiqueta destaque">Aguardando aprovação</span>
                : f.acesso === 'recusado' ? <span className="etiqueta cinza">Acesso recusado</span>
                  : !f.ativo && <span className="etiqueta cinza">Inativo</span>}
              <div className="sutil">{f.email || f.login} · {f.perfil_id ? nomePerfil(f.perfil_id) : 'sem perfil'}</div>
            </div>
            <button className="secundario" onClick={() => { setOk(''); setErro(''); setForm({ ...VAZIO, ...f, senha: '' }) }}>Editar</button>
          </li>
        ))}
      </ul>
    </section>
  )
}
