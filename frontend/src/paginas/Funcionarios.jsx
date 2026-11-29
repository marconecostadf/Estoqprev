import { useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'

const VAZIO = { id: null, nome: '', login: '', senha: '', perfil_id: '', ativo: true }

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
        await api(`/funcionarios/${form.id}`, { metodo: 'PUT', corpo })
        setOk('Funcionário atualizado.')
      } else {
        await api('/funcionarios', { metodo: 'POST', corpo: form })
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
          <label>Usuário de login<input value={form.login} onChange={campo('login')} disabled={!!form.id} autoCapitalize="none" required minLength={3} /></label>
          <label>{form.id ? 'Nova senha (deixe em branco para manter)' : 'Senha'}
            <input type="password" value={form.senha} onChange={campo('senha')} required={!form.id} minLength={6} autoComplete="new-password" />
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
              <strong>{f.nome}</strong> {!f.ativo && <span className="etiqueta cinza">Inativo</span>}
              <div className="sutil">{f.login} · {nomePerfil(f.perfil_id)}</div>
            </div>
            <button className="secundario" onClick={() => { setOk(''); setErro(''); setForm({ ...VAZIO, ...f, senha: '' }) }}>Editar</button>
          </li>
        ))}
      </ul>
    </section>
  )
}
