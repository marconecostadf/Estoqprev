import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../auth'
import { dataHora } from '../formatos'
import { Acompanhamento, FormBaixa } from '../paginas/Sindicos'
import Aviso from './Aviso'
import { Miniatura } from './Midia'
import ResultadoWhatsApp from './ResultadoWhatsApp'
import { enviarFotoDaPessoa } from './enviarSindico'

// Câmeras, aba Identificar (27/12/2026): quem ainda ninguém sabe quem é. Quem vê as câmeras envia a foto ao síndico e
// anota a resposta. Com o nome, a pessoa sai daqui e passa para Pessoas e cobrança.
const dias = (n) => (n === 0 ? 'enviada hoje' : `esperando há ${n} dia${n === 1 ? '' : 's'}`)

function Etiqueta({ p }) {
  if (p.situacao === 'aguardando') return <span className={`etiqueta ${p.envio.dias >= 3 ? 'vermelho' : 'amarelo'}`}>{dias(p.envio.dias)}</span>
  if (p.situacao === 'nao_reconheceu') return <span className="etiqueta cinza">Síndico não reconheceu</span>
  return <span className="etiqueta azul">Falta enviar a foto</span>
}

function Cartao({ p, semTelefone, recarregar, setOk, setErro }) {
  const { pode } = useAuth()
  const [res, setRes] = useState(null)
  const [respondendo, setRespondendo] = useState(false)
  async function enviar() {
    setErro(''); setOk(''); setRes(null)
    try { setRes(await enviarFotoDaPessoa(p, p.ocorrencia?.id)); recarregar() } catch (e) { setErro(e.message) }
  }
  const espera = p.situacao === 'aguardando'
  return (
    <li className="cartao pendencia" data-testid="identificar">
      <div className="pendencia-topo">
        {p.tem_foto ? <Miniatura caminho={`/pessoas/${p.id}/midia/foto`} v={p.foto_v} /> : <div className="midia-vazia mini-foto">Sem foto</div>}
        <div className="pendencia-info">
          <strong>{p.rotulo}</strong>
          <span className="sutil">{p.mercadinho_nome}</span>
          {p.ocorrencia && <span className="sutil">Ocorrência #{p.ocorrencia.numero} · {dataHora(p.ocorrencia.data_hora)}</span>}
          {p.envio && <span className="sutil">Foto enviada em {dataHora(p.envio.data)}{p.envio.sindico_nome ? ` para ${p.envio.sindico_nome}` : ''}{p.envio.vezes > 1 ? ` · ${p.envio.vezes} vezes` : ''}</span>}
          <span className="linha-etiquetas"><Etiqueta p={p} />{p.reincidente && <span className="etiqueta amarelo">Reincidente · {p.ocorrencias} ocorrências</span>}</span>
        </div>
      </div>
      {semTelefone && !espera && <p className="sutil">Este mercadinho está sem o telefone do síndico. Preencha na tela Mercadinhos.</p>}
      {respondendo
        ? <FormBaixa e={{ id: p.envio.id }} rotulo="Salvar resposta" aoCancelar={() => setRespondendo(false)} aoSalvar={(r) => {
          setRespondendo(false)
          setOk(r.envio.resultado === 'identificado'
            ? `Resposta anotada: ${r.envio.identificado.nome} já está em Pessoas e cobrança.`
            : `Resposta anotada: o síndico não reconheceu ${p.rotulo}.`)
          recarregar()
        }} />
        : (
          <div className="acoes">
            {espera && <button type="button" onClick={() => { setErro(''); setOk(''); setRes(null); setRespondendo(true) }}>Síndico respondeu</button>}
            <button type="button" className={espera ? 'secundario' : ''} onClick={enviar} disabled={!p.tem_foto}>{p.envio ? 'Enviar a foto de novo' : 'Enviar foto ao síndico'}</button>
            {pode(['pessoas', 'cobranca', 'ocorrencias']) && <Link className="botao secundario" to={`/pessoas?id=${p.id}`} state={{ daLista: true }}>Ver ficha</Link>}
          </div>
        )}
      <ResultadoWhatsApp r={res} />
    </li>
  )
}

export default function Identificar({ d, recarregar }) {
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [merc, setMerc] = useState('')
  const [anteriores, setAnteriores] = useState(false)
  if (!d) return null
  const lista = d.pessoas.filter((p) => !merc || p.mercadinho_id === merc)
  const semTelefone = new Set(d.mercadinhos.filter((m) => !m.sindico_telefone).map((m) => m.id))
  return (
    <>
      <p className="sutil">Quem foi visto nas câmeras e ainda não tem nome. Envie a foto ao síndico e anote a resposta: com o nome, a pessoa passa para a cobrança.</p>
      {d.mercadinhos.length > 1 && (
        <div className="filtros">
          <div><label htmlFor="id-merc">Mercadinho</label>
            <select id="id-merc" value={merc} onChange={(e) => setMerc(e.target.value)}>
              <option value="">Todos</option>
              {d.mercadinhos.map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
            </select></div>
        </div>
      )}
      <Aviso erro={erro} ok={ok} />
      {lista.length === 0 && <p className="cartao">Ninguém para identificar.</p>}
      <ul className="lista">
        {lista.map((p) => <Cartao key={p.id} p={p} semTelefone={semTelefone.has(p.mercadinho_id)} recarregar={recarregar} setOk={setOk} setErro={setErro} />)}
      </ul>
      <button type="button" className="link" aria-expanded={anteriores} onClick={() => setAnteriores(!anteriores)}>{anteriores ? 'Esconder respostas anteriores' : 'Ver respostas anteriores'}</button>
      {anteriores && <Acompanhamento inicial="respondido" mercadinhos={d.mercadinhos.map((m) => ({ mercadinho_id: m.id, mercadinho_nome: m.nome }))} />}
    </>
  )
}
