# Base de perdas e produtos da ocorrência pelo Estoque central (05/12/2026)

## Produtos da ocorrência (e do orçamento da tela Pessoas)
- A lista "Produtos do Estoque central" traz os produtos ativos do Estoque central, com o nome de lá, mais os que têm preço no planograma do mercadinho.
- Preço: o da coluna Preço do planograma do mercadinho; se ele não tiver, o preço do Estoque central.
- Produto sem preço nenhum aparece com "sem preço" e o botão + desligado.
- Busca pelo nome ou por parte do código. Mostra 100 por vez; a busca acha o resto.

## Base de perdas (tela nova, grupo Prevenção de perdas, função `base_perdas`)
Regras do Marcone:
- ao concluir a ocorrência, os produtos levados sem pagar entram na base;
- só saem quando a dívida da ocorrência é quitada inteira (pagamento parcial não tira nada);
- orçamento cancelado: os produtos ficam como **perda definitiva**.

Abas: **Na base**, **Perda definitiva**, **Saíram (pagos)**, cada uma com unidades e valor. Filtros: mercadinho, período (data da ocorrência), produto. "Ver": por ocorrência ou somado por produto. Valor pelo preço de venda, sem o acréscimo.

A base é lida dos orçamentos das ocorrências concluídas (pendente = na base, pago = saiu, cancelado = definitiva), então alterações, pagamentos e estornos aparecem na hora. Sem coleção nova. Rota: `GET /api/perdas`.

## Roteiro manual
1. Ocorrências: no passo 3, busque um produto do Estoque central que não tenha preço no planograma do mercadinho: ele aparece com o preço do central.
2. Conclua a ocorrência. Abra Base de perdas: os produtos estão em "Na base".
3. Na Cobrança, registre um pagamento parcial: continuam na base. Pague o resto: vão para "Saíram (pagos)".
4. Conclua outra ocorrência e cancele o orçamento na tela Pessoas: os produtos vão para "Perda definitiva".
