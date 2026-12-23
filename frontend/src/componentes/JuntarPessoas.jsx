/** Juntar duas pessoas (16/12/2026): a mesma pessoa cadastrada duas vezes, pega em momentos diferentes e com
 * fotos diferentes. Tudo da que sai (ocorrências, dívidas, cobranças, envios ao síndico, reconhecimento) passa para a
 * que fica; as duas fotos ficam. Só pessoas do mesmo mercadinho. */
import { useEffect, useState } from 'react'
import { api } from '../api'
import Midia from './Midia'
import CampoBusca from './CampoBusca'
import Telefone from './Telefone'
import { registrarContatoPessoa } from './ContatoCobranca'
import { real } from '../formatos'

function Cartao({ p, titulo, aoErro }) {
  return (
    <div className="comparar-item" data-testid="juntar-lado">
      <strong>{titulo}</strong>
      {p.tem_foto ? <Midia pessoaId={p.id} /> : <div className="midia-vazia">Sem foto</div>}
      <strong>{p.rotulo}</strong>
      <span className="sutil">{p.apartamento ? `apto ${p.apartamento}` : ''}{p.apartamento && p.telefone ? ' · ' : ''}<Telefone numero={p.telefone} de={p.rotulo}
        aoContatar={(canal) => registrarContatoPessoa(p.id, canal).catch((e) => aoErro(`O contato não foi marcado: ${e.message}`))} />{!p.apartamento && !p.telefone && 'sem dados'}</span>
      <span className="sutil">{p.ocorrencias ?? 0} ocorrência{p.ocorrencias === 1 ? '' : 's'} · deve {real(p.saldo_pendente || 0)}</span>
    </div>
  )
}

export default function JuntarPessoas({ pessoa, aoJuntar, aoFechar }) {
  const [busca, setBusca] = useState('')
  const [lista, setLista] = useState(null)
  const [outra, setOutra] = useState(null)
  const [fica, setFica] = useState('esta')
  const [erro, setErro] = useState('')
  const [salvando, setSalvando] = useState(false)

  useEffect(() => {
    const t = setTimeout(() => {
      const q = busca.trim() ? `?busca=${encodeURIComponent(busca.trim())}` : ''
      api(`/pessoas/${pessoa.id}/juntar-candidatas${q}`).then(setLista).catch((e) => setErro(e.message))
    }, 250)
    return () => clearTimeout(t)
  }, [pessoa.id, busca])

  function escolher(c) {
    setOutra(c)
    // fica a que já tem nome; se as duas (ou nenhuma) tiverem, fica esta
    setFica(!pessoa.nome && c.nome ? 'outra' : 'esta')
  }

  async function juntar() {
    const ficaP = fica === 'esta' ? pessoa : outra
    const saiP = fica === 'esta' ? outra : pessoa
    setErro(''); setSalvando(true)
    try {
      const r = await api('/pessoas/juntar', { metodo: 'POST', corpo: { fica_id: ficaP.id, sai_id: saiP.id } })
      aoJuntar(r)
    } catch (e) { setErro(e.message); setSalvando(false) }
  }

  const ficaP = outra && (fica === 'esta' ? pessoa : outra)
  const saiP = outra && (fica === 'esta' ? outra : pessoa)
  return (
    <div className="cartao" aria-label="Juntar com outra pessoa">
      <h3>Juntar com outra pessoa</h3>
      <p className="sutil">Use quando a mesma pessoa foi cadastrada duas vezes (pega em dias diferentes, com fotos diferentes). As ocorrências, dívidas, cobranças e envios ao síndico passam a ser de uma só, e as duas fotos ficam.</p>
      {erro && <p className="erro" role="alert">{erro}</p>}
      {!outra && (
        <>
          <CampoBusca placeholder="Buscar por nome, apto, telefone ou #número" value={busca} onChange={(e) => setBusca(e.target.value)} aria-label="Buscar pessoa para juntar" />
          {lista && lista.length === 0 && <p className="sutil">Nenhuma outra pessoa neste mercadinho.</p>}
          <div className="comparar-grade">
            {(lista || []).map((c) => (
              <div key={c.id} className="comparar-item" data-testid="juntar-candidata">
                {c.tem_foto ? <Midia pessoaId={c.id} /> : <div className="midia-vazia">Sem foto</div>}
                <strong>{c.rotulo}</strong>
                <span className="sutil">{c.ocorrencias} ocorrência{c.ocorrencias === 1 ? '' : 's'} · deve {real(c.saldo_pendente)}</span>
                <button type="button" className="pequeno" onClick={() => escolher(c)}>É a mesma pessoa</button>
              </div>
            ))}
          </div>
          <button type="button" className="secundario" onClick={aoFechar}>Cancelar</button>
        </>
      )}
      {outra && (
        <>
          <div className="comparar-grade">
            <Cartao p={ficaP} titulo="Fica" aoErro={setErro} />
            <Cartao p={saiP} titulo="Sai (vai para dentro da outra)" aoErro={setErro} />
          </div>
          <fieldset className="linha-campos">
            <legend>Qual fica com o número e a foto principal?</legend>
            <label><input type="radio" name="fica" checked={fica === 'esta'} onChange={() => setFica('esta')} /> {pessoa.rotulo}</label>
            <label><input type="radio" name="fica" checked={fica === 'outra'} onChange={() => setFica('outra')} /> {outra.rotulo}</label>
          </fieldset>
          <p className="sutil">Nome, telefone, apto e responsável ficam os de <strong>{ficaP.rotulo}</strong>; o que estiver vazio nela vem de {saiP.rotulo}. A foto de {saiP.rotulo} fica em "Outras fotos". {saiP.rotulo} deixa de existir. Não dá para desfazer.</p>
          <button type="button" onClick={juntar} disabled={salvando}>{salvando ? 'Juntando…' : `Juntar: tudo vai para ${ficaP.rotulo}`}</button>{' '}
          <button type="button" className="secundario" onClick={() => setOutra(null)} disabled={salvando}>Escolher outra</button>
        </>
      )}
    </div>
  )
}
