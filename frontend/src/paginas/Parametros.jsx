import { useEffect, useState } from 'react'
import { api } from '../api'
import Aviso from '../componentes/Aviso'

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
        corpo: { percentual_custo: Number(String(form.percentual_custo).replace(',', '.')), prazo_alerta_validade_dias: Number(form.prazo_alerta_validade_dias), dias_alerta_importacao: Number(form.dias_alerta_importacao), percentual_acrescimo_cobranca: Number(String(form.percentual_acrescimo_cobranca).replace(',', '.')), dias_apagar_midia: Number(form.dias_apagar_midia), endereco_cameras: form.endereco_cameras ?? '', semelhanca_minima: Number(form.semelhanca_minima ?? 75), dias_apagar_nao_identificado: Number(form.dias_apagar_nao_identificado ?? 180) },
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
        <label>Endereço das câmeras pela web (opcional)
          <input type="url" value={form.endereco_cameras ?? ''} placeholder="https://..." onChange={(e) => setForm({ ...form, endereco_cameras: e.target.value })} />
        </label>
        <p className="sutil">Deixe em branco se as câmeras só abrem no SIM Next instalado no computador. Com o endereço, o ícone Câmeras do início abre direto.</p>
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
    </section>
  )
}
