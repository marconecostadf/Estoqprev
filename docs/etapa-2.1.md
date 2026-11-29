# Etapa 2.1 — Rotina de geração da lista de compra

## O que foi feito
- Nova tela **Lista de compra** (menu lateral) e nova permissão **"Lista de compra (gerar e consultar)"**. Por padrão só o Administrador tem; libere para o Comprador em Perfis.
- Botão **Gerar lista**. Se já existe uma lista, o app pede confirmação, porque a nova **substitui a atual** e libera as reservas do central que ainda não foram separadas.
- Para cada mercadinho ativo e cada produto ativo nele:
  1. **Necessidade** = estoque mínimo − estoque local − o que foi enviado ao mercadinho (pelo central ou por transferência) **depois da data do último Excel** − o que já está separado para ele e ainda não foi enviado. Estoque local negativo conta como zero, e fração arredonda para cima.
  2. **Disponível no central** = saldo do lote do produto − o que já está reservado. **Lote vencido não é enviado** (vai tudo para a compra, e a tela avisa).
  3. O central atende **primeiro o mercadinho prioritário** e depois os demais **pela maior necessidade**.
  4. O que o central atende vira uma **separação reservada**, com a **validade em destaque** (amarelo quando está dentro do prazo de alerta dos parâmetros).
  5. Só o que falta vai para a **lista de compra**: **um item por produto**, com código, nome, código de barras, preço de compra, preço de venda, quantidade total e a divisão por mercadinho (★ = prioritário).
  6. **Preço de compra** = o do Excel do mercadinho; na falta, o percentual dos parâmetros sobre o preço de venda dele. Se o item junta vários mercadinhos, aparece o maior (e a divisão guarda o de cada um).
  7. Registra **quem gerou e quando** (na tela, no histórico de gerações e na auditoria).
- Duas pessoas gerando ao mesmo tempo: a segunda recebe "Já tem uma lista sendo gerada agora".
- A conta de "enviado depois do Excel" já lê os envios da Etapa 2.3 e as transferências da 2.4, que ainda não existem. Os testes simulam esses envios.

## Testes automatizados
- Backend: **14 novos**:
  - o **exemplo da especificação** (central 10; prioritário precisa 8 e outro 6 → 8 e 2 separados, 4 para comprar);
  - **central sem saldo** (tudo vai para compra);
  - **central com saldo suficiente** (nada vai para compra);
  - **reserva impedindo dupla alocação**, inclusive gerando duas vezes;
  - **envio posterior ao Excel descontado da necessidade** (o envio anterior ao Excel não conta, e transferência conta);
  - gerar de novo substitui e cancela reservas; prioridade e depois maior necessidade; lote vencendo enviado com destaque; lote vencido não enviado; inativos e quem está acima do mínimo ignorados; preço pelo percentual e o maior; fração arredondada para cima; quem gerou e permissão; duas gerações ao mesmo tempo.
- Frontend: **4 novos** (acesso negado, primeira geração com os itens, confirmação ao gerar de novo, separação por mercadinho com o prioritário primeiro e a validade em destaque). Mais 3 do menu lateral.
- Totais: backend **101 passaram, 0 falharam**; frontend **41 passaram, 0 falharam**.
- Teste no navegador (iPhone simulado) com as planilhas de exemplo.

## Roteiro de teste manual

### Preparação
1. Como `admin`, em **Mercadinhos**, deixe "Teste Mercadinho 1" como **prioritário**.
2. **Importar planilha**: `2-mercadinho-primeira.xlsx` no Mercadinho 1 e `3-mercadinho-segunda.xlsx` no Mercadinho 2 (mapeamento da Etapa 1.2).
3. **Estoque central → Nova entrada**: Pipoca Bacon, 6 un, validade daqui a 8 dias, custo 2,10.

### Geração
4. **Lista de compra → Gerar lista**. Deve aparecer "2 produto(s) para comprar (18 un) e 5 un separadas do estoque central".
5. Aba **Comprar**:
   - Chocolate, 10 un (Mercadinho 1 ★: 6, Mercadinho 2: 4), compra R$ 4,00, venda R$ 8,99;
   - Coca-Cola, 8 un (Mercadinho 2: 8), compra R$ 3,40.
6. Aba **Separar do central**: Mercadinho 1 (Prioritário), Pipoca 5 un, **validade em destaque** ("8 dias, Vence em breve").

### O exemplo da especificação (10 / 8 / 6)
7. Estoque central: entrada de **10 un** de Coca. No Excel do Mercadinho 1 (prioritário), deixe a Coca com estoque 2 e mínimo 10 (necessidade 8). No do Mercadinho 2, deixe estoque 0 e mínimo 6 (necessidade 6). Importe os dois.
8. **Gerar lista** → confirme. Separar: Mercadinho 1 = 8, Mercadinho 2 = 2. Comprar: Coca **4 un** (Mercadinho 2: 4).

### Outros casos
9. Gere de novo sem mudar nada: o resultado é o mesmo e as reservas não dobram (a separação continua 8 + 2).
10. Entrada de mais 50 Cocas no central → gerar: a Coca sai da compra.
11. Estoque central: altere a validade da Pipoca para uma data passada não é possível pela tela. Para ver o caso "vencido", lance uma entrada de outro produto com validade de ontem: ao gerar, aparece o aviso de vencidos não enviados, e o produto vai para a compra.
12. Entre como `teste.comprador` sem a permissão: "Acesso negado". Libere "Lista de compra" no perfil Comprador e gere a lista por ele. Na tela aparece "por Teste Comprador".
13. **Auditoria** → "Lista de compra gerada" com o resumo.

## Pendências e o que foi assumido
- **Lote vencido não é enviado** aos mercadinhos. Em vez disso, o que falta vai para a compra e a tela avisa. A especificação fala só de lote "dentro do prazo de alerta", que continua sendo enviado normalmente.
- A necessidade também desconta o que já está **separado e ainda não enviado** para aquele mercadinho, para não reservar em dobro.
- Com **um lote só por produto**, "mandar primeiro o lote que vence primeiro" vira "mandar do lote do produto".
- O preço de venda mostrado no item é o maior entre os mercadinhos do item.
- A impressão da lista e o uso no mercado (marcar, indo buscar, comprado) são a Etapa 2.2.
- **Alerta de validade dentro da lista de compra** (ponto em aberto): por enquanto o aviso aparece **só na separação**, como combinado.
