import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { dataHora, mascaraTelefone, real } from '../formatos'

export const CANAL_CONTATO = { whatsapp: 'WhatsApp', telefone: 'telefone' }

// Grava o contato na hora do toque. keepalive: no celular o app sai da tela (abre o WhatsApp ou a ligação).
export const registrarContato = (ids, canal) =>
  api('/cobranca/contatos', { metodo: 'POST', corpo: { orcamento_ids: ids, canal }, keepalive: true }).then((r) => r.pendencias)

const IconeWhatsApp = () => (
  <svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413Z" /></svg>
)
const IconeTelefone = () => (
  <svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor" aria-hidden="true"><path d="M6.62 10.79a15.05 15.05 0 0 0 6.59 6.59l2.2-2.2a1 1 0 0 1 1.02-.24c1.12.37 2.33.57 3.57.57a1 1 0 0 1 1 1V20a1 1 0 0 1-1 1C10.61 21 3 13.39 3 4a1 1 0 0 1 1-1h3.5a1 1 0 0 1 1 1c0 1.25.2 2.45.57 3.57a1 1 0 0 1-.25 1.02l-2.2 2.2z" /></svg>
)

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

// Marca do último contato, com Desfazer para o toque sem querer.
export function MarcaContato({ contatos, aoMudar, aoErro }) {
  const [desfazendo, setDesfazendo] = useState(false)
  const c = contatos?.[0]
  if (!c) return null
  async function desfazer() {
    setDesfazendo(true)
    try { aoMudar((await api(`/cobranca/contatos/${c.id}`, { metodo: 'DELETE' })).pendencias) } catch (e) { aoErro(e.message) } finally { setDesfazendo(false) }
  }
  return (
    <div className="marca-contato" data-testid="marca-contato">
      <span className="etiqueta verde">✓ Entrado em contato em {dataHora(c.data)} · {CANAL_CONTATO[c.canal]}</span>
      <span className="sutil">{c.funcionario_nome}{contatos.length > 1 ? ` · ${contatos.length} contatos` : ''}</span>
      <button type="button" className="secundario pequeno" onClick={desfazer} disabled={desfazendo}>Desfazer</button>
    </div>
  )
}
