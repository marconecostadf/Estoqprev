import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import { useAuth } from '../auth'
import Aviso from '../componentes/Aviso'
import Midia from '../componentes/Midia'
import SoltarArquivo from '../componentes/SoltarArquivo'
import MontarOrcamento from '../componentes/MontarOrcamento'
import { ehPC, enviarFotoDaPessoa } from '../componentes/enviarSindico'
import ResultadoWhatsApp from '../componentes/ResultadoWhatsApp'
import Telefone from '../componentes/Telefone'
import { dataHora, real, mascaraTelefone } from '../formatos'
import { MarcaContato, desfazerContatoPessoa, meioDoContato, registrarContatoPessoa } from '../componentes/ContatoCobranca'
import CampoBusca from '../componentes/CampoBusca'
import JuntarPessoas from '../componentes/JuntarPessoas'
import { MidiaProtegida } from '../componentes/Midia'

const SITUACAO = { aberto: 'Em montagem', pendente: 'Evento/pendente', pago: 'Recuperado', cancelado: 'Cancelado' }

function Comparar({ mercadinhoId, foto, previa, aoEscolher }) {
  const [res, setRes] = useState(null)
  useEffect(() => {
    if (!foto || !mercadinhoId) return
    const fd = new FormData(); fd.append('mercadinho_id', mercadinhoId); fd.append('foto', foto)
    setRes(null)
    api('/pessoas/comparar', { metodo: 'POST', formulario: fd }).then(setRes).catch(() => setRes({ candidatos: [], automatico: false }))
  }, [mercadinhoId, foto])
  if (!res) return <p className="sutil">Procurando pessoas já cadastradas…</p>
  if (res.candidatos.length === 0) return <p className="sutil">Nenhuma pessoa cadastrada neste mercadinho ainda.</p>
  return (
    <div className="comparar" data-testid="comparar">
      <h4>Já está cadastrada? Compare com a foto nova</h4>
      <p className="sutil">{res.automatico && res.rosto_encontrado ? 'Ordenado pela semelhança do reconhecimento automático. Confira a olho antes de escolher.' : res.automatico ? 'Não achei rosto na foto nova. Compare a olho. Quem deve aparece primeiro.' : 'Compare a olho. Quem deve aparece primeiro.'}</p>
      <div className="comparar-grade">
        <div className="comparar-nova"><img src={previa} alt="Foto nova" className="foto-pessoa" /><strong>Foto nova</strong></div>
        {res.candidatos.map((c) => (
          <div key={c.id} className="comparar-item" data-testid="candidato">
            <Midia pessoaId={c.id} />
            <strong>{c.rotulo || c.nome || 'Não identificada'}</strong>
            <span className="sutil">{c.apartamento || ''}{c.saldo_pendente > 0 ? ` · deve ${real(c.saldo_pendente)}` : ''}</span>
            {c.semelhanca != null && <span className={`etiqueta ${c.semelhanca >= (res.semelhanca_minima || 75) ? 'verde' : 'cinza'}`}>{c.semelhanca}% parecida</span>}
            <button type="button" className="pequeno" onClick={() => aoEscolher(c.id)}>É esta pessoa</button>
          </div>
        ))}
      </div>
    </div>
  )
}

function NovaPessoa({ mercadinhos, aoCriar, aoCancelar, aoAbrir }) {
  const [f, setF] = useState({ mercadinho_id: mercadinhos[0]?.id || '', nome: '', telefone: '', apartamento: '', observacao: '' })
  const [foto, setFoto] = useState(null)
  const [previa, setPrevia] = useState(null)
  const [erro, setErro] = useState('')
  const campo = (k) => (e) => setF({ ...f, [k]: k === 'telefone' ? mascaraTelefone(e.target.value) : e.target.value })
  useEffect(() => () => previa && URL.revokeObjectURL(previa), [previa])

  async function enviar(e) {
    e.preventDefault(); setErro('')
    if (!foto) return setErro('A foto é obrigatória.')
    const fd = new FormData()
    Object.entries(f).forEach(([k, v]) => fd.append(k, v))
    fd.append('foto', foto)
    try { aoCriar(await api('/pessoas', { metodo: 'POST', formulario: fd })) } catch (err) { setErro(err.message) }
  }
  return (
    <form className="cartao formulario" onSubmit={enviar} aria-label="Nova pessoa">
      <h3>Nova pessoa</h3>
      <label>Mercadinho
        <select value={f.mercadinho_id} onChange={campo('mercadinho_id')} required>
          {mercadinhos.map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
        </select>
      </label>
      <SoltarArquivo rotulo="Foto (das câmeras do mercado)" accept="image/*" capture="environment" dica="foto exportada do SIM Next"
        nomeAtual={foto?.name} aoEscolher={(a) => { setFoto(a); setPrevia(URL.createObjectURL(a)) }} />
      {previa && <Comparar mercadinhoId={f.mercadinho_id} foto={foto} previa={previa} aoEscolher={aoAbrir} />}
      <p className="sutil">Nome, telefone e apartamento são opcionais: preencha quando souber (por exemplo, depois da resposta do síndico).</p>
      <div className="linha-campos">
        <label>Nome<input value={f.nome} onChange={campo('nome')} /></label>
        <label>Telefone (WhatsApp)<input value={f.telefone} onChange={campo('telefone')} inputMode="tel" placeholder="(61) 99999-9999" /></label>
        <label>Apartamento<input value={f.apartamento} onChange={campo('apartamento')} /></label>
      </div>
      <label>Observação<input value={f.observacao} onChange={campo('observacao')} placeholder="ex.: camisa azul, 14h20" /></label>
      <Aviso erro={erro} />
      <div className="acoes">
        <button type="submit">{foto ? 'Não é nenhuma delas: cadastrar nova pessoa' : 'Cadastrar'}</button>
        <button type="button" className="secundario" onClick={aoCancelar}>Cancelar</button>
      </div>
    </form>
  )
}

function Sindico({ d, setOk, setErro, recarregar }) {
  const p = d.pessoa
  const [res, setRes] = useState(null)
  async function enviar() {
    setErro(''); setOk(''); setRes(null)
    try {
      setRes(await enviarFotoDaPessoa(p))
      recarregar()
    } catch (err) { setErro(err.message) }
  }
  return (
    <div className="cartao">
      <h3>Identificar pelo síndico</h3>
      <p className="sutil">Vai só a foto, sem a lista de produtos, pedindo a identificação{d.sindico.nome ? ` a ${d.sindico.nome}` : ''}.
        {!d.sindico.telefone && ' Cadastre o telefone do síndico na tela Síndicos.'}</p>
      <button onClick={enviar} disabled={!p.tem_foto}>Enviar foto ao síndico</button>
      <ResultadoWhatsApp r={res} />
      {d.envios_sindico.length > 0 && (
        <ul className="mini">
          {d.envios_sindico.map((e) => (
            <li key={e.id} className="sutil" data-testid="envio-sindico">
              {dataHora(e.data)} · {e.funcionario_nome} enviou para {e.sindico_nome || 'o síndico'}{e.sindico_telefone && <> · <Telefone numero={e.sindico_telefone} de={e.sindico_nome || 'síndico'} /></>} · {e.canal === 'compartilhar' ? 'celular' : 'PC'}{e.reenvios?.length ? ` · enviado ${e.reenvios.length + 1} vezes` : ''}
              {' · '}{e.situacao === 'respondido' ? (e.resultado === 'identificado' ? `síndico identificou em ${dataHora(e.respondido_em)}` : `síndico não reconheceu (${dataHora(e.respondido_em)})`) : 'aguardando resposta'}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Detalhe({ id, voltar, abrirOutra }) {
  const { pode } = useAuth()
  const [d, setD] = useState(null)
  const [aberto, setAberto] = useState(null)
  const [edit, setEdit] = useState(null)
  const [versao, setVersao] = useState(0)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [juntando, setJuntando] = useState(false)
  const editar = pode('pessoas')

  const carregar = useCallback(() => {
    api(`/pessoas/${id}`).then((x) => { setD(x); setEdit({ nome: x.pessoa.nome || '', telefone: mascaraTelefone(x.pessoa.telefone), apartamento: x.pessoa.apartamento || '', observacao: x.pessoa.observacao || '', responsavel_nome: x.pessoa.responsavel_nome || '', responsavel_telefone: mascaraTelefone(x.pessoa.responsavel_telefone), responsavel_parentesco: x.pessoa.responsavel_parentesco || '' }) }).catch((e) => setErro(e.message))
    if (editar) api(`/pessoas/${id}/orcamento`).then(setAberto).catch(() => {})
  }, [id, editar])
  useEffect(() => { carregar() }, [carregar])

  async function salvar(e) {
    e.preventDefault(); setErro(''); setOk('')
    try { await api(`/pessoas/${id}`, { metodo: 'PUT', corpo: edit }); setOk('Dados salvos.'); carregar() } catch (err) { setErro(err.message) }
  }
  async function subir(tipo, arquivo) {
    if (!arquivo) return
    setErro(''); setOk('')
    const fd = new FormData(); fd.append('arquivo', arquivo)
    try { await api(`/pessoas/${id}/midia/${tipo}`, { metodo: 'PUT', formulario: fd }); setVersao(versao + 1); setOk(tipo === 'video' ? 'Vídeo enviado.' : 'Foto trocada.'); carregar() } catch (err) { setErro(err.message) }
  }

  if (!d) return <Aviso erro={erro} />
  const p = d.pessoa
  // tocar no WhatsApp ou na ligação marca "Entrado em contato" em quem está devendo (o servidor confere)
  const setContatos = (contatos) => setD((x) => ({ ...x, contatos_cobranca: contatos }))
  const contatar = (canal) => registrarContatoPessoa(id, canal).then(setContatos).catch((e) => setErro(`O contato não foi marcado: ${e.message}`))
  const fechados = d.orcamentos.filter((o) => o.situacao !== 'aberto')
  return (
    <>
      <button className="secundario" onClick={voltar}>← Voltar para a lista</button>
      <Aviso erro={erro} ok={ok} />
      <div className="pessoa-topo cartao">
        <div>
          {p.tem_foto ? <Midia pessoaId={id} versao={versao} className="grande" /> : <div className="midia-vazia grande">Foto apagada pelo prazo</div>}
        </div>
        <div className="pessoa-dados">
          <h3>{p.rotulo || p.nome || 'Pessoa não identificada'}</h3>
          {!p.nome && <p className="sutil">Ainda sem nome. Quando souber quem é, preencha os dados abaixo: todo o histórico fica junto.</p>}
          <div className="sutil">{p.mercadinho_nome}{p.apartamento ? ` · apto ${p.apartamento}` : ''}{p.telefone && <> · <Telefone numero={p.telefone} de={p.rotulo || p.nome} aoContatar={contatar} /></>}</div>
          {(p.responsavel_nome || p.responsavel_telefone) && <div><span className="etiqueta amarelo">Responsável</span> {p.responsavel_nome}{p.responsavel_parentesco ? ` (${p.responsavel_parentesco})` : ''}{p.responsavel_telefone && <> · <Telefone numero={p.responsavel_telefone} de={p.responsavel_nome || 'responsável'} aoContatar={contatar} /></>}</div>}
          {d.orcamentos.some((o) => o.situacao === 'pendente') && (
            <MarcaContato contatos={d.contatos_cobranca} aoMudar={setContatos} aoErro={setErro} aoDesfazer={(cid) => desfazerContatoPessoa(id, cid)} />
          )}
          {p.observacao && <div className="sutil">{p.observacao}</div>}
          <div className="sutil">Cadastrada em {dataHora(p.criado_em)} por {p.criado_por_nome}</div>
          {p.tem_video && <Midia pessoaId={id} tipo="video" versao={versao} />}
          {editar && (
            <SoltarArquivo rotulo="Trocar a foto" accept="image/*" capture="environment" aoEscolher={(a) => subir('foto', a)} />
          )}
          {editar && ehPC() && (
            <div className="so-pc">
              <SoltarArquivo rotulo="Vídeo do momento (até 50 MB)" accept="video/*" dica="vídeo exportado do SIM Next" aoEscolher={(a) => subir('video', a)} />
            </div>
          )}
        </div>
      </div>
      {p.outras_fotos?.length > 0 && (
        <div className="cartao">
          <h3>Outras fotos ({p.outras_fotos.length})</h3>
          <ul className="miniaturas">
            {p.outras_fotos.map((f) => (
              <li key={f.id} data-testid="outra-foto">
                <MidiaProtegida caminho={`/pessoas/${id}/outras-fotos/${f.id}`} alt={`Foto de ${f.de || 'outra pessoa'}`} />
                <span className="sutil">era {f.de}{f.em ? ` · juntada em ${dataHora(f.em)}` : ''}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {editar && !juntando && <button type="button" className="secundario" onClick={() => setJuntando(true)}>Juntar com outra pessoa</button>}
      {editar && juntando && (
        <JuntarPessoas pessoa={{ ...p, ocorrencias: d.ocorrencias.length, saldo_pendente: d.orcamentos.filter((o) => o.situacao === 'pendente').reduce((s, o) => s + (o.saldo || 0), 0) }} aoFechar={() => setJuntando(false)}
          aoJuntar={(r) => {
            setJuntando(false)
            if (r.pessoa.id !== id) abrirOutra(r.pessoa.id)
            else { setOk(`Pessoas juntadas: ${r.movidos.ocorrencias} ocorrência(s) e ${r.movidos.orcamentos} dívida(s) passaram para ${r.pessoa.rotulo}.`); setVersao(versao + 1); carregar() }
          }} />
      )}
      {editar && edit && (
        <form className="cartao formulario" onSubmit={salvar} aria-label="Dados da pessoa">
          <h3>Dados da pessoa</h3>
          <div className="linha-campos">
            <label>Nome<input value={edit.nome} onChange={(e) => setEdit({ ...edit, nome: e.target.value })} /></label>
            <label>Telefone (WhatsApp)<input value={edit.telefone} onChange={(e) => setEdit({ ...edit, telefone: mascaraTelefone(e.target.value) })} inputMode="tel" placeholder="(61) 99999-9999" /></label>
            <label>Apartamento<input value={edit.apartamento} onChange={(e) => setEdit({ ...edit, apartamento: e.target.value })} /></label>
          </div>
          <p className="sutil">Responsável pela dívida, quando não é a pessoa da foto (ex.: menor de idade). A cobrança vai para ele.</p>
          <div className="linha-campos">
            <label>Nome do responsável<input value={edit.responsavel_nome} onChange={(e) => setEdit({ ...edit, responsavel_nome: e.target.value })} /></label>
            <label>Telefone do responsável<input value={edit.responsavel_telefone} onChange={(e) => setEdit({ ...edit, responsavel_telefone: mascaraTelefone(e.target.value) })} inputMode="tel" placeholder="(61) 99999-9999" /></label>
            <label>Parentesco<input value={edit.responsavel_parentesco} onChange={(e) => setEdit({ ...edit, responsavel_parentesco: e.target.value })} placeholder="ex.: mãe, pai" /></label>
          </div>
          <label>Observação<input value={edit.observacao} onChange={(e) => setEdit({ ...edit, observacao: e.target.value })} /></label>
          <button type="submit">Salvar dados</button>
        </form>
      )}
      {d.ocorrencias?.length > 0 && (
        <div className="cartao">
          <h3>Ocorrências ({d.ocorrencias.length})</h3>
          <ul className="lista">
            {d.ocorrencias.map((o) => (
              <li key={o.id} className="item sep" data-testid="ocorrencia-pessoa">
                <span>#{o.numero} · {dataHora(o.data_hora)}{o.valor != null && <> · <strong data-testid="valor-ocorrencia">{real(o.valor)}</strong></>}
                  <div className="sutil">{o.midias_apagadas ? 'fotos e vídeos apagados pelo prazo' : `${o.fotos} foto${o.fotos === 1 ? '' : 's'}${o.videos ? ` · ${o.videos} vídeo${o.videos === 1 ? '' : 's'}` : ''}`}</div>
                </span>
                {pode('ocorrencias') && <Link to={`/ocorrencias?id=${o.id}`} state={{ voltar: true, rotulo: 'Voltar para a pessoa' }}>Ver</Link>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {editar && <Sindico d={d} setOk={setOk} setErro={setErro} recarregar={carregar} />}
      {editar && aberto && (
        <div className="cartao">
          <h3>Orçamento</h3>
          <MontarOrcamento orcamento={aberto} aoMudar={(o) => { if (o.situacao === 'aberto') setAberto(o); else { setOk('Orçamento fechado e enviado para a cobrança.'); carregar() } }} />
        </div>
      )}
      {d.contatos_cobranca?.length > 0 && (
        <div className="cartao">
          <h3>Contatos de cobrança ({d.contatos_cobranca.length})</h3>
          <ul className="mini">
            {d.contatos_cobranca.map((c) => (
              <li key={c.id} data-testid="contato-cobranca">{dataHora(c.data)} · {meioDoContato(c.canal, c.origem)} · {c.funcionario_nome}</li>
            ))}
          </ul>
        </div>
      )}
      {fechados.length > 0 && (
        <div className="cartao">
          <h3>Dívidas</h3>
          <ul className="lista">
            {fechados.map((o) => (
              <li key={o.id} className="item sep" data-testid="divida">
                <span>
                  <span className={`etiqueta ${o.situacao === 'pago' ? 'verde' : o.situacao === 'pendente' ? 'vermelho' : 'cinza'}`}>{SITUACAO[o.situacao]}</span>{' '}
                  {o.unidades} un · total {real(o.total)}{o.situacao === 'pendente' ? ` · falta ${real(o.saldo)}` : ''}
                  <div className="sutil">{dataHora(o.fechado_em)}</div>
                </span>
                {o.situacao === 'pendente' && pode('cobranca') && <Link to={`/cobranca?o=${o.id}`}>Cobrar</Link>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  )
}

export default function Pessoas() {
  const { pode } = useAuth()
  const [dados, setDados] = useState(null)
  const [filtro, setFiltro] = useState({ mercadinho_id: '', busca: '', aba: 'devendo' })
  const [params, setParams] = useSearchParams()
  const [novo, setNovo] = useState(params.get('nova') === '1')
  // 14/12/2026: a pessoa aberta fica no endereço, para o Voltar da ocorrência (e o do celular) voltar nela
  const aberta = params.get('id')
  const location = useLocation()
  const navigate = useNavigate()
  function setAberta(pid) {
    if (pid) setParams({ id: pid }, { state: { daLista: true } })
    else if (location.state?.daLista) navigate(-1)
    else setParams({}, { replace: true })
  }
  const [erro, setErro] = useState('')

  const carregar = useCallback(() => {
    const q = new URLSearchParams()
    if (filtro.mercadinho_id) q.set('mercadinho_id', filtro.mercadinho_id)
    if (filtro.busca) q.set('busca', filtro.busca)
    if (filtro.aba === 'recebidos') q.set('aba', 'recebidos')
    const s = q.toString()
    api(`/pessoas${s ? `?${s}` : ''}`).then(setDados).catch((e) => setErro(e.message))
  }, [filtro])
  useEffect(() => { if (!aberta) carregar() }, [carregar, aberta])

  if (aberta) return <section><h2>Pessoas</h2><Detalhe key={aberta} id={aberta} voltar={() => setAberta(null)} abrirOutra={(pid) => setParams({ id: pid }, { replace: true, state: location.state })} /></section>
  return (
    <section>
      <div className="cabecalho">
        <h2>Pessoas</h2>
        {pode('pessoas') && !novo && <button onClick={() => setNovo(true)}>Nova pessoa</button>}
      </div>
      <p className="sutil">Quem levou produto sem pagar. A foto vem das câmeras do mercado e é apagada depois do prazo dos Parâmetros, contado do pagamento.</p>
      <Aviso erro={erro} />
      {novo && dados && <NovaPessoa mercadinhos={dados.mercadinhos} aoCancelar={() => setNovo(false)} aoCriar={(p) => { setNovo(false); setAberta(p.id) }} aoAbrir={(id) => { setNovo(false); setAberta(id) }} />}
      {/* 07/12/2026: quem pagou tudo sai daqui e vai para Recebidos; se voltar numa ocorrência, volta para cá */}
      <div className="abas" role="tablist">
        {[['devendo', 'Pessoas'], ['recebidos', 'Recebidos']].map(([k, nome]) => (
          <button key={k} type="button" role="tab" aria-selected={filtro.aba === k} className={filtro.aba === k ? 'aba ativa' : 'aba'}
            onClick={() => setFiltro({ ...filtro, aba: k })}>{nome}</button>
        ))}
      </div>
      {filtro.aba === 'recebidos' && <p className="sutil">Quem já pagou na totalidade. Se a pessoa aparecer numa nova ocorrência, volta para Pessoas como reincidente.</p>}
      <div className="filtros">
        <div>
          <label htmlFor="p-merc">Mercadinho</label>
          <select id="p-merc" value={filtro.mercadinho_id} onChange={(e) => setFiltro({ ...filtro, mercadinho_id: e.target.value })}>
            <option value="">Todos</option>
            {(dados?.mercadinhos || []).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
          </select>
        </div>
        <div>
          <label htmlFor="p-busca">Buscar (nome, telefone, apartamento ou nº)</label>
          <CampoBusca id="p-busca" value={filtro.busca} onChange={(e) => setFiltro({ ...filtro, busca: e.target.value })} />
        </div>
      </div>
      {dados && dados.pessoas.length === 0 && <p className="cartao">{filtro.aba === 'recebidos' ? 'Ninguém em Recebidos.' : 'Nenhuma pessoa com pagamento em aberto.'}</p>}
      <ul className="grade-pessoas">
        {(dados?.pessoas || []).map((p) => (
          <li key={p.id}>
            <button className="cartao pessoa-cartao" onClick={() => setAberta(p.id)} data-testid="pessoa">
              {p.tem_foto ? <Midia pessoaId={p.id} /> : <div className="midia-vazia">Foto apagada</div>}
              <strong>{p.rotulo || p.nome || 'Não identificada'}</strong>
              <span className="sutil">{p.mercadinho_nome}{p.apartamento ? ` · ${p.apartamento}` : ''}</span>
              <span data-testid="eventos-pessoa">{p.eventos ?? 0} {(p.eventos ?? 0) === 1 ? 'evento' : 'eventos'} · total <strong>{real(p.valor_eventos || 0)}</strong></span>
              {filtro.aba === 'recebidos'
                ? <span className="etiqueta verde">Pago{p.recebido_em ? ` em ${dataHora(p.recebido_em)}` : ''}</span>
                : p.saldo_pendente > 0 ? <span className="etiqueta vermelho">Deve {real(p.saldo_pendente)}</span> : <span className="etiqueta cinza">Sem pendência</span>}
              {p.enviado_sindico_em && <span className="etiqueta azul" title="Foto enviada ao síndico">Enviado ao síndico em {dataHora(p.enviado_sindico_em)}</span>}
              {p.contato_em && <span className="etiqueta verde" data-testid="contato-pessoa" title="Contato de cobrança">Entrado em contato em {dataHora(p.contato_em)} · {meioDoContato(p.contato_canal, p.contato_origem)}</span>}
              {p.reincidente && <span className="etiqueta amarelo">Reincidente · {p.ocorrencias} ocorrências</span>}
            </button>
          </li>
        ))}
      </ul>
    </section>
  )
}
