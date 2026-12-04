import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { dataHora } from '../formatos'

// Os 3 arquivos do TouchPay. As colunas são sempre as mesmas, então o app reconhece sozinho.
export const ARQUIVOS = [
  { tipo: 'picklist', nome: 'Picklist', onde: ['Estoque', 'Picklist'],
    serve: 'O que cada mercadinho precisa: código de barras, descrição, categoria e quantidade a comprar.' },
  { tipo: 'precos', nome: 'Tabela de preços', onde: ['Vendas', 'Tabela de preço'],
    serve: 'Preço de venda do mercadinho. O preço de compra é calculado pelo percentual dos parâmetros (60%).' },
  { tipo: 'validades', nome: 'Produtos a vencer', onde: ['Estoque', 'Relatórios operacionais', 'Produtos a vencer'],
    serve: 'Validade e quantidade de cada produto, para planejar a compra e as transferências entre mercadinhos.' },
]
const NOME = Object.fromEntries(ARQUIVOS.map((a) => [a.tipo, a.nome]))

function textoResumo(tipo, r) {
  if (!r) return ''
  if (tipo === 'picklist') {
    return `${r.produtos} produtos, ${r.com_necessidade} para repor (${r.unidades} un)` +
      `${r.sairam ? `, ${r.sairam} saíram do picklist` : ''}${r.novos_no_cadastro ? `, ${r.novos_no_cadastro} novos no cadastro` : ''}`
  }
  if (tipo === 'precos') return `${r.produtos} preços${r.novos_no_cadastro ? `, ${r.novos_no_cadastro} novos no cadastro` : ''}`
  return `${r.linhas} registros de ${r.produtos} produtos: ${r.vencidos} vencidos, ${r.vencendo} vencendo`
}

function Quadro({ arq, mercadinhos, aoImportar }) {
  const [arquivo, setArquivo] = useState(null)
  const [mercadinhoId, setMercadinhoId] = useState('')
  const [vinculos, setVinculos] = useState({})
  const [previa, setPrevia] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const campoArquivo = useRef(null)
  const [versao, setVersao] = useState(0)
  const id = `arq-${arq.tipo}`

  function formulario() {
    const f = new FormData()
    f.append('arquivo', arquivo)
    f.append('tipo', arq.tipo)
    if (mercadinhoId) f.append('mercadinho_id', mercadinhoId)
    f.append('vinculos', JSON.stringify(vinculos))
    return f
  }

  async function conferir() {
    setErro(''); setOk(''); setPrevia(null)
    if (!arquivo) { setErro('Escolha o arquivo.'); return }
    if (arq.tipo === 'precos' && !mercadinhoId) { setErro('Escolha de qual mercadinho é esta tabela de preços.'); return }
    setOcupado(true)
    try { setPrevia(await api('/importacao/previa', { metodo: 'POST', formulario: formulario() })) }
    catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }

  async function confirmar() {
    setErro(''); setOcupado(true)
    try {
      const r = await api('/importacao/confirmar', { metodo: 'POST', formulario: formulario() })
      setOk(`Importado: ${r.pontos.map((p) => `${p.mercadinho_nome} (${textoResumo(arq.tipo, p.resumo)})`).join('; ')}.`)
      setPrevia(null); setArquivo(null); setVinculos({})
      if (campoArquivo.current) campoArquivo.current.value = ''
      setVersao((v) => v + 1)
      aoImportar()
    } catch (e) { setErro(e.erros?.length ? `${e.message} ${e.erros.join(' ')}` : e.message) } finally { setOcupado(false) }
  }

  const semMercadinho = (previa?.pontos || []).filter((p) => p.codigo && !p.mercadinho_id)
  return (
    <div className="cartao quadro-importacao" data-testid={`quadro-${arq.tipo}`}>
      <h3>{arq.nome}</h3>
      <p className="onde">No TouchPay: <strong>{arq.onde.join(' › ')}</strong></p>
      <p className="sutil">{arq.serve}</p>
      {arq.tipo === 'precos' && (
        <>
          <label htmlFor={`merc-${arq.tipo}`}>Mercadinho desta tabela</label>
          <select id={`merc-${arq.tipo}`} value={mercadinhoId} onChange={(e) => { setMercadinhoId(e.target.value); setPrevia(null) }}>
            <option value="">Escolha…</option>
            {mercadinhos.map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
          </select>
        </>
      )}
      <label htmlFor={id}>Arquivo (.xlsx)</label>
      <input key={versao} id={id} ref={campoArquivo} type="file" accept=".xlsx,.xls"
        onChange={(e) => { setArquivo(e.target.files[0] || null); setPrevia(null); setErro(''); setOk('') }} />
      <Aviso erro={erro} ok={ok} />
      {previa && semMercadinho.length > 0 && (
        <div className="ligar-ponto">
          {semMercadinho.map((p) => (
            <div key={p.codigo}>
              <label htmlFor={`ponto-${arq.tipo}-${p.codigo}`}>Ponto {p.codigo} - {p.nome} é qual mercadinho?</label>
              <select id={`ponto-${arq.tipo}-${p.codigo}`} value={vinculos[p.codigo] || ''}
                onChange={(e) => setVinculos({ ...vinculos, [p.codigo]: e.target.value })}>
                <option value="">Escolha…</option>
                {mercadinhos.filter((m) => !m.codigo_touchpay).map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
              </select>
            </div>
          ))}
          <p className="sutil">Só na primeira vez: depois o app reconhece o ponto sozinho.</p>
        </div>
      )}
      {previa && !previa.ok && semMercadinho.length === 0 && (
        <ul className="erros" role="alert">{previa.erros.map((x) => <li key={x}>{x}</li>)}</ul>
      )}
      {previa?.ok && (
        <ul className="mini resumo-importacao" data-testid={`resumo-${arq.tipo}`}>
          {previa.pontos.map((p) => (
            <li key={p.codigo || p.mercadinho_id}><strong>{p.mercadinho_nome}</strong>: {textoResumo(arq.tipo, p.resumo)}</li>
          ))}
        </ul>
      )}
      <div className="acoes">
        {previa?.ok
          ? <>
            <button onClick={confirmar} disabled={ocupado}>Confirmar importação</button>
            <button className="secundario" onClick={() => setPrevia(null)}>Voltar</button>
          </>
          : <button onClick={conferir} disabled={ocupado}>{ocupado ? 'Lendo…' : 'Conferir arquivo'}</button>}
      </div>
    </div>
  )
}

export default function Importacao() {
  const [mercadinhos, setMercadinhos] = useState([])
  const [historico, setHistorico] = useState([])

  const carregar = () => {
    api('/importacao/mercadinhos').then(setMercadinhos).catch(() => {})
    api('/importacao/historico').then(setHistorico).catch(() => {})
  }
  useEffect(carregar, [])

  return (
    <section>
      <h2>Importar do TouchPay</h2>
      <p className="sutil">Exporte cada arquivo no TouchPay e envie no quadro dele. Cada arquivo substitui o anterior daquele mercadinho.</p>
      <div className="quadros-importacao">
        {ARQUIVOS.map((a) => <Quadro key={a.tipo} arq={a} mercadinhos={mercadinhos} aoImportar={carregar} />)}
      </div>

      <h3 style={{ marginTop: '1.5rem' }}>Últimas importações</h3>
      {historico.length === 0 && <p className="sutil">Nenhuma importação ainda.</p>}
      <ul className="lista">
        {historico.map((h) => (
          <li key={h.id} className="cartao">
            <strong>{NOME[h.tipo] || 'Planilha antiga'} · {h.mercadinho_nome}</strong>
            <div className="sutil">{dataHora(h.data)} · {h.funcionario_nome} · {h.arquivo}</div>
            {NOME[h.tipo] && <div>{textoResumo(h.tipo, h.resumo)}</div>}
          </li>
        ))}
      </ul>
    </section>
  )
}
