# Comprar no mercado — melhorias de 03/12/2026

Pedido do Marcone: na tela **Comprar no mercado**, botão **Comprado** (hoje **Peguei**) ao lado de **Vou buscar** (pula a fase "Indo buscar"), botão **Não encontrado**, itens não encontrados com as mesmas ações da aba Todos (o operador vai a outro mercado e continua a compra) e montar a compra do estoque central pesquisando o produto pelo nome e informando a quantidade.

## O que mudou

| Situação do item | Botões |
|---|---|
| A comprar | **Vou buscar** · **Comprado** · **Não encontrado** · Ajustar quantidade |
| Indo buscar | **Comprado** · **Não encontrado** · Voltar · Ajustar quantidade |
| Não encontrado | **Vou buscar** · **Comprado** · Voltar (para A comprar) · Ajustar quantidade |
| Comprado | Voltar |

- **Comprado direto:** de "A comprar" ou "Não encontrado" o item vai direto para "Comprado", sem passar por "Indo buscar". O formulário é o mesmo (quantidade, valor pago, validade do excedente).
- **Voltar de um Comprado** desfaz a compra e devolve o item para onde ele estava antes (quem pulou o "Indo buscar" volta para "A comprar" ou "Não encontrado").
- **Não encontrado:** o item ganha borda vermelha, mostra quem não achou e quando, e vai para a aba nova **Não encontrados**. Lá ele tem as mesmas ações (Vou buscar, Comprado), para continuar a compra em outro mercado. Fica registrado na auditoria ("compra_nao_encontrada").
- **Gerar a lista de novo:** itens "Não encontrado" são recalculados junto com os "A comprar" (a necessidade continua valendo e volta como "A comprar" na lista nova).
- **Comprar para o estoque central:** em vez de digitar o código, pesquise pelo nome (ou código/código de barras), toque **Escolher**, informe a quantidade e **Incluir na lista**. Dá para incluir vários seguidos; a tela mostra os incluídos agora.
- Tudo continua ao vivo: quem estiver com a lista aberta vê na hora o que os outros marcaram.

## Regras confirmadas pelo Marcone (03/12/2026)

1. "O botão comprado com ele pula uma fase" foi lido como: o **Comprado** fica ao lado do **Vou buscar** para pular o "Indo buscar".
2. Não encontrado registra só quem e quando (não pergunta em qual mercado).
3. Item comprado não pode ser marcado "Não encontrado" (precisa Voltar antes).

## Roteiro manual (celular)

Antes: com `MODO_TESTE=true`, gere uma lista em **Lista de compra** com pelo menos 3 produtos.

1. Abra **Comprar no mercado**. Em cada item "A comprar" devem aparecer **Vou buscar**, **Comprado** e **Não encontrado**.
2. Num item, toque **Comprado**, confirme. Ele vai direto para "Comprado" (sem passar por "Indo buscar"). Toque **Voltar**: ele volta para "A comprar".
3. Em outro item, toque **Vou buscar** e depois **Não encontrado**. Ele fica com borda vermelha e "Não encontrado por (seu nome)".
4. Abra a aba **Não encontrados (1)**. Toque **Vou buscar** (como se estivesse em outro mercado) e depois **Comprado** e confirme.
5. Marque outro item como **Não encontrado** e, na aba Não encontrados, toque **Comprado** direto.
6. Num segundo celular, com a lista aberta, confira que as mudanças aparecem na hora.
7. Em **Comprar para o estoque central**, digite parte do nome de um produto, toque **Pesquisar**, **Escolher**, informe 5 e **Incluir na lista**. O item aparece na lista com "Direto para o estoque central". Repita com outro produto.
8. Em **Lista de compra**, gere a lista de novo: o item que ficou "Não encontrado" volta como "A comprar".

## Prompt para o Emergent

> Copie o texto abaixo para o agente do Emergent depois que as atualizações anteriores já estiverem aplicadas.

---

Atualize o app EstoqPrev com as melhorias da tela **Comprar no mercado** do repositório `marconecostadf/Estoqprev` (branch indicada pelo Marcone). Não reescreva o código: ele já está pronto e testado.

1. Atualize o código do backend e do frontend pela branch. Arquivos alterados: `backend/app/routers/compras.py`, `backend/app/routers/lista_compra.py`, `frontend/src/paginas/Compras.jsx`, `frontend/src/estilos.css`. Rotas novas: `POST /api/compras/itens/{id}/comprado`, `POST /api/compras/itens/{id}/nao-encontrado` e `GET /api/compras/produtos`.
2. Reinicie o backend. Não há coleção nova (o item da lista ganha a situação `nao_encontrado`).
3. Rode `npm ci` e `npm run build` no frontend e publique `frontend/dist`.
4. Rode `cd backend && python -m pytest` e `cd frontend && npm test`. Todos devem passar.
5. **Perfis de acesso e planos:** as funções novas (Comprado direto, Não encontrado e pesquisa de produto para o estoque central) fazem parte da função `compras` ("Comprar no mercado"). Confirme que `compras` está nos perfis de acesso e nos planos que usam a lista de compras. O Administrador já recebe todas.
6. Teste a tela **Comprar no mercado** com `MODO_TESTE=true`, seguindo o roteiro em `docs/comprar-no-mercado.md`.
7. **Ao terminar os testes, apague todos os dados criados para teste.** Troque `MODO_TESTE` para `false`, reinicie o backend e rode, na pasta `backend`:

```bash
python -m scripts.apagar_dados_teste --sim
```

A saída deve terminar com "Dados de teste restantes: 0. Dados reais intactos: sim."

## Filtro por mercadinho (04/12/2026)

Campo **Mercadinho** acima das abas: "Todos os mercadinhos", cada mercadinho que aparece na lista e "Estoque central". Escolhido um mercadinho, a lista e os números das abas mostram só os itens que vão para ele, e a quantidade dele fica destacada no item.

## Transferir os não encontrados para "A comprar" (07/12/2026)

Na aba **Não encontrados** aparecem os produtos e o botão **Transferir todos os itens para "A comprar"**.
O botão vale para a lista inteira (todos os mercadinhos e categorias, sem os filtros) e pede confirmação.

- Só funciona com a aba **A comprar** vazia. Se ainda houver item em "A comprar", aparece a mensagem de erro
  com o número de itens e como resolver: abrir a aba "A comprar" (com Todos os mercadinhos e Todas as categorias)
  e, em cada item, tocar em Peguei, Vou buscar, Não encontrado ou Não comprar. O botão **Ir para "A comprar"**
  limpa os filtros e abre a aba.
- Transferidos, os itens perdem o "não encontrado por" e voltam a "A comprar" para todos (ao vivo). Fica na auditoria
  (`compra_nao_encontrados_transferidos`).
- API: `POST /api/compras/nao-encontrados/transferir` (permissão `compras`).

Roteiro manual (PC e celular):
1. Gere uma lista com pelo menos 2 produtos. Marque um como **Não encontrado** e deixe o outro em "A comprar".
2. Abra **Não encontrados**, toque **Transferir todos...** e **Sim, transferir**: aparece a mensagem de erro com "Como resolver".
3. Toque **Ir para "A comprar"**, marque o item como **Peguei** (ou Não comprar).
4. Volte a **Não encontrados**, transfira de novo: "1 item transferido para "A comprar"." e o item aparece em "A comprar".

## Acertar preço calcula a venda (08/12/2026)

Na aba **Acertar preço**, cada produto mostra o **Preço de compra** (vem do valor pago e pode ser editado) e o
**Preço de venda** já calculado: venda = compra ÷ percentual de custo dos Parâmetros (60%), arredondada ao centavo.
Ex.: compra 9,59 → venda 15,98; compra 6,00 → venda 10,00. Editar a compra recalcula a venda na hora.
Ao tocar **Acertar preço**, compra e venda ficam gravadas no registro (`preco_compra_acertado`, `preco_venda_acertado`).
O preço continua sendo lançado no TouchPay; o app não muda o preço de venda dos mercadinhos (vem do planograma).

## Finalizar compra por operador e Histórico (08/12/2026)

Regras do Marcone: cada operador finaliza a **sua** compra. Os comprados dele vão para o **Histórico** com as
transferências e os abastecimentos do estoque central; na lista ficam só os não comprados, para conferência
(voltam pelo planograma na próxima lista).

- O quadro "Sua compra: N produtos comprados" aparece para quem tem compra a finalizar, com o botão **Finalizar minha compra**.
- Ao finalizar: os itens comprados por ele saem da lista; o que ele estava indo buscar volta para "A comprar"
  (assumido); os abastecimentos do central que ele registrou entram junto.
- Outro operador com item comprado ou indo buscar na lista: aparece "Outro operador também está comprando: Fulano.
  **Deseja encerrar? O outro operador está ciente?**" com **Sim, encerrar** / Cancelar.
- O Histórico guarda só os **últimos 90 dias** (08/12/2026): o mais antigo é apagado automaticamente (índice TTL do
  MongoDB em `compras_finalizadas.finalizada_em` e limpeza ao abrir a aba).
- Aba **Histórico**: data, operador, produtos, total; abrindo, cada produto com quantidade, valor e para onde foi
  (cada mercadinho e estoque central) e os abastecimentos.
- Os mercadinhos que receberam algo na compra ganham a marca de finalização. As quebras das ocorrências não dependem
  mais dela (27/12/2026): cada unidade levada conta até ser reposta. Assumido: um mercadinho que não recebeu nada não é marcado.
- API: `GET /api/compras/minha-compra`, `POST /api/compras/finalizar {outros_cientes}`, `GET /api/compras/historico`.
  Coleção nova `compras_finalizadas`.

Roteiro manual (celular, dois operadores):
1. Gere uma lista com 3 produtos. Operador 1: **Peguei** em um produto com valor acima do previsto e **Vou buscar** em outro.
2. Abra **Acertar preço**: a venda aparece calculada. Troque a compra (ex.: 9,59): a venda muda para 15,98. Toque **Acertar preço**.
3. Operador 2: **Vou buscar** no terceiro produto.
4. Operador 1: **Finalizar minha compra** → aparece a pergunta "Deseja encerrar? O outro operador está ciente?". Toque **Sim, encerrar**.
5. Na lista: o comprado sumiu, o "indo buscar" do operador 1 voltou para "A comprar", o do operador 2 continua com ele.
6. Aba **Histórico**: a compra do operador 1 com o produto, a quantidade de cada mercadinho e o valor.

## Fora da lista e Finalizar compra de outro operador (13/12/2026)

**Fora da lista** (botão no topo da tela, qualquer pessoa com a permissão Comprar no mercado):
- Abre uma janela com pesquisa dinâmica no cadastro de produtos (procura a cada letra, por nome, código ou código de barras).
- Escolhido o produto: quantidade comprada, valor de compra por unidade e destino. Pode marcar mais de um destino
  (mercadinhos ativos e Estoque central).
- Um destino: tudo vai para ele. Mais de um: digita a quantidade de cada um. A soma **não pode ser maior** que a
  quantidade comprada e, **confirmado pelo Marcone**, também não pode ser menor: a tela mostra "Faltam N un para
  distribuir" e só registra quando a conta fecha.
- O item entra direto em **Comprados**, no nome do operador, com a etiqueta "Fora da lista". Mercadinho = entrega no
  Recebimento dele; Estoque central = Recebimento estoque central (origem "Compra fora da lista"). Valor acima do
  previsto vai para Acertar preço. Entra no Finalizar compra e no Histórico ("(fora da lista)").
- **Voltar** desfaz a compra (entregas, recebimento do central, acerto de preço) e tira o item da lista. Não volta se o
  mercadinho ou o central já conferiu.
- API: `POST /api/compras/fora-da-lista {produto_codigo, quantidade, valor_unitario, destinos: [{destino, quantidade}]}`.

**Finalizar compra de outro operador** (**só o administrador**, confirmado pelo Marcone):
- Cartão "Compras de outros operadores sem finalizar" com cada operador que tem comprados ou abastecimentos sem
  finalizar. Botão "Finalizar compra de Fulano" pede a **justificativa** (obrigatória, mínimo 5 letras).
- A compra vai para o Histórico no nome do operador, com "Finalizada por X no lugar de Y. Justificativa: …". Auditoria:
  `compra_finalizada_por_outro`. Mesmo efeito do Finalizar normal (itens saem da lista, o "indo buscar" dele volta para
  A comprar, marca de finalização dos mercadinhos).
- API: `GET /api/compras/compras-abertas`, `POST /api/compras/finalizar-outro {operador_id, justificativa}`.
