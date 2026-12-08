# Levantamento de quebras (antes "Acerto de estoque")

Pedido do Marcone em 03/12/2026. Substitui a tela **Acerto de estoque** (30/11/2026). A Conferência física continua como está.

## O que foi feito

- **Nome novo no menu:** **Levantamento de quebras**. O endereço antigo `/acerto-estoque` abre a tela nova. A permissão continua a mesma (chave `acerto_estoque`), agora chamada "Levantamento de quebras". Os acertos antigos continuam salvos e aparecem como levantamentos do Estoque central.
- **Onde vai contar?** Primeiro escolhe-se o local: um dos mercadinhos ou o **Estoque central**. Pode haver um levantamento aberto por local.
- **Cabeçalho:** data e hora da **última contagem** daquele local (o último levantamento concluído) e a data e hora de **hoje**.
- **Lista:** cada produto já abre com a **quantidade editável** ao lado, começando na quantidade do sistema, e os botões **−** e **+**.
  - Estoque central: produtos do cadastro do central e os que têm saldo, com o saldo dos lotes.
  - Mercadinho: produtos ativos do mercadinho, com a "Qtd. Atual" do último picklist (na falta, o "Produtos a vencer"; sem nenhuma, 0), igual à Conferência física.
- **3 abas:** **Todos os produtos** (sem diferença), **Menor** (contou menos: quebra) e **Maior** (contou mais: diferença para mais).
  - Tocar − ou + já leva o produto para a aba certa. Ao digitar, ele muda de aba quando você sai do campo ou toca Enter.
  - Voltar a quantidade para a do sistema leva o produto de volta para Todos os produtos.
- **Salva ao sair:** tudo o que foi mexido é salvo de uma vez ao tocar **Voltar**, ao trocar de tela, ao esconder ou fechar o app. O cabeçalho mostra quantos produtos faltam salvar.
- **Concluir levantamento:**
  - Estoque central: ajusta o saldo (como o Acerto fazia). No Histórico aparece "Levantamento: para mais/para menos", com o motivo "Levantamento de quebras nº N".
  - Mercadinho: só registra. O estoque do mercadinho é ajustado no TouchPay.
- **Abatimento pelas ocorrências (mercadinho):** os produtos que entram numa ocorrência do **mesmo mercadinho** (o que a pessoa levou sem pagar) abatem a falta da aba Menor, porque a quebra foi achada.
  - Abate primeiro do levantamento mais recente do mercadinho. O que sobrar abate do anterior, e assim por diante.
  - Cada produto em Menor mostra "Achado em ocorrência: N un · Quebra que falta achar: N un", e o cabeçalho mostra o total achado.
  - O cálculo é feito na hora: se a ocorrência for alterada ou descartada, ou o orçamento cancelado, o abatimento acompanha. O que foi "pago no caixa" não abate.
  - Vale para levantamentos abertos e concluídos.
- **Aba Maior:** por decisão do Marcone, a diferença para mais **só fica registrada** por enquanto (não tem baixa).

### O que eu assumi (confirme ou corrija)
1. A aba **Todos os produtos** mostra os produtos sem diferença. Quem tem diferença sai dela e vai para Menor ou Maior.
2. Ocorrências de qualquer data abatem os levantamentos do mercadinho, sem olhar se o furto foi antes ou depois da contagem.
3. A diferença de cada produto conta a partir da quantidade do sistema no momento em que ele foi salvo (regra do Acerto, mantida).

## Ajuste de 04/12/2026: o campo é a quantidade da quebra

Pedido do Marcone: o campo de cada produto **vem vazio** e recebe a **quantidade da quebra**, não a contagem.
- Exemplo 1: o produto tem 10 no estoque e achamos 8. Digita **2** e toca **−**: vai para **Menor** (−2, contado 8).
- Exemplo 2: o produto tem 10 e contamos 12. Digita **2** e toca **+**: vai para **Maior** (+2, contado 12).
- − e + ficam desligados enquanto o campo está vazio. Só digitar não muda de aba; o produto muda quando você toca − ou +.
- Na aba Menor ou Maior o campo mostra a quebra e o botão marcado fica destacado. Dá para corrigir (digitar outro número e tocar de novo) ou tocar **Desfazer**, que leva o produto de volta para Todos os produtos.
- Uma quebra (−) maior que o estoque do produto é barrada com aviso.
- Continua salvando tudo ao sair da tela. O servidor recebe a diferença (`diferenca`) e calcula o contado (estoque + diferença).

**Conferência física do Estoque central:** passou a listar também os produtos do **cadastro do central** (planograma), mesmo sem saldo. Antes só apareciam os que tinham lote com saldo, e por isso a lista vinha vazia num central sem entradas lançadas.

### Roteiro de teste do ajuste
1. Abra **Levantamento de quebras**, escolha um local e abra o levantamento. Confira que os campos vêm vazios e que − e + estão desligados.
2. Num produto com estoque 10 (ou outro), digite 2 e toque **−**: ele vai para **Menor** com "−2 · contado 8".
3. Em outro, digite 2 e toque **+**: vai para **Maior** com "+2 · contado …".
4. Num produto com estoque pequeno, digite uma quebra maior que o estoque e toque −: aparece o aviso e ele não muda de aba.
5. Na aba Menor, toque **Desfazer** num produto: ele volta para Todos os produtos.
6. Toque **Voltar** e **Continuar**: as quebras continuam lá.
7. Abra **Conferência física**, escolha **Estoque central** e confira que aparecem os produtos do cadastro do central, inclusive os sem saldo.

## Testes
- **Backend:** testes do levantamento no central (abas, salvar vários de uma vez, validar tudo antes de gravar, última contagem, saldo só ao concluir, histórico, permissão) e no mercadinho (escolha do local, um aberto por local, concluir sem mexer no estoque, abatimento do mais recente para o mais antigo, ocorrência alterada, de outro mercadinho e descartada). **Regressão completa: 210 passaram, 0 falharam.**
- **Frontend:** 6 testes (acesso negado, nome no menu e endereço antigo, − e + mudando de aba, salvar de uma vez ao voltar, salvar ao trocar de tela, concluir no central e no mercadinho com o achado em ocorrência). **107 passaram, 0 falharam.** O build está ok.

## Roteiro de teste manual (PC + celular)
1. Entre com `MODO_TESTE=true`. Em **Perfis**, confira que "Levantamento de quebras" está liberado para quem vai usar. O Administrador já tem.
2. **No celular**, abra **Levantamento de quebras**. Confira que "Acerto de estoque" sumiu do menu.
3. Em **Onde vai contar?**, escolha um mercadinho. Confira no cabeçalho "Última contagem: nenhuma ainda" e a data e hora de hoje. Toque **Novo levantamento**.
4. Num produto, toque **−**: ele sai de Todos os produtos e aparece na aba **Menor**. Toque − mais uma vez lá.
5. Em outro produto, toque **+**: ele vai para a aba **Maior**.
6. Num terceiro, digite uma quantidade menor e toque fora do campo: ele vai para Menor.
7. Confira a frase "3 produto(s) a salvar ao sair". Toque **Voltar** e depois **Continuar**: as quantidades continuam lá.
8. Mexa em mais um produto e troque de tela pelo menu. Volte e confira que ficou salvo.
9. **No PC**, abra **Ocorrências** e crie uma ocorrência no **mesmo mercadinho**, com um dos produtos que estão em Menor (quantidade 1). Não precisa concluir.
10. Volte ao levantamento: o produto mostra "Achado em ocorrência: 1 un" e quanto falta achar.
11. Na ocorrência, tire o produto. No levantamento, o achado volta a 0.
12. Toque **Concluir levantamento** e confirme. Abra um novo levantamento no mesmo mercadinho: o cabeçalho mostra a data e hora do anterior em "Última contagem".
13. Escolha **Estoque central**, abra um levantamento, baixe 1 unidade de um produto e conclua. Em **Estoque central → Saldo** o saldo baixou 1, e no **Histórico** aparece "Levantamento: para menos".

## Cada operador abre o seu (08/12/2026)
- Antes havia um levantamento aberto por local, compartilhado. Agora **cada operador abre o seu**: um operador tem no máximo um em andamento por local, e outro operador pode abrir o dele no mesmo local.
- Ao abrir, o levantamento aparece **Em andamento** para todos: cartão "Em andamento" no início da tela (local, número, quem abriu, quando) e etiqueta "Em andamento" dentro do levantamento. Na lista de locais, "(seu em andamento)" ou "(em andamento)".
- Só quem abriu lança, conclui ou cancela. Os outros tocam **Ver** e só olham. O Administrador também pode cancelar o levantamento de outro (para limpar um esquecido).
- ASSUMIDO: um produto já lançado (com quebra) no levantamento aberto de outro operador do mesmo local fica bloqueado ("Já lançado no levantamento nº X de Fulano"), para a quebra não ser contada duas vezes.
- API: `GET /api/acertos` devolve `em_andamento` (todos os abertos, com `meu`) e, em cada local, `em_andamento` e `aberto` (o de quem pede). O levantamento traz `acerto.meu`; o produto lançado por outro traz `em_outro`.

### Roteiro de teste manual
1. Com `MODO_TESTE=true`, crie dois operadores de teste com "Levantamento de quebras" no perfil (ex.: TESTE Ana e TESTE Bruno).
2. **No celular**, entre como TESTE Ana, escolha o Estoque central e toque **Novo levantamento**. Confira a etiqueta "Em andamento". Lance a quebra de 1 produto (Coca) e toque **Voltar**: o cartão "Em andamento" mostra o seu com **Continuar**.
3. **No PC**, entre como TESTE Bruno, abra a tela: o cartão "Em andamento" mostra o da Ana com **Ver**. Toque **Ver**: dá para olhar, mas não há campo de quantidade nem Concluir.
4. Ainda como Bruno, escolha o Estoque central: aparece "Também em andamento aqui: nº X de TESTE Ana". Toque **Novo levantamento**: abre o dele. A Coca aparece "Já lançado no levantamento nº X de TESTE Ana". Lance outro produto e conclua.
5. Volte como Ana e conclua o dela. No Estoque central, confira que o saldo baixou nos dois produtos.
6. Como Administrador, abra um levantamento de um operador e confira o botão "Cancelar levantamento de Fulano".
