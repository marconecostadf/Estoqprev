import { useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'

export default function Perfis() {
  const [perfis, setPerfis] = useState([])
  const [catalogo, setCatalogo] = useState([])
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [novoNome, setNovoNome] = useState('')

  async function carregar() {
    try {
      const r = await api('/perfis')
      setPerfis(r.perfis)
      setCatalogo(r.catalogo)
    } catch (e) { setErro(e.message) }
  }
  useEffect(() => { carregar() }, [])

  function alternar(perfilId, chave) {
    setPerfis(perfis.map((p) => p.id !== perfilId ? p : {
      ...p, permissoes: p.permissoes.includes(chave) ? p.permissoes.filter((c) => c !== chave) : [...p.permissoes, chave],
    }))
  }

  async function salvar(p) {
    setErro(''); setOk('')
    try {
      await api(`/perfis/${p.id}`, { metodo: 'PUT', corpo: { permissoes: p.permissoes } })
      setOk(`Permissões de "${p.nome}" salvas.`)
    } catch (e) { setErro(e.message) }
  }

  async function criar(e) {
    e.preventDefault()
    setErro(''); setOk('')
    try {
      await api('/perfis', { metodo: 'POST', corpo: { nome: novoNome, permissoes: [] } })
      setOk(`Perfil "${novoNome.trim()}" criado. Marque as telas e salve.`)
      setNovoNome('')
      carregar()
    } catch (e) { setErro(e.message) }
  }

  return (
    <section>
      <h2>Perfis e permissões</h2>
      <form className="acoes" onSubmit={criar} aria-label="Novo perfil">
        <input placeholder="Nome do novo perfil" aria-label="Nome do novo perfil" value={novoNome}
          onChange={(e) => setNovoNome(e.target.value)} required style={{ maxWidth: 320 }} />
        <button type="submit">Criar perfil</button>
      </form>
      <p className="sutil">Marque as telas que cada perfil pode acessar. O Administrador tem sempre acesso a tudo.</p>
      <Aviso erro={erro} ok={ok} />
      <div className="grade">
        {perfis.map((p) => (
          <fieldset key={p.id} className="cartao" aria-label={p.nome}>
            <legend><strong>{p.nome}</strong></legend>
            {catalogo.map((c) => (
              <label key={c.chave} className="linha">
                <input type="checkbox" checked={p.permissoes.includes(c.chave)} disabled={p.fixo}
                  onChange={() => alternar(p.id, c.chave)} /> {c.nome}
              </label>
            ))}
            {!p.fixo && <button onClick={() => salvar(p)}>Salvar {p.nome}</button>}
          </fieldset>
        ))}
      </div>
    </section>
  )
}
