import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { dataHora, mascaraTelefone, real } from '../formatos'
import { IconeTelefone, IconeWhatsApp } from './IconesTelefone'

export const CANAL_CONTATO = { whatsapp: 'WhatsApp', telefone: 'telefone' }
// "WhatsApp", "telefone" ou "WhatsApp (relatório de conferência)", quando o contato foi o envio do relatório
export const meioDoContato = (canal, origem) => `${CANAL_CONTATO[canal]}${origem === 'conferencia' ? ' (relatório de conferência)' : ''}`

// Grava o contato na hora do toque. keepalive: no celular o app sai da tela (abre o WhatsApp ou a ligação).
export const registrarContato = (ids, canal) =>
  api('/cobranca/contatos', { metodo: 'POST', corpo: { orcamento_ids: ids, canal }, keepalive: true }).then((r) => r.pendencias)

// Em Pessoas e Ocorrências (23/12/2026): o servidor só marca quem está devendo, em todas as cobranças pendentes.
export const registrarContatoPessoa = (pessoaId, canal) =>
  api(`/pessoas/${pessoaId}/contatos`, { metodo: 'POST', corpo: { canal }, keepalive: true }).then((r) => r.contatos)
export const desfazerContatoPessoa = (pessoaId, contatoId) =>
  api(`/pessoas/${pessoaId}/contatos/${contatoId}`, { metodo: 'DELETE' }).then((r) => r.contatos)

// Mensagem de todas as cobranças da pessoa, para o ícone do grupo. Sem valor unitário, como a mensagem do servidor
// (mensagem_grupo em cobranca.py). Montada aqui com o que está na tela, para não cobrar o que acabou de ser pago.
export function urlDoGrupo(itens) {
  const o = itens[0]
  // já existe um Pix único com exatamente estas cobranças: a mensagem do servidor leva o código dele
  const px = o.pix
  if (px?.grupo_id && !px.desatualizado && px.orcamento_ids?.length === itens.length && itens.every((x) => px.orcamento_ids.includes(x.id) && !x.link_ativo)) return o.whatsapp_url
  const nome = o.responsavel_nome || o.pessoa_nome
  const quem = o.responsavel_nome ? (o.pessoa_nome ? ` por ${o.pessoa_nome}` : ' por pessoa sob sua responsabilidade') : ''
  const pago = itens.reduce((t, x) => t + (x.pago || 0), 0)
  const falta = itens.reduce((t, x) => t + x.saldo, 0)
  const eventos = itens.map((x) => `Em ${new Date(x.evento_em || x.fechado_em).toLocaleDateString('pt-BR')} (${x.mercadinho_nome}):\n`
    + x.itens.filter((i) => i.tipo !== 'pago').map((i) => `• ${i.quantidade}x ${i.produto_nome}`).join('\n'))
  const texto = `Olá${nome ? `, ${nome}` : ''}! Nos mercadinhos houve retiradas de produtos${quem} e o pagamento não foi concluído:\n${eventos.join('\n')}\n`
    + (pago > 0 ? `Já recebemos ${real(pago)}; falta ${real(falta)}.` : `Total: ${real(falta)}.`) + ' Para regularizar, responda esta mensagem.'
  return `https://wa.me/${o.pessoa_telefone}?text=${encodeURIComponent(texto)}`
}

// Ícones de WhatsApp e telefone ao lado do nome da pessoa (no grupo, no cabeçalho: valem para todas as cobranças).
// Sem telefone cadastrado ficam cinza e levam ao cadastro da pessoa.
export function IconesContato({ o, url, aoContatar }) {
  const quem = o.responsavel_nome || o.pessoa_nome || 'pessoa não identificada'
  if (!o.pessoa_telefone) {
    return (
      <Link className="icones-contato sem-telefone" to={`/pessoas?id=${o.pessoa_id}`} state={{ daLista: true }}
        aria-label={`Cadastrar telefone de ${quem}`} title="Sem telefone. Toque para cadastrar.">
        <span className="icone-contato"><IconeWhatsApp /></span>
        <span className="icone-contato"><IconeTelefone /></span>
        <span className="cadastrar">Cadastrar telefone</span>
      </Link>
    )
  }
  const fone = mascaraTelefone(o.pessoa_telefone)
  return (
    <span className="icones-contato">
      <a className="icone-contato whatsapp" href={url || o.whatsapp_url} target="_blank" rel="noreferrer" onClick={() => aoContatar('whatsapp')}
        aria-label={`Cobrar ${quem} pelo WhatsApp`} title={`WhatsApp ${fone}`}><IconeWhatsApp /></a>
      <a className="icone-contato telefone" href={`tel:+${o.pessoa_telefone}`} onClick={() => aoContatar('telefone')}
        aria-label={`Ligar para ${quem}`} title={`Ligar para ${fone}`}><IconeTelefone /></a>
    </span>
  )
}

// Marca do último contato, com Desfazer para o toque sem querer. aoDesfazer(id) troca a rota da Cobrança por outra;
// o que ele devolve vai para aoMudar.
export function MarcaContato({ contatos, aoMudar, aoErro, aoDesfazer }) {
  const [desfazendo, setDesfazendo] = useState(false)
  const c = contatos?.[0]
  if (!c) return null
  async function desfazer() {
    setDesfazendo(true)
    try { aoMudar(aoDesfazer ? await aoDesfazer(c.id) : (await api(`/cobranca/contatos/${c.id}`, { metodo: 'DELETE' })).pendencias) } catch (e) { aoErro(e.message) } finally { setDesfazendo(false) }
  }
  return (
    <div className="marca-contato" data-testid="marca-contato">
      <span className="etiqueta verde">✓ Entrado em contato em {dataHora(c.data)} · {meioDoContato(c.canal, c.origem)}</span>
      <span className="sutil">{c.funcionario_nome}{contatos.length > 1 ? ` · ${contatos.length} contatos` : ''}</span>
      <button type="button" className="secundario pequeno" onClick={desfazer} disabled={desfazendo}>Desfazer</button>
    </div>
  )
}
