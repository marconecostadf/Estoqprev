# Importar planograma: lista do mercadinho e estoque central

## O que foi feito
- Tela nova **Importar planograma**, no menu logo abaixo de "Importar do TouchPay". Ela usa a permissão nova `planograma`.
- O arquivo é o **Planograma geral** do TouchPay (**Vendas › Planograma geral**, versão Excel). As colunas são reconhecidas sozinhas. Se o arquivo for outro, a tela avisa quais colunas faltam.
- O arquivo não diz de qual mercadinho é, então você escolhe o mercadinho antes de enviar.
- **Chave de comparação:** o código de barras.
- **Um envio serve para as duas bases:**

| Base | Regra |
|---|---|
| **Lista do mercadinho** (base nova) | Guarda código, nome, categoria, quantidade em estoque ("Quant. atual"), quantidade desejada ("Nível de par") e validade (a validade virá do Excel de validade, um mercadinho por vez). Atualiza na hora. O que está no Excel e não está na base entra. O que está na base e não está no Excel sai: fica inativo, com data, e não é apagado de vez. |
| **Estoque central** | Funciona por **rodada**. Cada mercadinho ativo envia **um arquivo por rodada**. Quando o último mercadinho envia, aparece o botão **Atualizar estoque central** (desde 04/12 o central não é mais atualizado sozinho). O botão atualiza só a lista de produtos: não mexe na quantidade nem na validade. |

- **Quando você toca em Atualizar estoque central:**
  - o produto que está em algum arquivo e não está no central **entra com saldo 0**;
  - o produto que já está no central recebe o **nome, a categoria e o preço** do planograma, e o cadastro geral também;
  - o produto do central que não está em nenhum arquivo fica **marcado para exclusão**.
- **Exclusão no central:** o quadro "Marcados para exclusão" lista esses produtos. Você seleciona e toca em **Confirmar exclusão** ou em **Manter no central**. Produto com saldo também pode ser excluído: a tela avisa o saldo antes e, depois, lembra de retirar o produto do central. Os lotes do central não são alterados.
- **Na prévia (Conferir arquivo)** aparece o que entra e o que sai da lista do mercadinho antes de gravar.
- O quadro **Rodada do estoque central** mostra quem já enviou e quem falta. Também tem o botão **Cancelar rodada**: ele descarta os envios para o central, mas a lista de cada mercadinho já atualizada continua.
- Um mercadinho que já enviou aparece bloqueado na escolha até a rodada terminar.
- A importação antiga dos 3 arquivos do TouchPay continua como está. Ela será reescrita ou retirada depois.

## Datas de validade (mesma tela)
- Quadro **Datas de validade**. O arquivo é o **Produtos a vencer** do TouchPay (**Estoque › Relatórios operacionais › Produtos a vencer**).
- **Um arquivo só com todos os mercadinhos.** O app separa as linhas pela coluna "Estoque" (ponto de venda).
- Na primeira vez, o app pergunta qual mercadinho é cada ponto. Depois ele reconhece sozinho, e é a mesma ligação usada em "Importar do TouchPay".
- **Para cada mercadinho que veio no arquivo**, a validade da lista é trocada:
  - o produto da lista que veio no arquivo recebe a data do arquivo;
  - o produto da lista que não veio fica **sem validade**;
  - o produto do arquivo que não está na lista é **ignorado** e aparece na prévia para você conferir.
- Um mercadinho que não veio no arquivo não é alterado.
- A prévia mostra, por mercadinho, quantos produtos ficam com validade e quantos ficam sem, além de quantos estão vencidos e vencendo pelo prazo dos parâmetros.
- Pode enviar quando quiser, sem depender da rodada do central.

## Testes
- **Backend:** 10 testes novos em `tests/test_planograma.py`:
  - permissão;
  - escolher o mercadinho e reconhecer arquivo errado;
  - código repetido e preço inválido;
  - sincronização da lista do mercadinho;
  - um arquivo por mercadinho na rodada;
  - o central só conclui com todos os mercadinhos;
  - mercadinho inativo não conta;
  - marcar para exclusão, confirmar (inclusive com saldo, sem mexer nos lotes) e reativar quando o produto volta;
  - manter no central;
  - cancelar a rodada;
  - validade em arquivo único separado por mercadinho, com ligação do ponto e substituição;
  - validade com arquivo errado.
- **Frontend:** 5 testes novos em `planograma.test.jsx`:
  - acesso negado;
  - quadro da rodada com mercadinho já enviado bloqueado;
  - prévia com o que entra e sai, depois a confirmação;
  - exclusão com aviso de saldo;
  - validade: ligar o ponto, prévia e confirmação.
- **Regressão:** backend **170 passaram, 0 falharam**; frontend **81 passaram, 0 falharam**; build ok.
- **Com o seu arquivo real** (`Relatorio_estoque.xlsx`): **369 produtos** lidos, sem erros.
- **Com o seu Produtos a vencer real:** 216 produtos do ponto 144480 MERIDIAN lidos, sem erros.

## Roteiro de teste manual
1. Em **Perfis e permissões**, confira a função "Importar planograma". O Administrador já tem.
2. Abra **Importar planograma**. O quadro da rodada mostra todos os mercadinhos ativos como **Falta**.
3. Escolha o Meridian, envie o `Relatorio_estoque.xlsx` e toque em **Conferir arquivo**.
   - Na primeira vez aparecem 369 produtos que entram e 0 que saem.
   - Toque em **Confirmar importação**.
   - A mensagem diz quais mercadinhos ainda faltam para o central.
4. Na escolha de mercadinho, o Meridian aparece como "(já enviado nesta rodada)" e não pode ser escolhido.
5. Envie o planograma de cada um dos outros mercadinhos. No último envio, a mensagem diz "estoque central atualizado" com quantos produtos foram incluídos.
6. **Teste da exclusão:**
   1. Apague 2 linhas do arquivo de um mercadinho.
   2. Faça uma rodada nova enviando os arquivos de todos.
   3. Se esses 2 produtos não estiverem em nenhum outro arquivo, eles aparecem em **Marcados para exclusão**.
   4. Selecione e toque em **Confirmar exclusão**.
7. **Lista do mercadinho:** na prévia da rodada nova, os produtos apagados do arquivo aparecem em "Saem da lista".
8. **Validade:**
   1. Envie o arquivo Produtos a vencer, com todos os mercadinhos, no quadro **Datas de validade** e toque em **Conferir validades**.
   2. Na primeira vez, responda de qual mercadinho é cada ponto.
   3. Confira o resumo de cada mercadinho e toque em **Confirmar validades**.
   4. Envie de novo: agora o app não pergunta o ponto.
9. Toque em **Cancelar rodada** com uma rodada pela metade. Os quadros voltam para **Falta**.

## Regras confirmadas pelo Marcone (30/11)
- Preço do central é só referencial: fica o preço do **último arquivo enviado** na rodada.
- Produto com saldo **pode ser excluído** quando você confirmar; você retira fisicamente.
- A lista do mercadinho guarda também **qtd estoque, qtd desejada e validade**.
- Produto excluído que volta num planograma é reativado, na lista do mercadinho e no central.

## Prompt para o Emergent (só esta mudança)

---

Atualize o app EstoqPrev com a branch indicada pelo Marcone. Ela traz a tela nova **Importar planograma** (rota `/planograma` no frontend e `/api/planograma` no backend).

1. Não reescreva o código. Faça o deploy do backend e do frontend (`npm ci && npm run build`) como antes. O app cria sozinho os índices das coleções novas: `produtos_mercadinho`, `produtos_central` e `rodadas_central`.
2. Rode os testes: `cd backend && python -m pytest` e `cd frontend && npm test`. Todos devem passar.
3. Adicione a função nova `planograma` ("Importar planograma: lista do mercadinho e estoque central") aos **perfis de acesso** e aos **planos**. O Administrador já recebe todas.
4. Ao terminar os testes, **apague todos os dados criados para teste**:
   1. Troque `MODO_TESTE` para `false` e reinicie o backend.
   2. Na pasta `backend`, rode o comando abaixo.
   3. A saída deve terminar com "Dados de teste restantes: 0. Dados reais intactos: sim."

```bash
python -m scripts.apagar_dados_teste --sim
```

## Atualização de 22/12/2026: entrada a cada envio e aviso de remoção
- **Entrada:** cada planograma confirmado já dá entrada no estoque central, com saldo 0, nos produtos que não estão lá. Não espera os outros mercadinhos. Produto que tinha sido removido e voltou no arquivo é reativado. A prévia lista os que vão entrar.
- **Aviso:** quando todos os mercadinhos ativos enviaram, a tela mostra os produtos do central que não estão em nenhum arquivo, com o saldo de cada um. Vale também para produto com lote no central que nunca entrou na lista.
- **Remoção:** depois de "Atualizar estoque central", os produtos ficam em **Remover do estoque central**, **com ou sem saldo**, e só saem com a confirmação do usuário. Acabou a saída automática do produto sem saldo.
- Os lotes e as quantidades do central não são mexidos.
