# Orçamento da ocorrência: alterar, excluir, "pagou no caixa" e responsável

> **Atualização (03/12/2026):** o acréscimo agora entra direto no preço de cada produto, e o pago no caixa abate pelo preço normal. Veja `docs/acrescimo-no-preco.md`.

Pedidos do Marcone em 03/12/2026:
- manter (alterar e excluir) os itens retirados da ocorrência;
- incluir um item que não foi retirado mas foi pago, abatendo o valor do que não foi pago, tudo registrado como um orçamento;
- deixar a rotina mais intuitiva;
- cadastrar o nome e o telefone de quem responde pela dívida quando não é a pessoa da foto (ex.: menor de idade na foto e um maior como contato), com observação.

## Regras combinadas
- **Até quando pode alterar:** enquanto houver saldo a pagar. Vale mesmo depois da cobrança enviada ou de um pagamento parcial (resposta do Marcone no cartão, 03/12).
- **O total nunca fica abaixo do que já foi pago.** Se ficar exatamente igual, o orçamento é quitado (vira recuperado).
- **Depois de pago por inteiro, os itens ficam travados.**

## O que foi feito

### Orçamento com duas caixas (passo 3, que agora se chama "Orçamento")
- **Levou sem pagar:** o que a pessoa levou. É cobrado.
- **Pagou no caixa (desconta):** o que a pessoa passou e pagou no caixa. O valor é descontado.
- **Como lançar:**
  - **+** lança em "Levou sem pagar";
  - **Pagou** lança em "Pagou no caixa";
  - **No PC**, também dá para arrastar o produto para qualquer uma das caixas.
- Em cada item há −, + e **Excluir**.
- **Resumo:** "Levou (N un)", "Pagou no caixa" e **"Não pago"**.
- **Acréscimo:** os 10% dos Parâmetros entram **só sobre o valor não pago**.
- **Não conclui** sem nenhum produto retirado, nem quando o que foi pago no caixa cobre tudo.

### Alterar depois de concluída
- A ocorrência concluída mostra o **orçamento como documento**:
  - os itens, com os pagos no caixa em verde e com sinal de menos;
  - o não pago, o acréscimo e o total;
  - o que já foi pago e quanto **falta pagar**;
  - a situação: "Falta pagar", "Pago" ou "Cancelado".
- **Alterar orçamento** abre as duas caixas com os itens atuais.
  - As mudanças **só valem ao tocar "Salvar alterações"**. O motivo é opcional, e "Cancelar" desfaz tudo.
  - O resumo já mostra o total a cobrar e quanto vai faltar.
- **O que se mantém:**
  - o acréscimo continua o mesmo de quando o orçamento foi fechado;
  - o item que já estava no orçamento continua com o preço de quando foi lançado. Produto novo entra pelo preço atual.
- **Histórico:** "Orçamento alterado N vezes" mostra, em cada alteração, quem fez, quando, o total de antes e o de depois e o motivo. Também fica na Auditoria (`orcamento_alterado`).
- **Na Cobrança:**
  - a pendência e a mensagem do WhatsApp se atualizam sozinhas;
  - a mensagem lista só os produtos levados e diz "Já descontamos R$ X do que foi pago no caixa";
  - se o **link da Asaas** ativo tiver valor maior que o saldo novo, ele é desativado, e você gera outro.

### Responsável pela dívida e observação
- **Onde fica:** no passo 3 e na ocorrência concluída, em **Editar dados da pessoa**:
  - nome, telefone, apartamento e observação;
  - a caixa **"Quem responde pela dívida é outra pessoa (ex.: quem levou é menor de idade)"**, que abre nome, telefone e parentesco do responsável.
- **A pessoa da foto continua com o próprio rótulo** (ex.: Pessoa #13). O nome do responsável não vai para ela, para não confundir o reconhecimento.
- **A cobrança vai para o responsável:**
  - o WhatsApp abre no telefone dele;
  - a mensagem diz "Olá, Maria! ... houve retirada de produtos por pessoa sob sua responsabilidade...".
- **Também na tela Pessoas**, em "Dados da pessoa".
- **Na tela Cobrança**, a pendência mostra "Responsável: Maria (mãe)".
- **Permissão:** quem tem **Ocorrências** pode editar esses dados pela ocorrência, sem precisar da permissão Pessoas.

### Lista de ocorrências mais clara
- **Filtros:** Todas, Em andamento e Concluídas.
- **Situação do pagamento:** cada linha mostra **"Falta R$ X"** (vermelho) ou **"Pago"** (verde).

## Back-end
- **`PUT /api/orcamentos/{id}/itens`:**
  - cada item aceita `tipo` (`retirado` ou `pago`), e o corpo aceita `motivo`;
  - também funciona com o orçamento **pendente**, gravando em `alteracoes`.
- **Campos novos no orçamento:** `valor_retirado` e `valor_abatido`.
  - O `subtotal` passa a ser o **não pago**, e o acréscimo é calculado sobre ele.
- **`PUT /api/ocorrencias/{id}/pessoa-dados`:** recebe nome, telefone, apartamento, observação, `responsavel_nome`, `responsavel_telefone` e `responsavel_parentesco`.
- **A lista de ocorrências** traz `saldo` e `orcamento_situacao`.
- **Nenhuma permissão nova e nenhuma variável nova:** usa as funções `ocorrencias`, `pessoas` e `cobranca`.
- **Orçamentos antigos** não precisam de migração: item sem `tipo` conta como retirado.

## Testes
- **Backend:**
  - 207 passando, com 7 novos em `tests/test_orcamento_ocorrencia.py`:
    - o pago no caixa abate, e o acréscimo entra só sobre o não pago;
    - não conclui sem retirado nem quando o pago cobre tudo;
    - alterar e excluir depois de concluída, com histórico, motivo e auditoria;
    - bloqueio abaixo do já pago, "nada mudou" e "só pago";
    - o link da Asaas é desativado;
    - o preço antigo é mantido;
    - fica travado depois de pago;
    - a alteração que iguala o pago quita;
    - responsável e observação, com a cobrança indo para o responsável;
    - a lista mostra quanto falta;
    - permissão só com Ocorrências.
- **Frontend:**
  - 104 passando, com 4 novos em `ocorrencias.test.jsx`:
    - "Pagou" desconta;
    - alterar a concluída com motivo e histórico;
    - responsável;
    - filtros e "Falta R$".
  - 1 teste ajustado em `cobranca.test.jsx`: o corpo agora leva o `tipo`.
- Build do frontend sem erros.

## Roteiro de teste manual (PC + celular)
1. **PC, Ocorrências → Nova ocorrência:** cadastre com uma foto e escolha a pessoa (ou "pessoa nova"). O passo 3 agora se chama **Orçamento**.
2. **Lance os produtos:**
   1. Toque **+** em 2 Cocas.
   2. Toque **Pagou** em 1 Pipoca.
   3. O resumo deve mostrar "Levou (2 un)", "Pagou no caixa −R$ 5,00" e "Não pago" com a diferença.
   4. Arraste um produto para a caixa verde: ele entra como pago.
3. Toque **Excluir** num item e confira o resumo.
4. **Teste o bloqueio:** deixe só itens pagos e tente concluir. Deve aparecer "Adicione pelo menos um produto retirado".
5. **Conclua:** volte 2 Cocas em "Levou sem pagar" e 1 Pipoca paga, e conclua. O total deve ser (Cocas − Pipoca) + 10%.
6. **Na ocorrência concluída:**
   1. Confira o documento do orçamento.
   2. Toque **Alterar orçamento**, exclua a Pipoca paga e mude a Coca para 3.
   3. Escreva um motivo e toque **Salvar alterações**.
   4. Deve aparecer "Orçamento alterado. A Cobrança já está com o valor novo." e "Orçamento alterado 1 vez", com o motivo.
7. **Cobrança:**
   1. A pendência deve estar com o valor novo.
   2. Registre um pagamento parcial à mão.
   3. Volte à ocorrência e tente baixar o orçamento para menos do que já foi pago. Deve aparecer "menor do que já foi pago".
8. **Link da Asaas:** gere um link e depois diminua o orçamento. O link antigo deve aparecer como cancelado na Cobrança, e você gera outro.
9. **Editar dados da pessoa:**
   1. Marque "Quem responde pela dívida é outra pessoa".
   2. Preencha Maria, o telefone, "mãe" e a observação "menor de idade", e salve.
   3. Na Cobrança, **Enviar no WhatsApp** deve abrir no telefone da Maria, com "Olá, Maria!".
10. **Ocorrências (lista):** use os filtros Em andamento e Concluídas, e confira "Falta R$ X" e "Pago".
11. **Celular:** repita os passos 2 e 6 tocando nos botões **+** e **Pagou**. As duas caixas ficam uma embaixo da outra, sem rolagem lateral.
12. **Auditoria:** filtre por `orcamento_alterado` e `pessoa_alterada`.

## Prompt para o Emergent

---

Atualize o EstoqPrev com a branch `main` do repositório `marconecostadf/estoqprev`. Não reescreva o código: ele já está pronto e testado. Esta mudança deixa a rotina de ocorrências mais intuitiva e:
1. transforma o passo 3 num **Orçamento** com duas caixas: "Levou sem pagar" e "Pagou no caixa", que desconta do valor não pago. O acréscimo entra só sobre o não pago;
2. permite **alterar e excluir itens** do orçamento da ocorrência já concluída, enquanto houver saldo a pagar e nunca abaixo do já pago, com motivo e histórico;
3. cadastra o **responsável pela dívida** (nome, telefone e parentesco), para quando a pessoa da foto é menor de idade. A cobrança pelo WhatsApp vai para o responsável;
4. coloca filtros e "Falta R$ X" na lista de ocorrências.

1. **Backend:** nada novo para instalar e nenhuma variável nova. Não precisa de migração: itens antigos contam como "retirado". Reinicie o backend.
2. **Frontend:** rode `npm ci` e `npm run build` e publique `frontend/dist`.
3. **Testes:** `cd backend && python -m pytest` (207 testes) e `cd frontend && npm test` (104 testes). Todos devem passar.
4. **Perfis de acesso e planos:** as rotinas novas fazem parte de funções que já existem. Confira que essas funções estão nos perfis de acesso e nos planos:
   - "Alterar orçamento da ocorrência", "Pagou no caixa" e "Dados da pessoa / responsável" ficam na função `ocorrencias` ("Ocorrências e reconhecimento de reincidentes");
   - o responsável na tela Pessoas fica na função `pessoas`;
   - a mensagem para o responsável fica na função `cobranca`.

   O Administrador já recebe todas.
5. **Ao terminar os testes, apague todos os dados criados para teste:** troque `MODO_TESTE` para `false`, reinicie o backend e rode, na pasta `backend`:

```bash
python -m scripts.apagar_dados_teste --sim
```

A saída deve terminar com "Dados de teste restantes: 0. Dados reais intactos: sim."
