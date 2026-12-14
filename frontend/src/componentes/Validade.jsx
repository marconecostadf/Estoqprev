import { dataBR } from '../formatos'

const VALIDADE = {
  vencido: ['Vencido', 'vermelho'],
  alerta: ['Vence em breve', 'destaque'],
  ok: ['No prazo', 'verde'],
  sem_validade: ['Sem validade', 'cinza'],
}

export default function Validade({ s }) {
  if (!s.situacao_validade) return null
  const [rotulo, classe] = VALIDADE[s.situacao_validade]
  const dias = s.dias_para_vencer
  return (
    <span className={`validade-sep ${s.situacao_validade}`}>
      Validade: <strong>{s.validade ? dataBR(s.validade) : 'sem validade'}</strong>
      {dias != null && dias >= 0 && ` (${dias} dia${dias === 1 ? '' : 's'})`}
      {dias != null && dias < 0 && ` (venceu há ${-dias} dia${dias === -1 ? '' : 's'})`}{' '}
      <span className={`etiqueta ${classe}`}>{rotulo}</span>
    </span>
  )
}

