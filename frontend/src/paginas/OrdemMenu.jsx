import { useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import { avisarOrdemMenu } from '../ordemMenu'
import { useAuth } from '../auth'
import { comLinksEscondidos, montarGrupos, telasDoModelo } from '../telas'

// Converte para o formato editável: [{ nome, caminhos }], com todas as telas do app.
const editavel = (salvos, telas, novo) => montarGrupos(salvos, telas, { manterVazios: true, novo }).map((g) => ({ nome: g.nome, caminhos: g.telas.map((t) => t.caminho) }))

export default function OrdemMenu() {
  const { novo } = useAuth()
  const telas = telasDoModelo(novo)
  const NOME_TELA = Object.fromEntries(telas.map((t) => [t.caminho, t.nome]))
  const paraEdicao = (g) => editavel(g, telas, novo)
  const [salvos, setSalvos] = useState([])
  const [grupos, setGrupos] = useState(null)
  const [mudou, setMudou] = useState(false)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')
  const [arrastando, setArrastando] = useState(null) // caminho do link que está sendo arrastado
  const [alvo, setAlvo] = useState(null)

  useEffect(() => {
    api('/menu/ordem').then((d) => { setSalvos(d.grupos); setGrupos(paraEdicao(d.grupos)) }).catch((e) => { setErro(e.message); setGrupos(paraEdicao([])) })
  }, [novo]) // eslint-disable-line react-hooks/exhaustive-deps

  function alterar(novos) { setGrupos(novos); setMudou(true); setOk('') }
  const copia = () => grupos.map((g) => ({ ...g, caminhos: [...g.caminhos] }))

  // Sobe/desce o link; no começo do grupo passa para o fim do grupo de cima (e vice-versa).
  function moverLink(gi, li, dir) {
    const n = copia()
    const [c] = n[gi].caminhos.splice(li, 1)
    const destino = li + dir
    if (destino < 0) n[gi - 1].caminhos.push(c)
    else if (destino > n[gi].caminhos.length) n[gi + 1].caminhos.unshift(c)
    else n[gi].caminhos.splice(destino, 0, c)
    alterar(n)
  }

  function trocarGrupo(gi, li, novoGi) {
    const n = copia()
    const [c] = n[gi].caminhos.splice(li, 1)
    n[novoGi].caminhos.push(c)
    alterar(n)
  }

  function moverGrupo(gi, dir) {
    const n = copia()
    const [g] = n.splice(gi, 1)
    n.splice(gi + dir, 0, g)
    alterar(n)
  }

  function renomear(gi, nome) {
    const n = copia()
    n[gi].nome = nome
    alterar(n)
  }

  function novoGrupo() {
    const nomes = new Set(grupos.map((g) => g.nome.trim().toLowerCase()))
    let nome = 'Novo grupo', i = 2
    while (nomes.has(nome.toLowerCase())) nome = `Novo grupo ${i++}`
    alterar([...copia(), { nome, caminhos: [] }])
  }

  function apagarGrupo(gi) {
    alterar(copia().filter((_, i) => i !== gi))
  }

  // Arrastar (PC): soltar sobre um link coloca antes dele; soltar no espaço do grupo coloca no fim.
  function soltar(gi, antesDe) {
    if (!arrastando || arrastando === antesDe) return limparArraste()
    const n = copia()
    for (const g of n) g.caminhos = g.caminhos.filter((c) => c !== arrastando)
    const lista = n[gi].caminhos
    const pos = antesDe ? lista.indexOf(antesDe) : -1
    if (pos >= 0) lista.splice(pos, 0, arrastando)
    else lista.push(arrastando)
    alterar(n)
    limparArraste()
  }
  function limparArraste() { setArrastando(null); setAlvo(null) }

  async function salvar() {
    setErro(''); setOk('')
    try {
      const r = await api('/menu/ordem', { metodo: 'PUT', corpo: { grupos: comLinksEscondidos(grupos, salvos, telas) } })
      setSalvos(r.grupos)
      setGrupos(paraEdicao(r.grupos))
      setMudou(false)
      avisarOrdemMenu(r.grupos)
      setOk('Menu salvo. A nova arrumação já vale para todos os usuários.')
    } catch (e) { setErro(e.message) }
  }

  async function voltarPadrao() {
    setErro(''); setOk('')
    try {
      await api('/menu/ordem', { metodo: 'DELETE' })
      setSalvos([])
      setGrupos(paraEdicao([]))
      setMudou(false)
      avisarOrdemMenu([])
      setOk('O menu voltou aos grupos padrão.')
    } catch (e) { setErro(e.message) }
  }

  if (!grupos) return <section><h2>Ordem do menu</h2><p className="sutil">Carregando…</p></section>

  const total = grupos.length
  return (
    <section>
      <div className="cabecalho">
        <h2>Ordem do menu</h2>
        <button type="button" className="secundario" onClick={novoGrupo}>Novo grupo</button>
      </div>
      <p className="sutil">
        A arrumação vale para todos os usuários; cada um vê só as telas do seu perfil. Use ↑ e ↓ para mudar a ordem
        (no PC também dá para arrastar o link). Início fica sempre em primeiro e Minha senha em último.
      </p>
      <Aviso erro={erro} ok={ok} />

      <div className="ordem-grupos">
        {grupos.map((g, gi) => (
          <div key={gi} className="cartao ordem-grupo" data-testid={`grupo-${gi}`}>
            <div className="ordem-topo">
              <input aria-label={`Nome do grupo ${gi + 1}`} value={g.nome} maxLength={40} onChange={(e) => renomear(gi, e.target.value)} />
              <button type="button" className="secundario botao-mini" aria-label={`Subir grupo ${g.nome}`} disabled={gi === 0} onClick={() => moverGrupo(gi, -1)}>↑</button>
              <button type="button" className="secundario botao-mini" aria-label={`Descer grupo ${g.nome}`} disabled={gi === total - 1} onClick={() => moverGrupo(gi, 1)}>↓</button>
              <button type="button" className="secundario pequeno" disabled={g.caminhos.length > 0} onClick={() => apagarGrupo(gi)}
                title={g.caminhos.length ? 'Mova os links para outro grupo antes de apagar' : ''}>Apagar grupo</button>
            </div>
            <ul className={`ordem-links ${alvo === `g${gi}` ? 'alvo' : ''}`} aria-label={`Links do grupo ${g.nome}`}
              onDragOver={(e) => { e.preventDefault(); if (alvo !== `g${gi}` && !String(alvo).startsWith('/')) setAlvo(`g${gi}`) }}
              onDragLeave={() => setAlvo(null)}
              onDrop={(e) => { e.preventDefault(); soltar(gi, null) }}>
              {g.caminhos.length === 0 && <li className="sutil">Grupo vazio. Mova links para cá ou apague o grupo.</li>}
              {g.caminhos.map((c, li) => {
                const primeiro = gi === 0 && li === 0
                const ultimo = gi === total - 1 && li === g.caminhos.length - 1
                const nome = NOME_TELA[c]
                return (
                  <li key={c} className={`ordem-link ${arrastando === c ? 'arrastando' : ''} ${alvo === c ? 'alvo' : ''}`} draggable
                    onDragStart={(e) => { setArrastando(c); e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', c) }}
                    onDragEnd={limparArraste}
                    onDragOver={(e) => { e.preventDefault(); e.stopPropagation(); if (alvo !== c) setAlvo(c) }}
                    onDrop={(e) => { e.preventDefault(); e.stopPropagation(); soltar(gi, c) }}>
                    <span aria-hidden="true">⠿</span>
                    <span className="nome">{nome}</span>
                    <button type="button" className="secundario botao-mini" aria-label={`Subir ${nome}`} disabled={primeiro} onClick={() => moverLink(gi, li, -1)}>↑</button>
                    <button type="button" className="secundario botao-mini" aria-label={`Descer ${nome}`} disabled={ultimo} onClick={() => moverLink(gi, li, 1)}>↓</button>
                    {total > 1 && (
                      <select aria-label={`Mover ${nome} para o grupo`} value="" onChange={(e) => trocarGrupo(gi, li, Number(e.target.value))}>
                        <option value="">Mover para…</option>
                        {grupos.map((o, oi) => oi !== gi && <option key={oi} value={oi}>{o.nome || `Grupo ${oi + 1}`}</option>)}
                      </select>
                    )}
                  </li>
                )
              })}
            </ul>
          </div>
        ))}
      </div>

      <div className="acoes" style={{ marginTop: '1rem' }}>
        <button type="button" onClick={salvar} disabled={!mudou}>Salvar</button>
        <button type="button" className="secundario" onClick={voltarPadrao}>Voltar ao padrão</button>
        {mudou && <span className="sutil">Há mudanças não salvas.</span>}
      </div>
    </section>
  )
}
