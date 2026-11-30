# Importação dos 3 arquivos do TouchPay

## O que foi feito
- A tela **Importar do TouchPay** (antiga "Importar planilha") tem **3 quadros lado a lado**. No celular eles ficam um embaixo do outro.
- Cada quadro diz de onde exportar o arquivo no TouchPay:

| Quadro | Onde exportar no TouchPay | Para que serve |
|---|---|---|
| **Picklist** | Estoque › Picklist | O que cada mercadinho precisa: código de barras, descrição, categoria e quantidade a comprar |
| **Tabela de preços** | Vendas › Tabela de preço | O preço de venda do mercadinho. O preço de compra é venda / 100 × 60 (parâmetro "percentual de custo") |
| **Produtos a vencer** | Estoque › Relatórios operacionais › Produtos a vencer | A validade e a quantidade de cada produto |

- **Não há mais mapeamento de colunas.** O app reconhece cada arquivo pelas colunas fixas do TouchPay. Se você enviar o arquivo no quadro errado, ele avisa: "Este arquivo não parece ser… Colunas que faltam: …".
- **Ponto de venda:** o picklist e o "produtos a vencer" trazem o ponto, por exemplo "144480 - MERIDIAN VALPARAISO".
  - Na **primeira vez**, o app pergunta qual mercadinho é aquele ponto. Depois ele reconhece sozinho.
  - O código também pode ser cadastrado em **Mercadinhos → Código do ponto de venda no TouchPay**.
- **Tabela de preços:** o arquivo não diz o ponto, então você escolhe o mercadinho no quadro. Cada mercadinho tem a sua tabela.
- **Cada arquivo novo substitui o anterior daquele mercadinho.** Um produto que saiu do picklist deixa de ser pedido.
- No picklist, a aba "Consolidado" é ignorada. O app usa a aba de cada ponto de venda, então um arquivo com vários pontos importa todos de uma vez.
- Produtos novos entram no cadastro geral sem preço, porque o preço é de cada mercadinho.
- **Lista de compra:**
  - a necessidade é a **"Quantidade" do picklist**, menos o que o central ou uma compra já mandou depois da data do picklist;
  - o preço de venda vem da **tabela de preços do mercadinho**;
  - o preço de compra é a venda × 60%;
  - a categoria agora aparece no item.
- **Início:** o cartão "Picklist do TouchPay" mostra a data do último picklist de cada mercadinho. O cartão "Produtos para repor" mostra quantos itens o picklist pede.

## Testes
- **Backend:**
  - 12 testes novos de importação:
    - pedir para ligar o ponto e depois reconhecer sozinho;
    - picklist novo substituindo o anterior;
    - dois pontos no mesmo arquivo;
    - arquivo errado e valor inválido;
    - tabela de preços por mercadinho;
    - produtos a vencer;
    - lista de compra com picklist e preço × 60%;
    - código TouchPay no cadastro;
    - não ligar um mercadinho que já tem outro ponto;
    - permissão.
  - Testes antigos ajustados para a nova regra.
  - Total: **119 passaram, 0 falharam**.
- **Frontend:**
  - 5 testes novos: acesso negado, os 3 quadros com o caminho no TouchPay, ligar o ponto na primeira vez, tabela de preços pedindo o mercadinho, arquivo errado e validades.
  - Total: **52 passaram, 0 falharam**. O build está ok.
- **Com os seus arquivos reais** (sem guardar nada deles no repositório):

| Arquivo | Resultado |
|---|---|
| Picklist | 48 produtos (370 un) |
| Tabela de preços | 369 preços |
| Produtos a vencer | 216 produtos, 3 vencidos e 29 vencendo |

  A lista gerada saiu com 48 produtos. Exemplo: Água La Priori a R$ 2,50 de venda ficou com compra de R$ 1,50.

## Roteiro de teste manual
1. Em **Mercadinhos**, confira que o Meridian existe. O código TouchPay pode ficar vazio.
2. **Importar do TouchPay → Picklist:**
   1. Envie o Picklist.xlsx e toque **Conferir arquivo**.
   2. Na pergunta "Ponto 144480 - MERIDIAN VALPARAISO é qual mercadinho?", escolha o Meridian e confira de novo.
   3. O resumo mostra "48 produtos, 48 para repor (370 un)". Toque **Confirmar importação**.
3. **Tabela de preços:** escolha o Meridian, envie Tabela_de_Precos.xlsx, confira e confirme (369 preços).
4. **Produtos a vencer:** envie o arquivo. Ele reconhece o Meridian sozinho e mostra os vencidos e os vencendo. Confirme.
5. Teste o erro: envie o picklist no quadro de Tabela de preços. Aparece o aviso com as colunas que faltam.
6. Envie o picklist de novo. Agora ele não pergunta o ponto.
7. Em **Mercadinhos**, o Meridian mostra "TouchPay: 144480 - MERIDIAN VALPARAISO 26069".
8. **Lista de compra → Gerar lista**:
   - as quantidades são as do picklist;
   - a venda vem da tabela;
   - a compra é 60% da venda;
   - a categoria aparece no item.
9. **Início:** confira o cartão "Picklist do TouchPay" e o "Produtos para repor".

## O que foi assumido
- O desconto do que já foi enviado usa a **data do picklist** ("Data atualização" no arquivo). Assim, o que foi mandado depois que o TouchPay gerou o picklist não é pedido de novo.
- A validade dos mercadinhos já fica guardada. A tela que usa essa validade (sugerir transferência e destacar na compra) entra na **Etapa 2.4**.
- O e-mail da coluna "Responsável" da tabela de preços não é guardado.
