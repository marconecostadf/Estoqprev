// Verificado (07/12/2026): o produto da ocorrência (câmeras) foi confirmado pela contagem do Levantamento de quebras
// do mesmo mercadinho. É automático. Com quantidade, mostra "Verificado 1 de 2" no parcial.
export default function Verificacao({ situacao, verificado, quantidade }) {
  if (!situacao) return null
  if (situacao === 'verificado') return <span className="etiqueta verde" title="Confirmado pela contagem do levantamento de quebras">Verificado</span>
  if (situacao === 'parcial') {
    return <span className="etiqueta amarelo" title="A contagem confirmou só parte">{quantidade ? `Verificado ${verificado} de ${quantidade}` : 'Verificado em parte'}</span>
  }
  return <span className="etiqueta cinza" title="Ainda não confirmado por um levantamento de quebras concluído">A verificar</span>
}
