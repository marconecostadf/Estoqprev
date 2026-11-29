import { useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'

export default function MinhaSenha() {
  const [f, setF] = useState({ atual: '', nova: '', confirma: '' })
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  async function salvar(e) {
    e.preventDefault()
    setErro(''); setOk('')
    if (f.nova !== f.confirma) { setErro('A confirmação não confere com a nova senha.'); return }
    try {
      await api('/auth/trocar-senha', { metodo: 'POST', corpo: { senha_atual: f.atual, nova_senha: f.nova } })
      setOk('Senha alterada.')
      setF({ atual: '', nova: '', confirma: '' })
    } catch (e) { setErro(e.message) }
  }

  const campo = (k) => (e) => setF({ ...f, [k]: e.target.value })
  return (
    <section>
      <h2>Minha senha</h2>
      <Aviso erro={erro} ok={ok} />
      <form className="cartao formulario" onSubmit={salvar} aria-label="Trocar senha">
        <label>Senha atual<input type="password" value={f.atual} onChange={campo('atual')} autoComplete="current-password" required /></label>
        <label>Nova senha<input type="password" value={f.nova} onChange={campo('nova')} autoComplete="new-password" minLength={6} required /></label>
        <label>Confirme a nova senha<input type="password" value={f.confirma} onChange={campo('confirma')} autoComplete="new-password" minLength={6} required /></label>
        <button type="submit">Trocar senha</button>
      </form>
    </section>
  )
}
