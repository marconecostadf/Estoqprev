import { useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import Telefone from '../componentes/Telefone'

const VAZIO = { id: null, nome: '', endereco: '', codigo_touchpay: '', prioritario: false, ativo: true, sindico_nome: '', sindico_telefone: '' }

export default function Mercadinhos() {
  const [lista, setLista] = useState([])
  const [form, setForm] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  async function carregar() {
    try { setLista(await api('/mercadinhos')) } catch (e) { setErro(e.message) }
  }
  useEffect(() => { carregar() }, [])

  async function salvar(e) {
    e.preventDefault()
    setErro(''); setOk('')
    const corpo = { nome: form.nome, endereco: form.endereco, codigo_touchpay: form.codigo_touchpay || '', prioritario: form.prioritario, ativo: form.ativo, sindico_nome: form.sindico_nome || '', sindico_telefone: form.sindico_telefone || '' }
    try {
      if (form.id) await api(`/mercadinhos/${form.id}`, { metodo: 'PUT', corpo })
      else await api('/mercadinhos', { metodo: 'POST', corpo })
      setOk('Mercadinho salvo.')
      setForm(null)
      carregar()
    } catch (e) { setErro(e.message) }
  }

  const campo = (k) => (e) => setForm({ ...form, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })

  return (
    <section>
      <div className="cabecalho">
        <h2>Mercadinhos</h2>
        {!form && <button onClick={() => { setOk(''); setErro(''); setForm({ ...VAZIO }) }}>Novo mercadinho</button>}
      </div>
      <Aviso erro={erro} ok={ok} />
      {form && (
        <form className="cartao formulario" onSubmit={salvar} aria-label="Formulário de mercadinho">
          <h3>{form.id ? 'Editar mercadinho' : 'Novo mercadinho'}</h3>
          <label>Nome<input value={form.nome} onChange={campo('nome')} required /></label>
          <label>Endereço / condomínio<input value={form.endereco} onChange={campo('endereco')} /></label>
          <label>Código do ponto de venda no TouchPay<input value={form.codigo_touchpay || ''} onChange={campo('codigo_touchpay')} inputMode="numeric" placeholder="ex.: 144480" /></label>
          <p className="sutil">É o número antes do nome do ponto nos arquivos do TouchPay. Liga os arquivos importados a este mercadinho.</p>
          <div className="linha-campos">
            <label>Nome do síndico<input value={form.sindico_nome || ''} onChange={campo('sindico_nome')} /></label>
            <label>WhatsApp do síndico<input value={form.sindico_telefone || ''} onChange={campo('sindico_telefone')} inputMode="tel" placeholder="(61) 99999-9999" /></label>
          </div>
          <p className="sutil">Usado para pedir ao síndico a identificação de quem levou produto sem pagar.</p>
          <label className="linha"><input type="checkbox" checked={form.prioritario} onChange={campo('prioritario')} /> Prioritário</label>
          <p className="sutil">Só um mercadinho pode ser prioritário. Ao marcar este, o anterior é desmarcado.</p>
          <label className="linha"><input type="checkbox" checked={form.ativo} onChange={campo('ativo')} /> Ativo</label>
          <div className="acoes">
            <button type="submit">Salvar</button>
            <button type="button" className="secundario" onClick={() => setForm(null)}>Cancelar</button>
          </div>
        </form>
      )}
      <ul className="lista">
        {lista.map((m) => (
          <li key={m.id} className="cartao item">
            <div>
              <strong>{m.nome}</strong>{' '}
              {m.prioritario && <span className="etiqueta destaque">Prioritário</span>}{' '}
              {!m.ativo && <span className="etiqueta cinza">Inativo</span>}
              {m.endereco && <div className="sutil">{m.endereco}</div>}
              {m.sindico_nome && <div className="sutil">Síndico: {m.sindico_nome}{m.sindico_telefone && <> · <Telefone numero={m.sindico_telefone} de={m.sindico_nome} /></>}</div>}
              <div className="sutil">TouchPay: {m.codigo_touchpay ? `${m.codigo_touchpay}${m.nome_touchpay ? ` - ${m.nome_touchpay}` : ''}` : 'não ligado'}</div>
            </div>
            <button className="secundario" onClick={() => { setOk(''); setErro(''); setForm({ ...VAZIO, ...m }) }}>Editar</button>
          </li>
        ))}
      </ul>
    </section>
  )
}
