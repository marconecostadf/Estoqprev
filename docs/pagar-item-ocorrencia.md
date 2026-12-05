# Pagar produto da ocorrência pela lista (05/12/2026)

Pedido do Marcone: na tela da ocorrência concluída, cada produto da lista do orçamento vira link. Ao tocar, abre uma
janela sobreposta (logo abaixo do nome) para marcar como pago e abater do total do orçamento.

## Como funciona
- Só para orçamento com saldo a pagar. Produto já todo pago não é mais link e mostra a etiqueta **pago**; pago em parte mostra **"2 de 3 pago"**.
- Janela: nome do produto, quantidade, preço de cada (já com o acréscimo), quanto já foi pago e quanto falta.
- **Quantidade paga:** se falta 1 unidade, já vem 1; se falta mais de uma, vem 0 para preencher (com − e +).
- **Valor a abater** = quantidade × preço cobrado (nunca passa do saldo em aberto).
- **Forma:** Dinheiro (padrão), Pix, Cartão ou Outro.
- Botões: **Pago total (n)** marca todas as unidades que faltam; **Pago parcial** marca só a quantidade digitada (precisa ser menor que o que falta).
- O pagamento entra como pagamento registrado à mão: aparece na Cobrança (histórico, com "2x Produto" na observação), nos indicadores de recuperado e na Auditoria (`pagamento_item`).
- **Base de perdas:** regra mantida. Os produtos só saem da base quando a dívida inteira é quitada. Pagamento de produto em parte não tira nada.
- Alterar o orçamento mantém as unidades já pagas (limitadas à quantidade nova).
- Permissão: quem tem **Ocorrências** ou **Cobrança** (sem função nova).

Rota: `POST /api/cobranca/orcamentos/{id}/itens/pagamento` com `{produto_codigo, quantidade, forma}`.
Campo novo no item do orçamento: `quantidade_paga`.

## Roteiro manual
1. Conclua uma ocorrência com 1 Coca e 3 Pipocas.
2. Na ocorrência concluída, toque em "Coca": a quantidade vem 1. Toque em Cancelar.
3. Toque em "Pipoca": vem 0 e "Pago parcial" desligado. Toque + duas vezes, escolha Pix e "Pago parcial". A linha mostra "2 de 3 pago" e "Já pago / Falta pagar" mudam.
4. Abra Base de perdas: a ocorrência continua "Na base".
5. Toque em "Pipoca" e "Pago total (1)", depois "Coca" e "Pago total (1)". A dívida fica Paga e sai da Base de perdas.
6. Na Cobrança (antes de quitar) o card mostra "(2 pago)" ao lado do produto e o pagamento no histórico.
