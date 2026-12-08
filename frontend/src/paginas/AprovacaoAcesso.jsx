import { useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { dataBR, dataHora, doisNomes } from '../formatos'

function Pedido({ f, perfis, aoDecidir }) {
  const [perfil, setPerfil] = useState('')
  return (
    <li className="cartao" data-testid="pedido-acesso">
      <strong title={f.nome}>{doisNomes(f.nome)}</strong>
      <div className="sutil">{f.email} · nascimento {f.data_nascimento ? dataBR(f.data_nascimento) : '—'} · pediu em {dataHora(f.criado_em)}</div>
      <div className="linha-campos">
        <div>
          <label htmlFor={`perfil-${f.id}`}>Perfil de acesso</label>
          <select id={`perfil-${f.id}`} value={perfil} onChange={(e) => setPerfil(e.target.value)}>
            <option value="">Escolha…</option>
            {perfis.map((p) => <option key={p.id} value={p.id}>{p.nome}</option>)}
          </select>
        </div>
        <div className="acoes">
          <button disabled={!perfil} onClick={() => aoDecidir(f, 'aprovar', perfil)}>Aprovar</button>
          <button className="secundario" onClick={() => aoDecidir(f, 'recusar')}>Recusar</button>
        </div>
      </div>
    </li>
  )
}

export default function AprovacaoAcesso() {
  const [lista, setLista] = useState(null)
  const [perfis, setPerfis] = useState([])
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  const carregar = () => api('/funcionarios/pendentes').then(setLista).catch((e) => setErro(e.message))
  useEffect(() => {
    carregar()
    api('/perfis').then((p) => setPerfis(p.perfis)).catch(() => {})
  }, [])

  async function decidir(f, acao, perfil_id) {
    setErro(''); setOk('')
    try {
      await api(`/funcionarios/${f.id}/${acao}`, { metodo: 'POST', corpo: acao === 'aprovar' ? { perfil_id } : undefined })
      setOk(acao === 'aprovar' ? `Acesso de ${doisNomes(f.nome)} aprovado.` : `Acesso de ${doisNomes(f.nome)} recusado.`)
      carregar()
    } catch (e) { setErro(e.message) }
  }

  return (
    <section>
      <h2>Aprovação de acesso</h2>
      <p className="sutil">Contas criadas pela própria pessoa em "Criar minha conta". Escolha o perfil e aprove.</p>
      <Aviso erro={erro} ok={ok} />
      {lista && lista.length === 0 && <p className="cartao">Nenhum pedido de acesso aguardando.</p>}
      <ul className="lista">
        {(lista || []).map((f) => <Pedido key={f.id} f={f} perfis={perfis} aoDecidir={decidir} />)}
      </ul>
    </section>
  )
}
