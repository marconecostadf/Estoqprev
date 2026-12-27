import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import Aviso from '../componentes/Aviso'
import { registrarContatoPessoa } from '../componentes/ContatoCobranca'
import JuntarPessoas from '../componentes/JuntarPessoas'
import Midia, { MidiaProtegida } from '../componentes/Midia'
import SoltarArquivo from '../componentes/SoltarArquivo'
import Telefone from '../componentes/Telefone'
import { dataHora, mascaraTelefone, real } from '../formatos'

// Ficha da pessoa, modelo novo (27/12/2026): só os dados dela e a lista de ocorrências. O que levou se altera dentro
// da ocorrência; cobrar é na página de cobrança.
const CAMPOS = ['nome', 'telefone', 'apartamento', 'observacao', 'responsavel_nome', 'responsavel_telefone', 'responsavel_parentesco']

function Situacao({ orc }) {
  if (orc?.situacao === 'pendente') return <span className="etiqueta vermelho">Falta {real(orc.saldo)}</span>
  if (orc?.situacao === 'pago') return <span className="etiqueta verde">Pago</span>
  if (orc?.situacao === 'cancelado') return <span className="etiqueta cinza">Cobrança desistida</span>
  return null
}

function Editar({ p, aoSalvar, aoCancelar, trocarFoto }) {
  const [f, setF] = useState(() => Object.fromEntries(CAMPOS.map((k) => [k, /telefone/.test(k) ? mascaraTelefone(p[k]) : p[k] || ''])))
  const [outro, setOutro] = useState(!!(p.responsavel_nome || p.responsavel_telefone))
  const [erro, setErro] = useState('')
  const [salvando, setSalvando] = useState(false)
  const campo = (k) => ({ value: f[k], onChange: (e) => setF({ ...f, [k]: /telefone/.test(k) ? mascaraTelefone(e.target.value) : e.target.value }) })
  async function salvar(e) {
    e.preventDefault(); setErro(''); setSalvando(true)
    try {
      await api(`/pessoas/${p.id}`, { metodo: 'PUT', corpo: outro ? f : { ...f, responsavel_nome: '', responsavel_telefone: '', responsavel_parentesco: '' } })
      aoSalvar()
    } catch (err) { setErro(err.message); setSalvando(false) }
  }
  return (
    <form className="cartao formulario largo" onSubmit={salvar} aria-label="Dados da pessoa">
      <h3>Editar dados</h3>
      <div className="linha-campos">
        <label>Nome<input {...campo('nome')} /></label>
        <label>Telefone (WhatsApp)<input {...campo('telefone')} inputMode="tel" placeholder="(61) 99999-9999" /></label>
        <label>Apartamento<input {...campo('apartamento')} /></label>
      </div>
      <label className="caixa-marcar">
        <input type="checkbox" checked={outro} onChange={(e) => setOutro(e.target.checked)} />
        Quem responde pela dívida é outra pessoa (ex.: quem levou é menor de idade)
      </label>
      {outro && (
        <div className="linha-campos">
          <label>Nome do responsável<input {...campo('responsavel_nome')} /></label>
          <label>Telefone do responsável<input {...campo('responsavel_telefone')} inputMode="tel" placeholder="(61) 99999-9999" /></label>
          <label>Parentesco<input {...campo('responsavel_parentesco')} placeholder="ex.: mãe, pai" /></label>
        </div>
      )}
      <label>Observação<input {...campo('observacao')} /></label>
      {trocarFoto && <SoltarArquivo rotulo="Trocar a foto" accept="image/*" capture="environment" aoEscolher={trocarFoto} />}
      <Aviso erro={erro} />
      <div className="acoes">
        <button type="submit" disabled={salvando}>{salvando ? 'Salvando…' : 'Salvar'}</button>
        <button type="button" className="secundario" onClick={aoCancelar}>Cancelar</button>
      </div>
    </form>
  )
}

export default function FichaPessoa({ id, voltar, abrirOutra }) {
  const { pode } = useAuth()
  const location = useLocation()
  const [d, setD] = useState(null)
  const [editando, setEditando] = useState(false)
  const [juntando, setJuntando] = useState(false)
  const [versao, setVersao] = useState(0)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const carregar = useCallback(() => { api(`/pessoas/${id}`).then(setD).catch((e) => setErro(e.message)) }, [id])
  useEffect(() => { carregar() }, [carregar])

  const topo = <div className="cabecalho"><h2>Ficha da pessoa</h2><button type="button" className="secundario" onClick={voltar}>← Voltar</button></div>
  if (!d) return <section>{topo}<Aviso erro={erro} /></section>
  const p = d.pessoa
  const deve = d.orcamentos.filter((o) => o.situacao === 'pendente').reduce((t, o) => t + (o.saldo || 0), 0)
  const porOcorrencia = Object.fromEntries(d.orcamentos.filter((o) => o.ocorrencia_id).map((o) => [o.ocorrencia_id, o]))
  const semOcorrencia = d.orcamentos.filter((o) => !o.ocorrencia_id && o.situacao !== 'aberto')
  const contatar = (canal) => registrarContatoPessoa(id, canal).catch((e) => setErro(`O contato não foi marcado: ${e.message}`))
  async function trocarFoto(arquivo) {
    setErro(''); setOk('')
    const fd = new FormData(); fd.append('arquivo', arquivo)
    try { await api(`/pessoas/${id}/midia/foto`, { metodo: 'PUT', formulario: fd }); setVersao((v) => v + 1); setOk('Foto trocada.'); carregar() } catch (e) { setErro(e.message) }
  }
  return (
    <section>
      {topo}
      <Aviso erro={erro} ok={ok} />
      <div className="cartao ficha-topo">
        {p.tem_foto ? <Midia pessoaId={id} versao={versao} /> : <div className="midia-vazia">Foto apagada pelo prazo</div>}
        <div className="pessoa-dados">
          <h3>{p.rotulo}</h3>
          {!p.nome && <p className="sutil">Ainda sem nome.</p>}
          <div>{p.mercadinho_nome}{p.apartamento ? ` · apto ${p.apartamento}` : ''}</div>
          <div>{p.telefone ? <Telefone numero={p.telefone} de={p.rotulo} aoContatar={contatar} /> : <span className="sutil">Sem telefone</span>}</div>
          {(p.responsavel_nome || p.responsavel_telefone) && <div><span className="etiqueta amarelo">Responsável</span> {p.responsavel_nome}{p.responsavel_parentesco ? ` (${p.responsavel_parentesco})` : ''}{p.responsavel_telefone && <> · <Telefone numero={p.responsavel_telefone} de={p.responsavel_nome || 'responsável'} aoContatar={contatar} /></>}</div>}
          {p.observacao && <div className="sutil">{p.observacao}</div>}
          {d.ocorrencias.length >= 2 && <div><span className="etiqueta amarelo">Reincidente · {d.ocorrencias.length} ocorrências</span></div>}
          <div className="acoes">
            <button type="button" className="secundario" onClick={() => { setOk(''); setEditando(!editando) }}>Editar</button>
            {deve > 0 && pode('cobranca') && <Link className="botao" to={`/pessoas?cobrar=${id}`} state={{ daLista: true }}>Cobrar {real(deve)}</Link>}
          </div>
        </div>
      </div>
      {editando && <Editar p={p} aoCancelar={() => setEditando(false)} aoSalvar={() => { setEditando(false); setOk('Dados salvos.'); carregar() }} trocarFoto={pode(['pessoas', 'ocorrencias']) ? trocarFoto : null} />}
      <h3 className="secao">Ocorrências ({d.ocorrencias.length})</h3>
      {d.ocorrencias.length === 0 && semOcorrencia.length === 0 && <p className="cartao">Nenhuma ocorrência.</p>}
      <ul className="lista">
        {d.ocorrencias.map((o) => (
          <li key={o.id}>
            <Link className="cartao ocorrencia-linha linha-link" to={`/ocorrencias?id=${o.id}`} state={{ voltar: true, rotulo: 'Voltar para a ficha' }} data-testid="ocorrencia-ficha">
              <span><strong>#{o.numero}</strong> · {dataHora(o.data_hora)}<div className="sutil">{o.valor != null ? real(o.valor) : ''}</div></span>
              <Situacao orc={porOcorrencia[o.id]} />
            </Link>
          </li>
        ))}
        {semOcorrencia.map((o) => (
          <li key={o.id} className="cartao ocorrencia-linha">
            <span>Dívida antiga, sem ocorrência · {dataHora(o.fechado_em)}<div className="sutil">{real(o.total)}</div></span>
            <Situacao orc={o} />
          </li>
        ))}
      </ul>
      {(p.outras_fotos?.length > 0 || p.tem_video) && (
        <details className="cartao">
          <summary>Outras fotos e vídeo</summary>
          <ul className="miniaturas">
            {(p.outras_fotos || []).map((f) => (
              <li key={f.id}><MidiaProtegida caminho={`/pessoas/${id}/outras-fotos/${f.id}`} alt={`Foto de ${f.de || 'outra pessoa'}`} /></li>
            ))}
          </ul>
          {p.tem_video && <Midia pessoaId={id} tipo="video" />}
        </details>
      )}
      {pode('pessoas') && (juntando
        ? (
          <JuntarPessoas pessoa={{ ...p, ocorrencias: d.ocorrencias.length, saldo_pendente: deve }} aoFechar={() => setJuntando(false)}
            aoJuntar={(r) => {
              setJuntando(false)
              if (r.pessoa.id !== id) abrirOutra(r.pessoa.id, location.state)
              else { setOk(`Pessoas juntadas: tudo passou para ${r.pessoa.rotulo}.`); setVersao((v) => v + 1); carregar() }
            }} />
        )
        : <button type="button" className="link" onClick={() => setJuntando(true)}>É a mesma pessoa de outra ficha? Juntar</button>)}
    </section>
  )
}
