# Tela de ocorrência sem "Acréscimo (10%)"

Pedido do Marcone em 03/12/2026, à noite: na ocorrência, o produto retirado e não pago já deve aparecer com o valor aumentado pelo percentual dos Parâmetros, e a tela não deve mostrar o "Acréscimo (10%)".

## Situação
- **O preço com o percentual já estava na main desde o PR #23.** Exemplo: Coca de R$ 6,00 aparece como R$ 6,60.
- **Se a tela publicada ainda mostra a linha "Acréscimo (10%)",** o Emergent ainda não aplicou o PR #23. O prompt abaixo atualiza tudo de uma vez.
- **Nesta mudança**, saíram também as notinhas "Preços já com o acréscimo de X%":
  - do orçamento da ocorrência (montagem e alteração);
  - da ocorrência concluída;
  - da Cobrança.
- **Agora a palavra "acréscimo" não aparece em nenhuma dessas telas.** O percentual continua só nos **Parâmetros**.

## Testes
- **Frontend:** 104 passando. Os testes conferem que o orçamento, a ocorrência concluída e a pendência da Cobrança não mostram "acréscimo", e que os valores já vêm com os 10%: Coca a R$ 6,60.
- **Backend:** sem mudança, 207 testes passando.
- Build sem erros.

## Roteiro de teste manual
1. **Ocorrência nova:** abra uma ocorrência nova e vá até o Orçamento.
   1. Na lista, a Coca de R$ 6,00 deve aparecer como **R$ 6,60**.
   2. Toque **+** em 2 Cocas: "Levou (2 un) R$ 13,20" e "Total a cobrar R$ 13,20".
   3. Não deve aparecer "Acréscimo" em lugar nenhum.
2. **Ocorrência concluída:** conclua a ocorrência. Os itens mostram "(R$ 6,60 cada)" e o total, sem a linha "Acréscimo (10%)".
3. **Cobrança:** a pendência mostra os itens com o valor já aumentado e o total, sem "acréscimo".
4. **Celular:** repita o passo 1.

## Prompt para o Emergent

---

Atualize o EstoqPrev com a branch `main` do repositório `marconecostadf/estoqprev`. Não reescreva o código: ele já está pronto e testado.

Esta atualização inclui:
- o orçamento da ocorrência editável, com "Pagou no caixa" e o responsável pela dívida;
- o acréscimo da cobrança **direto no preço de cada produto**: o produto retirado e não pago já aparece com o percentual dos Parâmetros, por exemplo Coca R$ 6,00 → R$ 6,60;
- a retirada da linha **"Acréscimo (10%)"** e de qualquer menção a acréscimo nas telas de ocorrência, orçamento e Cobrança.

Se a tela publicada ainda mostra "Acréscimo (10%)", é porque essas mudanças ainda não foram aplicadas.

1. **Backend:** nada novo para instalar, nenhuma variável nova e nenhuma migração. Reinicie o backend.
2. **Frontend:** rode `npm ci` e `npm run build` e publique `frontend/dist`. Limpe o cache do PWA, se preciso, para a tela nova aparecer.
3. **Testes:** `cd backend && python -m pytest` (207 testes) e `cd frontend && npm test` (104 testes). Todos devem passar.
4. **Perfis de acesso e planos:** não há rotina nova. As mudanças estão nas funções `ocorrencias`, `pessoas` e `cobranca`. Confira que essas funções estão nos perfis de acesso e nos planos. O Administrador já recebe todas.
5. **Ao terminar os testes, apague todos os dados criados para teste:** troque `MODO_TESTE` para `false`, reinicie o backend e rode, na pasta `backend`:

```bash
python -m scripts.apagar_dados_teste --sim
```

A saída deve terminar com "Dados de teste restantes: 0. Dados reais intactos: sim."
