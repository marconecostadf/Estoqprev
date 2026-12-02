# Fase 3: conferência física e perdas (3.1, 3.2 e 3.3)

Regras combinadas com o Marcone em 30/11/2026 ("pode seguir" nas 6 recomendações).

## O que foi feito

### 3.1: Conferência física (tela "Conferência física", permissão "Conferência física e trocas")
- **Onde contar:** você escolhe o **estoque central** ou um **mercadinho** e toca **Começar conferência**.
  - Só pode haver uma conferência aberta por local. Quem chegar depois continua a que está aberta, pelo botão **Continuar**.
- **Contagem cega:** aparece a lista de produtos do local.
  - **Mercadinho:** os produtos do picklist e do arquivo "Produtos a vencer".
  - **Central:** os lotes com saldo.
  - Com a busca, você acha qualquer produto do cadastro pelo nome, pelo código ou pelo código de barras.
  - Você digita a quantidade contada e toca **Gravar**. Se errar, toca **Corrigir**.
  - A quantidade do sistema **não aparece** enquanto a pessoa conta.
  - O que ninguém contar fica fora da conferência, então a conferência pode ser parcial.
- **Quantidade do sistema:** o app guarda a quantidade do sistema no momento da contagem.
  - **Mercadinho:** a "Qtd. Atual" do último picklist. Na falta dela, a do "Produtos a vencer". Sem nenhuma das duas, o produto aparece como "sem quantidade no sistema" e a contagem é registrada mesmo assim.
  - **Central:** o saldo do lote.
- **Terminar contagem:** o app pede confirmação e mostra as diferenças. A partir daí não dá para recontar.
  - **Faltou:** cada produto pede o **motivo**, que pode ser quebra, furto ou perda. O app não finaliza enquanto houver falta sem motivo.
  - **Sobrou:** fica marcado como **sobra** automaticamente.
  - Cada diferença mostra a quantidade, o **valor pelo custo** e **quem contou**.
  - **Custo no mercadinho:** o preço de venda da tabela dele × 60%.
  - **Custo no central:** o custo do lote.
- **Finalizar:**
  - **Mercadinho:** a conferência **só registra**. O ajuste é feito por você no TouchPay.
  - **Central:** o saldo de cada produto é ajustado pela contagem. O ajuste aparece no histórico do central como "Conferência: falta" ou "Conferência: sobra", com o motivo.
- Abrir, terminar, finalizar e cancelar ficam registrados na **Auditoria**.

### 3.2: Vínculo de troca (dentro da conferência)
- Depois de terminar a contagem, o quadro **Troca** liga um produto que **faltou** a outro que **sobrou**. Exemplo: pipoca de bacon trocada por pipoca natural.
- **Quantidade trocada:** é a menor entre a falta e a sobra que ainda não foram trocadas. O que restar continua como perda (com motivo) ou como sobra.
- O que é trocado **sai das perdas**.
- O app mostra o valor do que faltou, o valor do que sobrou e a **diferença de valor**.
- Só se troca dentro da mesma conferência, ou seja, no mesmo mercadinho.
- A troca pode ser feita e desfeita também **depois de finalizada**, pelo botão "Ver e trocas" das conferências finalizadas.

### 3.3: Crítica de quebra e divergência (tela "Crítica de perdas", permissão "Crítica de quebra e divergência")
- **Filtros:**
  - onde: todos, só mercadinhos, só central ou um mercadinho;
  - período: de e até;
  - motivo: quebra, furto, perda, sobra ou troca;
  - divergência: para mais ou para menos;
  - funcionário, que é quem contou.
- **Totais:** unidades e valor perdidos, valor de quebra, de furto e de perda, sobra, e a diferença de valor nas trocas.
- **Tabela:** uma linha por divergência, com a data, o local, o produto, o motivo, a quantidade (+ ou −), o valor pelo custo, o sistema e o contado, e quem contou. A tela pode ser impressa.

## Testes
- **Backend:**
  - 6 testes novos:
    - contagem cega e divergência para mais e para menos (picklist, Produtos a vencer e sem sistema);
    - motivo obrigatório, atribuição a quem contou, mercadinho só registra, e as permissões separadas;
    - troca tirando o item das perdas, com a diferença de valor, a crítica e desfazer depois de finalizada;
    - ajuste do central pela conferência;
    - uma conferência aberta por local e cancelar;
    - filtros da crítica.
  - **Regressão das Fases 1, 2 e 3: 141 passaram, 0 falharam.**
- **Frontend:** 4 testes novos. **69 passaram, 0 falharam.** O build está ok.
- **No navegador (iPhone simulado):**
  - Contei Pipoca Bacon 2 (sistema 5), Pipoca Natural 4 (sistema 2) e Coca 9 (sistema 10).
  - Marquei a Coca como quebra e liguei 2 Bacon ↔ 2 Natural na troca. Diferença: −R$ 1,20.
  - O 1 Bacon restante ficou como furto.
  - A crítica mostrou 2 un perdidas: R$ 6,60, sendo quebra R$ 3,60 e furto R$ 3,00.

## Roteiro de teste manual (PC + celular)
1. Em **Perfis**, libere "Conferência física e trocas" e "Crítica de quebra e divergência" para quem vai usar. O Administrador já tem as duas.
2. Importe o **Picklist** e os **Produtos a vencer** do mercadinho que vai conferir.
3. **No celular**, abra **Conferência física**:
   1. Escolha o mercadinho e toque **Começar conferência**.
   2. Conte 3 ou 4 produtos: um a menos, um a mais e um igual. A quantidade do sistema não aparece.
   3. Use a busca para contar um produto que não está na lista.
4. Toque **Terminar contagem** e confirme:
   1. Confira as diferenças e quem contou.
   2. **Finalizar** fica desabilitado até marcar o motivo das faltas.
5. No quadro **Troca**, ligue o produto que faltou ao que sobrou e confira a diferença de valor. Marque o motivo do que sobrou da falta e toque **Finalizar conferência**.
6. Faça uma conferência do **Estoque central** com uma falta e uma sobra. Em **Estoque central → Histórico**, devem aparecer "Conferência: falta" e "Conferência: sobra", e o saldo deve estar ajustado.
7. **No PC**, abra **Crítica de perdas**:
   1. Teste os filtros de mercadinho, período, motivo, divergência e funcionário.
   2. Confira os totais.
   3. Imprima.
8. Tente abrir uma segunda conferência no mesmo mercadinho. O app avisa que já existe uma aberta. Cancele a primeira.

## O que foi assumido
- A pessoa que **contou** o item é quem fica com a divergência dele. Se duas pessoas contam na mesma conferência, cada uma fica com o que contou.
- **Ajuste no central quando o saldo mudou:** a quantidade do sistema é a do momento da contagem. Se o lote mudou entre a contagem e o fim, o ajuste aplica a diferença contada.
- Uma falta no central maior que o saldo atual baixa só até zerar.
- **Sobra no central sem lote:** cria o lote com o custo do cadastro (ou 60% da venda), sem validade.
- **Fim da Fase 3:** a regressão das três fases foi rodada (os totais estão acima).
