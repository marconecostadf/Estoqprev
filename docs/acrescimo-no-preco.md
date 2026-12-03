# Acréscimo da cobrança direto no preço do produto (e o produto pago escolhido na lista)

Pedido do Marcone em 03/12/2026: o percentual de acréscimo da cobrança (hoje 10%, nos Parâmetros) deve entrar direto no valor de cada produto, em vez de aparecer numa linha separada no fim.

## Como ficou
- **Orçamento (Pessoas e ocorrência):**
  - na lista de produtos, cada produto já aparece com o preço da cobrança: Coca de R$ 6,00 aparece como **R$ 6,60**;
  - nas caixas e no total, os valores já vêm com o acréscimo;
  - a linha "Acréscimo" saiu, e fica só uma nota pequena: "Preços já com o acréscimo de 10%".
- **Pagou no caixa:** abate pelo **preço normal**, sem acréscimo, porque é o que a pessoa de fato pagou.
  - Exemplo: levou 2 Cocas (2 × 6,60 = 13,20) e pagou 1 Pipoca no caixa (5,00). Total a cobrar: **R$ 8,20**.
- **Ocorrência concluída e Cobrança:**
  - cada item mostra o preço já com o acréscimo;
  - o total não tem mais a linha "+ acréscimo".
- **O percentual fica guardado no orçamento.** Em montagem, ele acompanha os Parâmetros. Ao fechar, ele é fixado: mudar o parâmetro depois não altera as dívidas já fechadas, nem quando o orçamento é alterado.
- **Arredondamento:** o preço com acréscimo é arredondado em centavos por unidade. Por exemplo, 3,99 + 10% = 4,39.

### O que mudou na regra
Antes, o acréscimo era calculado sobre o valor não pago (levou − pagou no caixa). Agora ele está no preço de cada produto levado, e o pago no caixa desconta pelo preço normal. Quando não há item pago no caixa, o total é o mesmo de antes.

## "Pagou no caixa": escolher o produto
Pedido do Marcone em 03/12/2026: na caixa "Pagou no caixa", o produto é **escolhido numa lista** em vez de arrastar e soltar. Ali só entra o produto que foi **pago e não retirado**.
- A caixa verde tem a lista **"Escolha o produto pago…"** (nome e preço normal) e o botão **Lançar pago**.
- Ela **não aceita mais arrastar**. A lista de produtos à esquerda também não tem mais o botão "Pagou": o **+** e o arrastar servem só para "Levou sem pagar".
- Depois de lançado, o item pago continua com −, + e **Excluir**.

## Back-end
- Cada item do orçamento ganha `preco_cobrado`: o preço com acréscimo para o retirado e o preço normal para o pago no caixa.
- A lista de produtos do orçamento traz `preco_cobrado`.
- **Orçamento novo** já nasce com o `percentual_acrescimo` dos Parâmetros.
- **Valores do orçamento:**
  - `total` = soma dos retirados com acréscimo − pagos no caixa;
  - `acrescimo` continua no orçamento, só como informação (quanto do total veio do acréscimo);
  - `subtotal` passa a ser igual ao `total`.
- **Nada para migrar:** orçamentos antigos sem pagamento no caixa ficam com o mesmo total.

## Testes
- **Backend:** 207 passando. Os testes de orçamento e cobrança foram ajustados para o preço com acréscimo (Coca 6,60, Pipoca 5,50) e para o pago no caixa pelo preço normal.
- **Frontend:** 104 passando, com 3 testes ajustados:
  - a lista de produtos mostra R$ 6,60;
  - o produto pago é escolhido na lista com "Lançar pago", e não há atalho "Pagou" na lista de produtos;
  - o resumo dá R$ 13,20 − R$ 5,00 = R$ 8,20.
- Build do frontend sem erros.

## Roteiro de teste manual (PC + celular)
1. **Parâmetros:** confira o acréscimo da cobrança (10%).
2. **Lista de produtos:** abra uma ocorrência (ou Pessoas → orçamento). Na lista, cada produto deve aparecer com o preço +10%, por exemplo Coca 6,00 → R$ 6,60.
3. **Lance os produtos:**
   1. Toque **+** em 2 Cocas: "Levou (2 un) R$ 13,20".
   2. Na caixa verde, escolha a Pipoca (R$ 5,00) em "Escolha o produto pago…" e toque **Lançar pago**. Deve aparecer "Pagou no caixa −R$ 5,00" e "Total a cobrar R$ 8,20".
   3. **No PC:** tente arrastar um produto para a caixa verde. Ele não deve entrar. Arrastado para "Levou sem pagar", ele entra.
   4. Não deve aparecer nenhuma linha "Acréscimo".
4. **Conclua.** Na ocorrência concluída, cada item mostra "(R$ 6,60 cada)", o total é R$ 8,20 e há a nota "Preços já com o acréscimo de 10%".
5. **Cobrança:** a pendência mostra "2x Coca · R$ 13,20" e o total, sem "+ acréscimo".
6. **Parâmetro mudado depois:** mude o acréscimo para 20% nos Parâmetros e altere o orçamento já fechado (ex.: 3 Cocas). A Coca continua a R$ 6,60, com o percentual de quando foi fechado. Volte o parâmetro para 10%.
7. **Celular:** repita os passos 2 e 3.

## Prompt para o Emergent

---

Atualize o EstoqPrev com a branch `main` do repositório `marconecostadf/estoqprev`. Não reescreva o código: ele já está pronto e testado. Esta mudança coloca o acréscimo da cobrança (percentual dos Parâmetros, hoje 10%) **direto no preço de cada produto** do orçamento, em vez de numa linha separada no fim. Isso vale para Pessoas, Ocorrências e Cobrança. O produto "pagou no caixa" abate pelo preço normal e passa a ser **escolhido numa lista** dentro da caixa "Pagou no caixa" (sem arrastar e soltar).

1. **Backend:** nada novo para instalar, nenhuma variável nova e nenhuma migração. Reinicie o backend.
2. **Frontend:** rode `npm ci` e `npm run build` e publique `frontend/dist`.
3. **Testes:** `cd backend && python -m pytest` (207 testes) e `cd frontend && npm test` (104 testes). Todos devem passar.
4. **Perfis de acesso e planos:** não há rotina nova. A mudança está nas funções `pessoas` ("Pessoas e orçamento"), `ocorrencias` ("Ocorrências e reconhecimento de reincidentes") e `cobranca` ("Cobrança e pagamentos pendentes"). Confira que essas funções estão nos perfis de acesso e nos planos. O Administrador já recebe todas.
5. **Ao terminar os testes, apague todos os dados criados para teste:** troque `MODO_TESTE` para `false`, reinicie o backend e rode, na pasta `backend`:

```bash
python -m scripts.apagar_dados_teste --sim
```

A saída deve terminar com "Dados de teste restantes: 0. Dados reais intactos: sim."
