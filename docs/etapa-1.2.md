# Etapa 1.2 — Importação de Excel com mapeamento de colunas

## O que foi feito
- Tela **Importar planilha** (menu), que funciona no PC e no celular. No celular, o botão de arquivo abre os arquivos do aparelho, como Downloads e Drive.
- Aceita **.xlsx** e **.xls**. Lê a primeira aba.
- **Mapeamento de colunas**: depois de escolher o arquivo, o app lista as colunas dele. Para cada campo, você escolhe a coluna correspondente e vê um exemplo do valor. As colunas não escolhidas são ignoradas. O mapeamento fica **salvo por tipo de planilha** (cadastro de produtos e lista de mercadinho) e vem preenchido no próximo envio.
- A **linha do cabeçalho** pode ser ajustada (para planilhas que têm título nas primeiras linhas). Ela também fica salva.
- **Cadastro de produtos**: importa código, nome, código de barras, preço de venda e preço de compra (opcional). Se o código já existe, atualiza; se não existe, acrescenta. Nada é apagado.
- **Lista do mercadinho** (escolhendo o mercadinho): importa código, nome, código de barras, preço de compra, preço de venda, estoque local, estoque mínimo e validade. As três regras são:
  1. o produto está no Excel e no mercadinho: atualiza quantidades e preços;
  2. o produto está no Excel e não está no mercadinho: entra no mercadinho, e também no cadastro geral se não existir lá;
  3. o produto está no mercadinho e não está no Excel: é inativado só naquele mercadinho, sem apagar nada. Se voltar num Excel futuro, é reativado.
- **Conferir antes de importar**: mostra X atualizados, Y novos e Z inativados (com a lista dos inativados e dos novos) sem gravar nada. Só grava quando você clica em "Confirmar importação".
- Grava a **data e hora de cada importação** por mercadinho, com quem importou, o arquivo e o resumo. A tela mostra a última importação do mercadinho e o histórico.
- **Erros com mensagem clara**, indicando a linha e a coluna: coluna faltando, campo obrigatório sem coluna, campo vazio, valor inválido, data inválida e código repetido no arquivo. Se houver qualquer erro, **nada é importado**.
- Aceita valores no formato brasileiro ("R$ 1.234,56", "15,99", "15/03/2027") e códigos que o Excel transformou em número (123.0 vira "123").
- Nova permissão **"Importação de planilhas"**. Por padrão só o Administrador tem; libere para outros perfis na tela Perfis.
- Auditoria registra cada importação confirmada.
- **Estoque local negativo no Excel é considerado zero.**
- A lista do mercadinho serve para compor a lista de compras: os preços dela ficam só naquele mercadinho (cada um tem seu markup) e nunca alteram o cadastro geral.
- Logo e ícone do EstoqPrev: banner na tela de login, ícone no cabeçalho, ícone do app instalado (Android e iPhone) e favicon.
- Tudo o que é criado na importação recebe `is_test: true` quando `MODO_TESTE=true`.

## Testes automatizados
- Backend (pytest): **67 passaram, 0 falharam**. São 22 novos e mais os 45 da Etapa 1.1 (regressão).
  - leitura de colunas e amostra; colunas extras ignoradas; a prévia não grava nada;
  - as três regras (atualiza, novo no mercadinho e no cadastro geral, inativa sem apagar); a inativação não afeta outro mercadinho; produto que volta é reativado sem duplicar;
  - data e hora da importação por mercadinho, histórico e auditoria; mapeamento salvo separado por tipo; cabeçalho na linha 2;
  - erros: coluna faltando, campo obrigatório sem coluna, valor inválido (preço, quantidade, data), nome vazio, código repetido, arquivo que não é Excel, formato .csv recusado, mercadinho não escolhido. Em todos os casos o banco continua vazio;
  - estoque negativo considerado zerado; a lista do mercadinho não altera os preços do cadastro geral;
  - formato brasileiro e código numérico; importação do cadastro de produtos e reimportação; a lista do mercadinho não duplica produto do cadastro; permissão; arquivo .xls antigo.
- Frontend (Vitest): **25 passaram, 0 falharam**. São 6 novos e mais os 19 da 1.1.
  - acesso negado sem permissão; fluxo completo (ler colunas, mapear, ver exemplo, resumo, confirmar); mapeamento salvo vem preenchido; coluna salva que sumiu do arquivo aparece marcada; exige mercadinho; erros listados sem botão de confirmar.
- Teste no navegador com celular Android simulado: primeira importação (4 novos), segunda (3 atualizados, 1 novo, 1 inativado) com o mapeamento já preenchido, planilha com erros e coluna faltando.

## Roteiro de teste manual
As planilhas de exemplo estão em `docs/planilhas-exemplo/` (todos os produtos começam com "TESTE").

### Preparação
1. Mesma preparação da Etapa 1.1. Rode de novo `pip install -r requirements.txt` (há bibliotecas novas para ler Excel).
2. Entre como `admin`. Em **Perfis**, veja que existe a permissão "Importação de planilhas".

### No PC
3. **Importar planilha** → Tipo "Cadastro de produtos" → arquivo `1-cadastro-produtos.xlsx`.
4. Mapeie: Código → "Código", Nome → "Descrição", Código de barras → "Cód. Barras", Preço de venda → "Preço Venda", Preço de compra → "Preço Custo". Veja os exemplos embaixo de cada campo.
5. "Conferir antes de importar" → deve mostrar **0 atualizados, 4 novos, 0 inativados** → Confirmar.
6. Tipo "Lista de um mercadinho" → Mercadinho "Teste Mercadinho 1" → arquivo `2-mercadinho-primeira.xlsx`. Mapeie também Estoque local → "Estoque", Estoque mínimo → "Est. Mínimo" e Validade → "Validade".
7. Conferir → **0 atualizados, 4 novos, 0 inativados** (e nenhum novo no cadastro geral, porque já vieram no passo 5) → Confirmar. Aparece "Última importação deste mercadinho" com a data e hora.
8. Mesmo mercadinho → arquivo `3-mercadinho-segunda.xlsx`. **O mapeamento já vem preenchido.**
9. Conferir → **3 atualizados, 1 novo, 1 inativado**. Abra "Ver inativados": deve ser a Pipoca Bacon. Confirmar.
9b. Abra a planilha `3-mercadinho-segunda.xlsx`, troque o Estoque de uma linha para -5 e importe: esse produto fica com estoque 0.
10. Mesmo mercadinho → `4-mercadinho-volta-pipoca.xlsx` → Conferir → **4 atualizados (1 volta a ficar ativo), 0 novos, 0 inativados** → Confirmar.
11. Mercadinho "Teste Mercadinho 2" → `2-mercadinho-primeira.xlsx` → Confirmar. Depois mande `3-mercadinho-segunda.xlsx` para o **Mercadinho 2**: a Pipoca sai só do Mercadinho 2. O Mercadinho 1 não muda.

### Erros
12. Envie `5-com-erros.xlsx` → Conferir → aparece "A planilha tem erros. Nada foi importado." com a lista: preço "abc" na linha 2, nome vazio, estoque "muito" e data 31/02/2027 na linha 3. O botão de confirmar não aparece.
13. Envie `6-coluna-faltando.xlsx` → Conferir → "Coluna faltando: "Est. Mínimo" (usada para "Estoque mínimo") não existe neste arquivo."
14. Tente enviar um arquivo que não é Excel (um PDF ou foto) → mensagem de formato não aceito.

### Permissão e auditoria
15. Entre como `teste.comprador`: "Importar planilha" não aparece no menu e o endereço `/importacao` mostra "Acesso negado".
16. Como `admin`, em **Perfis**, libere "Importação de planilhas" para o Comprador. Entre de novo como comprador: a tela aparece e a lista de mercadinhos carrega.
17. **Auditoria** → filtro "Planilha importada" → aparecem as importações com quem fez, quando e o resumo.

### No celular
18. Baixe uma das planilhas de exemplo no celular (por exemplo, pelo WhatsApp ou pelo Drive). Abra o app → ☰ → Importar planilha → toque no campo de arquivo e escolha a planilha. Repita os passos 8 e 9.

## Pendências e o que foi assumido
Assumido (me diga se algum estiver errado):
- **Campos obrigatórios**. No cadastro de produtos: código, nome e preço de venda. Na lista do mercadinho: código, nome, preço de venda, estoque local e estoque mínimo. Código de barras, preço de compra e validade são opcionais.
- **Qualquer erro bloqueia o arquivo inteiro.** Importar só as linhas boas seria perigoso, porque uma linha com erro que ficasse de fora seria tratada como "produto fora do Excel" e o produto seria inativado.
- O mapeamento é um só para os 4 mercadinhos (confirmado: todos exportam as mesmas colunas).
- Só a **primeira aba** da planilha é lida.
- Uma data inválida em uma linha (por exemplo, 31/02) bloqueia o arquivo, como qualquer outro erro.
- A dúvida sobre validade na lista de compra (ponto em aberto da especificação) fica para a Fase 2.

Respondido pelo Marcone (29/11): a lista do mercadinho não altera o cadastro geral (preço é por mercadinho); estoque negativo vira zero; os 4 mercadinhos usam as mesmas colunas.
