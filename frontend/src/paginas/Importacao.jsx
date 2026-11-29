import { useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'

const TIPOS = { mercadinho: 'Lista de um mercadinho', produtos: 'Cadastro de produtos' }
const ROTULOS_RESUMO = [
  ['atualizados', 'Atualizados'],
  ['novos', 'Novos'],
  ['inativados', 'Inativados'],
]
const dataHora = (d) => (d ? new Date(d).toLocaleString('pt-BR') : '—')

export default function Importacao() {
  const [campos, setCampos] = useState(null)
  const [mercadinhos, setMercadinhos] = useState([])
  const [historico, setHistorico] = useState([])
  const [tipo, setTipo] = useState('mercadinho')
  const [mercadinhoId, setMercadinhoId] = useState('')
  const [arquivo, setArquivo] = useState(null)
  const [linhaCab, setLinhaCab] = useState(1)
  const [leitura, setLeitura] = useState(null) // { colunas, amostra, total_linhas }
  const [mapa, setMapa] = useState({})
  const [previa, setPrevia] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [ocupado, setOcupado] = useState(false)

  async function carregarHistorico() {
    try { setHistorico(await api('/importacao/historico')) } catch { /* sem histórico */ }
  }
  useEffect(() => {
    api('/importacao/campos').then(setCampos).catch((e) => setErro(e.message))
    api('/importacao/mercadinhos').then(setMercadinhos).catch(() => {})
    carregarHistorico()
  }, [])

  function recomecar() {
    setArquivo(null); setLeitura(null); setMapa({}); setPrevia(null)
  }

  async function lerColunas(arq, t = tipo, linha) {
    setErro(''); setOk(''); setPrevia(null)
    if (!arq) return
    const f = new FormData()
    f.append('arquivo', arq)
    f.append('tipo', t)
    if (linha) f.append('linha_cabecalho', linha)
    setOcupado(true)
    try {
      const r = await api('/importacao/colunas', { metodo: 'POST', formulario: f })
      setLeitura(r)
      setLinhaCab(r.linha_cabecalho)
      const salvo = r.mapeamento_salvo || {}
      const novo = {}
      for (const c of campos?.[t] || []) {
        if (salvo[c.chave] && r.colunas.includes(salvo[c.chave])) novo[c.chave] = salvo[c.chave]
        else if (salvo[c.chave]) novo[c.chave] = salvo[c.chave] // mantém para acusar "coluna faltando"
      }
      setMapa(novo)
    } catch (e) { setErro(e.message); setLeitura(null) } finally { setOcupado(false) }
  }

  function formulario() {
    const f = new FormData()
    f.append('arquivo', arquivo)
    f.append('tipo', tipo)
    f.append('mapeamento', JSON.stringify(mapa))
    f.append('linha_cabecalho', linhaCab)
    if (tipo === 'mercadinho') f.append('mercadinho_id', mercadinhoId)
    return f
  }

  async function conferir() {
    setErro(''); setOk(''); setPrevia(null)
    if (tipo === 'mercadinho' && !mercadinhoId) { setErro('Escolha o mercadinho desta planilha.'); return }
    setOcupado(true)
    try { setPrevia(await api('/importacao/previa', { metodo: 'POST', formulario: formulario() })) }
    catch (e) { setErro(e.message) } finally { setOcupado(false) }
  }

  async function confirmar() {
    setErro(''); setOcupado(true)
    try {
      const r = await api('/importacao/confirmar', { metodo: 'POST', formulario: formulario() })
      setOk(`Importação concluída: ${r.resumo.atualizados} atualizados, ${r.resumo.novos} novos, ${r.resumo.inativados} inativados.`)
      recomecar()
      carregarHistorico()
      api('/importacao/mercadinhos').then(setMercadinhos).catch(() => {})
    } catch (e) {
      setErro(e.message)
      if (e.erros?.length) setPrevia({ ok: false, erros: e.erros })
    } finally { setOcupado(false) }
  }

  const amostraDe = (col) => {
    const i = leitura?.colunas.indexOf(col)
    if (i == null || i < 0) return ''
    return leitura.amostra.map((l) => l[i]).filter((v) => v != null && v !== '').slice(0, 2).join(' · ')
  }
  const merc = mercadinhos.find((m) => m.id === mercadinhoId)

  return (
    <section>
      <h2>Importar planilha</h2>
      <Aviso erro={erro} ok={ok} />

      <div className="cartao formulario">
        <label>Tipo de planilha
          <select value={tipo} onChange={(e) => { setTipo(e.target.value); recomecar() }}>
            {Object.entries(TIPOS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        {tipo === 'mercadinho' && (
          <label>Mercadinho
            <select value={mercadinhoId} onChange={(e) => { setMercadinhoId(e.target.value); setPrevia(null) }}>
              <option value="">Escolha…</option>
              {mercadinhos.map((m) => <option key={m.id} value={m.id}>{m.nome}</option>)}
            </select>
          </label>
        )}
        {merc && <p className="sutil">Última importação deste mercadinho: {dataHora(merc.ultima_importacao_em)}</p>}
        <label>Arquivo Excel (.xlsx ou .xls)
          <input type="file" accept=".xlsx,.xls,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel"
            onChange={(e) => { const a = e.target.files?.[0] || null; setArquivo(a); lerColunas(a) }} />
        </label>
        {leitura && (
          <label>Linha do cabeçalho (onde estão os nomes das colunas)
            <input type="number" min={1} value={linhaCab}
              onChange={(e) => setLinhaCab(Number(e.target.value) || 1)}
              onBlur={() => lerColunas(arquivo, tipo, linhaCab)} />
          </label>
        )}
      </div>

      {leitura && campos && (
        <div className="cartao formulario" aria-label="Mapeamento de colunas">
          <h3>Qual coluna corresponde a cada campo?</h3>
          <p className="sutil">{leitura.colunas.length} colunas e {leitura.total_linhas} linhas no arquivo. As colunas que não forem escolhidas são ignoradas. A escolha fica salva para os próximos envios.</p>
          {campos[tipo].map((c) => (
            <div key={c.chave}>
            <label htmlFor={`campo-${c.chave}`}>{c.nome}{c.obrigatorio ? ' *' : ''}</label>
              <select id={`campo-${c.chave}`} value={mapa[c.chave] || ''} onChange={(e) => { setMapa({ ...mapa, [c.chave]: e.target.value || undefined }); setPrevia(null) }}>
                <option value="">{c.obrigatorio ? 'Escolha a coluna…' : '(não usar)'}</option>
                {mapa[c.chave] && !leitura.colunas.includes(mapa[c.chave]) && (
                  <option value={mapa[c.chave]}>{mapa[c.chave]} (não existe neste arquivo)</option>
                )}
                {leitura.colunas.map((col, i) => <option key={i} value={col}>{col}</option>)}
              </select>
            {mapa[c.chave] && <span className="sutil">Ex.: {amostraDe(mapa[c.chave]) || '—'}</span>}
            </div>
          ))}
          <button onClick={conferir} disabled={ocupado}>{ocupado ? 'Aguarde…' : 'Conferir antes de importar'}</button>
        </div>
      )}

      {previa && !previa.ok && (
        <div className="cartao" role="alert" aria-label="Erros da planilha">
          <h3>A planilha tem erros. Nada foi importado.</h3>
          <ul>{previa.erros.map((e, i) => <li key={i}>{e}</li>)}</ul>
        </div>
      )}

      {previa?.ok && (
        <div className="cartao formulario" aria-label="Resumo da importação">
          <h3>Resumo ({previa.total} produtos no arquivo)</h3>
          <div className="resumo">
            {ROTULOS_RESUMO.map(([k, r]) => (
              <div key={k} className="numero" data-testid={`resumo-${k}`}><strong>{previa.resumo[k]}</strong><span>{r}</span></div>
            ))}
          </div>
          {tipo === 'mercadinho' && (
            <p className="sutil">
              {previa.resumo.reativados > 0 && `${previa.resumo.reativados} dos atualizados voltam a ficar ativos. `}
              {previa.resumo.novos_no_cadastro > 0 && `${previa.resumo.novos_no_cadastro} produtos novos também entram no cadastro geral. `}
              Inativados saem só deste mercadinho; nada é apagado.
            </p>
          )}
          {previa.exemplos?.inativados?.length > 0 && (
            <details><summary>Ver inativados</summary>
              <ul>{previa.exemplos.inativados.map((p) => <li key={p.codigo}>{p.codigo} — {p.nome}</li>)}</ul>
            </details>
          )}
          {previa.exemplos?.novos?.length > 0 && (
            <details><summary>Ver novos</summary>
              <ul>{previa.exemplos.novos.map((p) => <li key={p.codigo}>{p.codigo} — {p.nome}</li>)}</ul>
            </details>
          )}
          <div className="acoes">
            <button onClick={confirmar} disabled={ocupado}>Confirmar importação</button>
            <button className="secundario" onClick={() => setPrevia(null)}>Voltar</button>
          </div>
        </div>
      )}

      <h3 style={{ marginTop: '1.5rem' }}>Últimas importações</h3>
      {historico.length === 0 && <p className="sutil">Nenhuma importação ainda.</p>}
      <ul className="lista">
        {historico.map((h) => (
          <li key={h.id} className="cartao">
            <strong>{h.tipo === 'produtos' ? 'Cadastro de produtos' : h.mercadinho_nome}</strong>
            <div className="sutil">{dataHora(h.data)} · {h.funcionario_nome} · {h.arquivo}</div>
            <div>{h.resumo.atualizados} atualizados, {h.resumo.novos} novos, {h.resumo.inativados} inativados</div>
          </li>
        ))}
      </ul>
    </section>
  )
}
