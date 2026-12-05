/** Campo de busca com o "X" para apagar o que foi digitado (05/12/2026).
 * O X só aparece quando há texto. Recebe os mesmos atributos de um <input>, mais
 * aoLimpar (opcional): o que fazer além de esvaziar o campo. Sem aoLimpar, chama
 * onChange com o valor vazio, como se a pessoa tivesse apagado tudo. */
import { useRef } from 'react'

export default function CampoBusca({ aoLimpar, className = '', classeCaixa = '', style, ...props }) {
  const ref = useRef(null)
  const temTexto = String(props.value ?? '').length > 0
  function limpar() {
    if (aoLimpar) aoLimpar()
    else props.onChange?.({ target: { value: '', name: props.name }, currentTarget: { value: '' } })
    ref.current?.focus()
  }
  return (
    <span className={`campo-busca ${classeCaixa}`.trim()} style={style}>
      <input ref={ref} {...props} className={className || undefined} />
      {temTexto && (
        <button type="button" className="limpar-busca" aria-label="Limpar busca" title="Limpar busca"
          onMouseDown={(e) => e.preventDefault()} onClick={limpar}>×</button>
      )}
    </span>
  )
}
