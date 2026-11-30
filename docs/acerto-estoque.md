# Acerto de estoque (estoque central, em lista)

Regras combinadas com o Marcone em 30/11/2026.

## O que foi feito

Tela nova **Acerto de estoque** no menu, com a permissão nova "Acerto de estoque (estoque central)".

- **Só o estoque central.** É separada da Conferência física: não é contagem cega e não pede motivo.
- **Novo acerto:** abre a lista com os produtos do central, que são os do cadastro do central (planograma) e os que têm saldo. Todos começam na aba **A conferir**.
  - Só pode haver **um acerto aberto por vez**. Quem entrar depois toca **Continuar**.
  - O campo **Procurar na lista** filtra por nome, código ou código de barras.
  - **Buscar no cadastro** acha um produto do cadastro geral que não está na lista, para incluir no acerto.
- **Cada produto** mostra o saldo atual, os botões **−** e **+** e o campo da quantidade, que também pode ser digitado. O campo começa no saldo. Quando a quantidade muda, aparece a diferença (por exemplo −2 ou +3).
- **Salvar:** o produto sai de **A conferir** e vai para **Conferido**, com quem salvou. O saldo **ainda não muda**.
  - Na aba Conferido dá para **corrigir** a quantidade ou tocar **Voltar para A conferir**.
- **Fechar acerto:** pede confirmação e só então ajusta o saldo do central nos produtos conferidos. O que ficou em A conferir não é mexido.
  - No **Histórico** do estoque central aparece "Acerto: para mais" ou "Acerto: para menos", com o motivo "Acerto de estoque nº N".
  - O acerto não entra na Crítica de perdas.
- **Cancelar acerto:** descarta o que foi salvo, sem mexer no saldo.
- Abrir, fechar e cancelar ficam na **Auditoria**.

### O que eu assumi (confirme ou corrija)
1. **A diferença conta a partir do saldo de quando o produto foi salvo.** Exemplo: a Coca tinha 20 e você salvou 15 (−5). Antes de fechar saiu um envio de 10, e o saldo ficou 10. Ao fechar, o app baixa 5 e o saldo fica 5. Assim o envio não é apagado pelo acerto.
2. A baixa nunca deixa o saldo negativo.
3. Produto que entra pelo acerto sem ter lote usa o custo do cadastro (ou o percentual sobre a venda) e fica sem validade. Se já tem lote, mantém a validade e o custo do lote.

## Testes
- **Backend:** 3 testes novos (abas, corrigir, voltar, saldo só ao fechar, histórico, diferença pelo saldo ao salvar, um aberto por vez, buscar no cadastro, cancelar, permissão). **Regressão completa: 171 passaram, 0 falharam.**
- **Frontend:** 3 testes novos (− e +, salvar indo para Conferido, fechar com confirmação, voltar para A conferir, acesso negado). **83 passaram, 0 falharam.** O build está ok.
- **No navegador (iPhone simulado):** Coca 24 → 22 com o −, Chocolate 0 → 2 com o +. Depois de fechar, o saldo ficou Coca 22 e Chocolate 2, e os outros não mudaram.

## Roteiro de teste manual (PC + celular)
1. Em **Perfis**, libere "Acerto de estoque (estoque central)" para quem vai usar. O Administrador já tem.
2. **No celular**, abra **Acerto de estoque** e toque **Novo acerto**.
3. Num produto, toque **−** duas vezes e confira a diferença em vermelho. Toque **Salvar**: ele some de A conferir e aparece em **Conferido**.
4. Em outro produto, digite uma quantidade maior que o saldo e salve.
5. Em **Estoque central → Saldo** (no PC), confira que o saldo **ainda não mudou**.
6. Na aba **Conferido**, corrija um produto e toque **Voltar para A conferir** em outro.
7. Procure um produto que não está na lista e toque **Buscar no cadastro**. Salve uma quantidade para ele.
8. Toque **Fechar acerto** e confirme. Em **Estoque central**, confira o saldo novo e, no **Histórico**, "Acerto: para mais" e "Acerto: para menos".
9. Abra um novo acerto, salve um produto e toque **Cancelar acerto**. O saldo não deve mudar.

## Prompt para o Emergent

> Copie o texto abaixo para o agente do Emergent depois que a publicação base (`docs/prompt-emergent.md`) e o planograma já estiverem aplicados.

---

Atualize o app EstoqPrev com a nova rotina **Acerto de estoque** do repositório `marconecostadf/Estoqprev` (branch indicada pelo Marcone). Não reescreva o código: ele já está pronto e testado.

1. Atualize o código do backend e do frontend pela branch. Arquivos novos: `backend/app/routers/acertos.py` e `frontend/src/paginas/AcertoEstoque.jsx`.
2. Reinicie o backend. Ele cria sozinho os índices das coleções novas `acertos` e `acerto_itens`.
3. Rode `npm ci` e `npm run build` no frontend e publique `frontend/dist`.
4. Rode `cd backend && python -m pytest` e `cd frontend && npm test`. Todos devem passar.
5. **Perfis de acesso e planos:** adicione a função nova `acerto_estoque` ("Acerto de estoque (estoque central)") aos perfis de acesso e aos planos. O Administrador já recebe todas.
6. Teste a tela **Acerto de estoque** com `MODO_TESTE=true`, seguindo o roteiro em `docs/acerto-estoque.md`.
7. **Ao terminar os testes, apague todos os dados criados para teste.** Troque `MODO_TESTE` para `false`, reinicie o backend e rode, na pasta `backend`:

```bash
python -m scripts.apagar_dados_teste --sim
```

A saída deve terminar com "Dados de teste restantes: 0. Dados reais intactos: sim."
