# Dashboard e Etapa 2.2 — Lista de compra compartilhada (uso no mercado)

## O que foi feito

### Dashboard na tela inicial
- A tela **Início** agora tem um painel com até 7 cartões. Cada pessoa vê só os cartões que o perfil dela permite.
  - **Validade no central**: vencidos e vencendo.
  - **Estoque central**: unidades e valor pelo custo.
  - **Lista de compra**: itens, unidades, valor estimado e quantos ainda faltam comprar.
  - **Separação do central**: o que está reservado para cada mercadinho.
  - **Importações**: data do último Excel de cada mercadinho. O cartão fica em alerta quando passa de **2 dias** sem importar.
  - **Abaixo do mínimo**: produtos abaixo do mínimo por mercadinho.
  - **Movimentações recentes do central**.
- O prazo do alerta de importação é o novo parâmetro **"Dias sem importar para alertar"** (padrão 2, aceita de 1 a 60).

### Comprar no mercado (2.2)
- Há uma tela nova, **Comprar no mercado**, com a permissão **"Comprar no mercado (lista compartilhada)"**. Por padrão só o Administrador tem. Para o Comprador, libere em Perfis.
- Cada item mostra nome, código de barras, valor de compra previsto, quantidade e a divisão por mercadinho (★ = prioritário).
- **Estados e botões:**
  - **A comprar → "Vou buscar"** passa o item para **Indo buscar**, com o nome de quem foi buscar.
  - **"Comprado"** abre um pequeno formulário com:
    - **quantidade comprada**;
    - **valor pago por unidade** (em branco, vale o preço de compra calculado);
    - **validade**, que só aparece quando sobra excedente para o central.
  - **Voltar** volta um passo. Desfazer um "Comprado" apaga as entregas e tira do central o excedente que tinha entrado. Isso não é permitido quando o mercadinho já conferiu o recebimento.
  - **Ajustar quantidade** funciona enquanto o item não está comprado.
- **Tempo real:** quem estiver com a tela aberta vê na hora o que os outros marcam. No topo aparece o selo **"Ao vivo"**. Se a internet cair, ele muda e o app tenta reconectar sozinho.
- **Duas pessoas clicando ao mesmo tempo:** só a primeira vale. A segunda recebe "Este item acabou de ser atualizado por Fulano" e a lista recarrega.
- **Destino da compra:**
  - a parte que atende a necessidade vai para os mercadinhos, com o prioritário primeiro;
  - o **excedente entra no estoque central** com a validade informada e o **custo real**. Ele soma no lote do produto, com a validade mais antiga e o custo médio (regra da Etapa 1.3).
- **Comprar para o estoque central:** no fim da tela, você informa o código e a quantidade, e o item entra na lista "Direto para o estoque central". Tudo o que for comprado nele vai para o central.
- **Custo real e quem comprou** ficam gravados no item e na auditoria.
- **Imprimir**: a lista sai com os mesmos dados do celular, sem menu e sem botões.

## Testes automatizados
- **Backend, 14 novos:**
  - permissão;
  - sequência de estados com o nome de quem foi buscar;
  - **aviso em tempo real** chegando ao celular de outra pessoa conectada;
  - **dois cliques ao mesmo tempo** (um passa, o outro recebe "conflito");
  - entrega com o prioritário primeiro e o custo real gravado;
  - preço calculado quando não se informa o valor pago;
  - **excedente indo para o central**, com validade obrigatória;
  - excedente somando no lote existente;
  - **voltar estado** desfazendo as entregas e o central;
  - bloqueio de voltar depois do recebimento;
  - ajuste de quantidade;
  - **compra direta para o central**;
  - compra descontada da próxima lista;
  - acesso ao tempo real só para quem tem a permissão.
- **Frontend, 6 novos:**
  - acesso negado;
  - lista "ao vivo" com "Vou buscar";
  - atualização quando outra pessoa marca;
  - formulário de comprado com excedente e validade;
  - aviso de conflito;
  - voltar, ajustar quantidade, compra para o central e imprimir.
- **Dashboard:** 3 testes no backend e 2 no frontend.
- **Teste real no navegador:** um PC e um iPhone simulado com usuários diferentes. O iPhone marcou "Vou buscar" e "Comprado", e o PC viu as duas mudanças na hora, sem recarregar.

## Roteiro de teste manual (PC + celular)
1. Como `admin`, em **Perfis → Comprador**, marque **"Comprar no mercado"**. Crie (ou use) um funcionário Comprador.
2. Gere a lista em **Lista de compra**, como na Etapa 2.1.
3. Abra **Comprar no mercado** no PC (admin) e no celular (comprador). Os dois mostram o selo **"Ao vivo"**.
4. No celular, toque **"Vou buscar"** em um item. No PC, sem recarregar, aparece **"Indo buscar por (nome)"**.
5. No PC, tente "Vou buscar" no mesmo item pela outra aba antes de atualizar. Deve aparecer o aviso de que outra pessoa já atualizou.
6. No celular, toque **Comprado**:
   1. Coloque uma quantidade **maior** que a pedida. O app mostra "X un vão para o estoque central" e pede a validade.
   2. Informe o valor pago (por exemplo 6,90) e a validade, e confirme.
   3. No PC aparece "Comprado por (nome) · N un a R$ 6,90 · X un para o central".
7. Abra **Estoque central → Histórico**. Lá aparece a "Entrada de compra" com o excedente, a validade e o custo 6,90.
8. Toque **Voltar** no item comprado. Ele volta para "Indo buscar", e o histórico do central mostra o "Estorno de compra".
9. **Ajustar quantidade** em um item "A comprar" (por exemplo de 4 para 6).
10. Em **Comprar para o estoque central**, informe o código de um produto e uma quantidade. O item aparece como **"Direto para o estoque central"**. Ao comprar, tudo entra no central.
11. Toque **Imprimir**. A impressão sai sem menu e sem botões.
12. **Início**: confira os cartões. Para ver o alerta de importação, mude "Dias sem importar para alertar" para 1 em Parâmetros, com um mercadinho importado há mais de 1 dia.
13. **Auditoria**: confira "Compra registrada", "Compra voltou um passo", "Quantidade da compra ajustada" e "Compra direta para o central incluída".

## Pendências e o que foi assumido
- **A compra para um mercadinho vira uma entrega "em trânsito"** do mercado para o mercadinho. O mercadinho confere no **Recebimento** (Etapa 2.3), e ela já conta como "enviado depois do Excel" na próxima lista. *Confirme se é isso.*
- O **excedente soma no lote único do produto**, com a validade mais antiga e o custo médio, porque o central tem um lote por produto (Etapa 1.3). A especificação fala em "novo lote". *Confirme se é isso.*
- Se o excedente for **"sem validade"**, ele entra no central sem validade (produtos que não vencem).
- Ao desfazer uma compra, a quantidade sai do central, mas o custo médio do lote não é recalculado para trás.
- O tempo real funciona com **um processo** do servidor. Se o Emergent rodar mais de uma instância do backend, será preciso um canal comum (Redis). O endereço é `/api/ws/compras`, e o proxy do Emergent precisa aceitar WebSocket.
