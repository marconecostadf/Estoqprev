import { useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'
import ModeloPrevencao from '../componentes/ModeloPrevencao'

const real = (v) => Number(v).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' })

export default function Parametros() {
  const [form, setForm] = useState(null)
  const [venda, setVenda] = useState('15,99')
  const [exemplo, setExemplo] = useState(null)
  const [erro, setErro] = useState('')
  const [ok, setOk] = useState('')

  useEffect(() => { api('/parametros').then(setForm).catch((e) => setErro(e.message)) }, [])

  async function calcularExemplo(v = venda) {
    const n = Number(String(v).replace(/\./g, '').replace(',', '.'))
    if (!Number.isFinite(n) || n <= 0) { setExemplo(null); return }
    try { setExemplo(await api(`/parametros/custo-exemplo?valor_venda=${n}`)) } catch { setExemplo(null) }
  }
  useEffect(() => { if (form) calcularExemplo() }, [form?.percentual_custo]) // eslint-disable-line

  async function salvar(e) {
    e.preventDefault()
    setErro(''); setOk('')
    try {
      const salvo = await api('/parametros', {
        metodo: 'PUT',
        corpo: { percentual_custo: Number(String(form.percentual_custo).replace(',', '.')), prazo_alerta_validade_dias: Number(form.prazo_alerta_validade_dias), dias_alerta_importacao: Number(form.dias_alerta_importacao), percentual_acrescimo_cobranca: Number(String(form.percentual_acrescimo_cobranca).replace(',', '.')), dias_apagar_midia: Number(form.dias_apagar_midia), semelhanca_minima: Number(form.semelhanca_minima ?? 75), dias_apagar_nao_identificado: Number(form.dias_apagar_nao_identificado ?? 180), usar_vencidos_central: form.usar_vencidos_central ?? true, pix_chave: form.pix_chave ?? '', pix_nome: form.pix_nome ?? '', pix_cidade: form.pix_cidade ?? '' },
      })
      setForm(salvo)
      setOk('Parâmetros salvos.')
    } catch (e) { setErro(e.message) }
  }

  if (!form) return <section><h2>Parâmetros</h2><Aviso erro={erro} /></section>

  return (
    <section>
      <h2>Parâmetros</h2>
      <Aviso erro={erro} ok={ok} />
      <form className="cartao formulario" onSubmit={salvar} aria-label="Parâmetros">
        <label>Percentual do custo de compra sobre o valor de venda (%)
          <input inputMode="decimal" value={form.percentual_custo} onChange={(e) => setForm({ ...form, percentual_custo: e.target.value })} required />
        </label>
        <label>Prazo de alerta de validade
          <select value={form.prazo_alerta_validade_dias} onChange={(e) => setForm({ ...form, prazo_alerta_validade_dias: Number(e.target.value) })}>
            <option value={30}>30 dias</option>
            <option value={40}>40 dias</option>
          </select>
        </label>
        <label className="linha">
          <input type="checkbox" checked={form.usar_vencidos_central ?? true} onChange={(e) => setForm({ ...form, usar_vencidos_central: e.target.checked })} />
          Usar produtos vencidos do estoque central na lista de compra (aparecem como VENCIDO na separação)
        </label>
        <label>Avisar quando um mercadinho ficar sem importar planilha por mais de (dias)
          <input type="number" min={1} max={60} value={form.dias_alerta_importacao ?? 2} onChange={(e) => setForm({ ...form, dias_alerta_importacao: e.target.value })} />
        </label>
        <label>Acréscimo na cobrança de quem levou sem pagar (% sobre o total)
          <input inputMode="decimal" value={form.percentual_acrescimo_cobranca ?? 10} onChange={(e) => setForm({ ...form, percentual_acrescimo_cobranca: e.target.value })} />
        </label>
        <label>Apagar foto e vídeo da pessoa depois do pagamento (dias)
          <input type="number" min={1} max={3650} value={form.dias_apagar_midia ?? 90} onChange={(e) => setForm({ ...form, dias_apagar_midia: e.target.value })} />
        </label>
        <label>Reconhecimento: sugerir a pessoa a partir de (% de semelhança)
          <input type="number" min={50} max={99} value={form.semelhanca_minima ?? 75} onChange={(e) => setForm({ ...form, semelhanca_minima: e.target.value })} />
        </label>
        <label>Apagar fotos e rosto de quem nunca foi identificado depois de (dias sem ocorrência nova)
          <input type="number" min={7} max={3650} value={form.dias_apagar_nao_identificado ?? 180} onChange={(e) => setForm({ ...form, dias_apagar_nao_identificado: e.target.value })} />
        </label>
        <fieldset className="campos-pix">
          <legend>Pix da cobrança (copia e cola, baixa manual)</legend>
          <label>Chave Pix de quem recebe (CPF/CNPJ, e-mail, celular com +55 ou chave aleatória)
            <input value={form.pix_chave ?? ''} maxLength={77} onChange={(e) => setForm({ ...form, pix_chave: e.target.value })} />
          </label>
          <label>Nome de quem recebe (até 25 letras)
            <input value={form.pix_nome ?? ''} maxLength={25} onChange={(e) => setForm({ ...form, pix_nome: e.target.value })} />
          </label>
          <label>Cidade de quem recebe (até 15 letras)
            <input value={form.pix_cidade ?? ''} maxLength={15} onChange={(e) => setForm({ ...form, pix_cidade: e.target.value })} />
          </label>
        </fieldset>
        <p className="sutil">O mercadinho prioritário é marcado no cadastro de cada mercadinho, na tela Mercadinhos.</p>
        <button type="submit">Salvar parâmetros</button>
      </form>
      <div className="cartao formulario">
        <h3>Simular custo</h3>
        <label>Valor de venda (R$)
          <input inputMode="decimal" value={venda} onChange={(e) => { setVenda(e.target.value); calcularExemplo(e.target.value) }} />
        </label>
        {exemplo && <p data-testid="custo-exemplo">Custo estimado ({exemplo.percentual_custo}%): <strong>{real(exemplo.custo)}</strong></p>}
        <p className="sutil">O cálculo usa o percentual salvo.</p>
      </div>
      <ModeloPrevencao />
    </section>
  )
}
