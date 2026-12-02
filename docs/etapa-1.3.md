# Etapa 1.3 — Estoque central (e fim da Fase 1)

## O que foi feito
- Nova tela **Estoque central** (menu) com três abas: **Saldo**, **Nova entrada** e **Histórico**. Nova permissão "Estoque central": por padrão só o Administrador tem, e você libera para outros perfis em Perfis.
- **Lotes**: o estoque central é um local próprio, separado dos mercadinhos, com saldo por produto e por lote (quantidade, validade e custo).
- **Nova entrada (lançamento manual)**: procura o produto no cadastro geral por código, código de barras ou nome. Depois pede quantidade (unidades inteiras), validade (ou "Produto sem validade"), custo de compra e motivo. **O custo e o motivo são obrigatórios.**
  - O custo vem **sugerido**: é o custo do cadastro geral ou, se ele não existir, o percentual dos parâmetros sobre o preço de venda (ex.: 15,99 × 60% = 9,59). Dá para trocar pelo custo real.
  - **Um lote só por produto** (sua escolha no cartão): toda entrada soma no lote do produto, que **fica com a validade mais antiga** e o custo médio ponderado. O histórico guarda a validade que realmente entrou, e o app lembra as validades mais novas recebidas para sugerir na troca de validade.
- **Verificação de validade**: um aviso no **Início** e no topo do **Estoque central** mostra quantos produtos estão **vencidos** e quantos **vencem dentro do prazo dos parâmetros** (30 ou 40 dias). "Ver produtos" abre o saldo já filtrado.
- **Alterar validade**: depois de conferir fisicamente, o operador troca a validade do lote. O app sugere a próxima validade recebida, exige motivo e exige marcar **"Conferi o estoque central e não há mais produto vencido deste item"**. Não aceita data passada. A troca fica no histórico (validade anterior → nova) e na auditoria.
- **Ajuste manual** de um lote, para mais ou para menos, com motivo obrigatório. O lote nunca fica negativo, mesmo com duas pessoas ajustando ao mesmo tempo.
- **Saldo**: lista por produto, com total de unidades e valor pelo custo. Ao tocar no produto, aparecem os lotes (o que vence primeiro fica no topo). **Vencido** fica em vermelho, e **vence em breve** (dentro do prazo de 30 ou 40 dias dos parâmetros) fica em amarelo, com os dias que faltam. Tem filtro "Só vencidos e vencendo" e busca.
- **Histórico único de movimentações**: tipo, produto, lote/validade, quantidade, custo unitário, valor, origem → destino, motivo, funcionário e data/hora. Filtros por tipo, produto e período, com paginação.
- **Valor das movimentações** sempre pelo custo de compra do lote.
- Auditoria registra entradas e ajustes. Com `MODO_TESTE=true`, lotes e movimentações recebem `is_test: true`.
- Entradas por compra, excedente e devolução ficam para a Fase 2, como está na especificação.

## Testes automatizados
- Backend: **20 novos testes** da 1.3 (um lote só por produto com a validade mais antiga, aviso pelo prazo dos parâmetros, alteração de validade com conferência, cálculo de custo pelo percentual e custo registrado, custo médio, situação de validade, sugestão de custo, entrada manual com lote e movimentação, campos obrigatórios, soma no lote com a mesma validade, lote novo com validade diferente, produto sem validade, ajuste para mais e para menos, ajuste que deixaria negativo, lote zerado, saldo por lote com destaque, prazo de 40 dias, histórico com funcionário e filtros, permissão).
- Frontend: **9 novos testes** (aviso de validade no início, sem aviso quando está tudo em dia, alterar validade exigindo a conferência, acesso negado, saldo por lote com destaque, ajuste para menos, nova entrada com custo sugerido, validade obrigatória ou "sem validade", histórico).
- **Regressão da Fase 1 (1.1 + 1.2 + 1.3)**: backend **87 passaram, 0 falharam**; frontend **34 passaram, 0 falharam**.
- Teste no navegador (iPhone simulado): saldo com lote vencido, lote vencendo e produto sem validade, nova entrada com custo sugerido e histórico.

## Roteiro de teste manual

### Preparação
1. Atualize o código (branch `etapa-1.3` ou main depois do merge) e reinicie backend e frontend.
2. Como `admin`, importe `1-cadastro-produtos.xlsx` (Etapa 1.2) para ter produtos no cadastro geral.

### Entradas e lotes
3. **Estoque central → Nova entrada** → procure "coca" → escolha "TESTE Coca-Cola 350ml". O custo vem sugerido como R$ 3,59 (60% de 5,99), com o aviso de que é pelo percentual.
4. Quantidade 10, validade daqui a 3 meses, custo 3,20, motivo "Saldo inicial" → Registrar → "novo lote com 10 un".
5. De novo, a Coca com validade **daqui a 6 meses**: 10 un, custo 3,40 → "somadas ao lote do produto (agora 20 un, validade …)". Continua a validade mais antiga (3 meses), com custo médio R$ 3,30.
6. De novo, a Coca com validade **daqui a 10 dias**, 4 un → o lote passa a ter 24 un e a validade de 10 dias. Em Saldo, fica "Vence em breve" em amarelo com "(10 dias)".
7. "TESTE Chocolate", validade **de ontem**, 2 un → o produto fica em vermelho, "Vencido".
8. "TESTE Pipoca", marque **Produto sem validade**, 6 un → fica "Sem validade".
9. Tente registrar sem motivo, sem custo ou sem validade (sem marcar "sem validade") → mensagens de erro, nada é gravado.

### Ajustes
10. Saldo → Coca → no lote de 20 un, **Ajustar** → Diminuir 3, motivo "Quebra" → o lote fica com 17.
11. Tente diminuir 50 no mesmo lote → "o ajuste deixaria o saldo negativo".
12. Aumentar 2, motivo "Contagem" → 19.

### Verificação e troca de validade
12b. Abra o **Início**: aparece o aviso "Validade no estoque central: 1 produto(s) vencido(s) e 1 vencendo em até 30 dias". Toque em **Ver produtos**.
12c. No Chocolate (vencido), toque em **Alterar validade**. Escolha uma data futura e escreva o motivo. Tente salvar sem marcar "Conferi…": o app não deixa. Marque, salve, e o aviso deixa de contar o Chocolate como vencido.
12d. Na Coca, **Alterar validade** já sugere as validades que entraram depois (3 e 6 meses).

### Saldo, alerta e histórico
13. Marque **Só vencidos e vencendo** → aparecem só os produtos vencidos ou vencendo.
14. **Parâmetros** → prazo 40 dias → volte ao saldo: o lote que vence em, por exemplo, 35 dias passa a ficar em amarelo. Volte para 30.
15. **Histórico** → aparecem as entradas e os ajustes com quantidade, custo, valor, origem → destino, motivo, seu nome e a hora. Filtre por "Ajuste para menos" e por período.
16. **Perfis** → libere "Estoque central" para "Operador do estoque central". Entre como `teste.central` / `teste123`, faça uma entrada e veja no Histórico o nome "Teste Operador Central".
17. Entre como `teste.comprador`: o menu não mostra Estoque central e `/estoque-central` dá "Acesso negado".

### No celular
18. Repita os passos 3, 6 e 10 no celular. A tabela de lotes e os botões cabem na tela.

## Pendências e o que foi assumido
- **Um lote só por produto**, com a validade mais antiga, conforme a sua escolha. Atenção para a Fase 2: com um lote só, "mandar primeiro o lote que vence primeiro" vira "mandar do lote do produto", e a validade mostrada é sempre a mais antiga até alguém trocá-la.
- Na troca de validade, a nova data não pode ser passada. "Produto sem validade" também é aceito.
- O custo é obrigatório na entrada, e o app sugere o custo do cadastro ou o percentual. O cálculo "custo registrado ou percentual" fica pronto e testado para as próximas etapas (compras, transferências).
- Cada movimentação guarda o custo real daquela entrada. O lote guarda o custo médio.
- Um lote que chega a zero sai do saldo, mas continua no histórico. Uma nova entrada com a mesma validade cria um lote novo.
- "Hoje", para validade, usa o fuso de São Paulo (`FUSO_HORARIO` no `.env`).
