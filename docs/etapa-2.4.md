# Etapa 2.4 — Validade e transferências (+ "Instalar o app" no Início)

## O que foi feito
- **Tela nova: Validade e transferências**, com a permissão nova "Validade e transferências".
  - Mostra os produtos **vencidos e vencendo**, conforme o prazo dos Parâmetros:
    - **nos mercadinhos**, pelo último arquivo "Produtos a vencer" do TouchPay;
    - **no estoque central**, pelo lote de cada produto.
  - Filtros: situação (vencidos e vencendo, só vencidos, só vencendo, todos), onde (mercadinhos e/ou central) e mercadinho.
  - Cada produto mostra a validade em destaque, a quantidade e o **valor pelo custo de compra**. O custo é a venda da tabela do mercadinho × 60%. No central, é o custo do lote.
  - Há um resumo no topo com quantos estão vencidos, quantos estão vencendo e o valor total. A tela pode ser impressa.
- **Transferir**, a partir de cada produto:
  - **de um mercadinho para outro**. O app sugere (★) o mercadinho que **mais pede aquele produto no picklist**, porque não temos dado de venda;
  - **de um mercadinho para o central (devolução)**. O produto entra no lote do central com a validade e o custo, seguindo a regra do lote único;
  - **do central para um mercadinho**. O produto sai do lote.
- **Produto vencido não vai para mercadinho.** Ele só pode voltar para o central.
- Não dá para transferir mais do que existe.
- Sem preço na tabela, o app pede o custo por unidade.
- **Histórico de transferências:** é uma aba da mesma tela. Mostra de onde, para onde, a quantidade, a validade, o valor pelo custo, o motivo, quem fez e quando. O que passa pelo central também aparece no histórico do Estoque central e na Auditoria.
- **Desconto na próxima lista:** o que um mercadinho recebe por transferência é descontado da necessidade na próxima lista de compra (regra da 2.1).
- **Início:**
  - cartão novo **"Validade nos mercadinhos"**, com os vencidos e os vencendo;
  - cartão **"Instale o EstoqPrev no seu celular"**, que só aparece para quem ainda não instalou:
    - no Android/Chrome, o botão **Instalar o app** abre a instalação do navegador. Sem ela, o botão mostra o passo a passo;
    - no **iPhone**, aparecem as instruções do Safari (Compartilhar → Adicionar à Tela de Início);
    - "Agora não" esconde o cartão por 7 dias;
    - quem abre pelo app instalado não vê o cartão.

## Testes
- **Backend:**
  - 8 testes novos:
    - a tela com mercadinhos e central e a sugestão de destino;
    - **mercadinho → mercadinho**;
    - **mercadinho → central**, com o registro no histórico do central;
    - **central → mercadinho**;
    - vencido só volta para o central;
    - **transferência descontada na próxima lista**;
    - sem preço pede o custo e o histórico registra;
    - permissão.
  - Total: **135 passaram, 0 falharam**.
- **Frontend:**
  - 4 testes novos da tela de validade e 5 do "Instalar o app".
  - Total: **65 passaram, 0 falharam**. O build está ok.
- **No navegador (iPhone simulado)**, com as planilhas de exemplo:
  - o Início mostrou as instruções de instalação do iPhone;
  - a tela de validade mostrou 1 vencido e 1 vencendo (R$ 43,16);
  - fiz duas transferências para o central, que apareceram no histórico.

## Roteiro de teste manual (PC + celular)
1. Em **Perfis**, libere "Validade e transferências" para quem vai usar.
2. Importe o **Picklist**, a **Tabela de preços** de cada mercadinho e os **Produtos a vencer**.
3. Abra **Validade e transferências**:
   - confira os vencidos (vermelho) e os vencendo (amarelo) dos mercadinhos e do central;
   - teste os filtros.
4. Em um produto **vencido** do mercadinho, toque **Transferir**. Só aparece "Estoque central (devolução)". Confirme. No **Estoque central → Histórico**, aparece "Devolução de mercadinho".
5. Em um produto **vencendo**, toque **Transferir**:
   1. O destino já vem com o mercadinho que mais pede no picklist (★).
   2. Ajuste a quantidade e confirme.
6. Em um lote do **central** vencendo, transfira para um mercadinho. O saldo do central baixa.
7. Aba **Histórico de transferências**: confira as três transferências com o valor e o funcionário.
8. **Lista de compra → Gerar**: o mercadinho que recebeu a transferência pede menos.
9. **No celular**, abra o Início:
   - no iPhone (Safari), aparecem as instruções; siga-as e abra pelo ícone. O cartão some;
   - no Android (Chrome), toque **Instalar o app**.

## O que foi assumido
- "Mercadinho que vende mais" virou **o que mais pede o produto no picklist**, porque o app não recebe as vendas do TouchPay.
- A transferência é imediata: não passa por separação nem recebimento. A quantidade no mercadinho de origem baixa na base de validades até o próximo arquivo do TouchPay.
- **Fim da Fase 2:** a regressão das Fases 1 e 2 foi rodada (os totais estão acima).

## Transferir do estoque central pela Separação e envio (27/12/2026)
- **Transferir** um lote do estoque central (em Validade e transferências ou no Estoque central, inclusive vencido) coloca o
  produto na hora em **Separação e envio → A separar**, para o mercadinho escolhido. Não precisa gerar lista de compra.
- A quantidade fica reservada no lote. O produto só **sai do central** e só entra no **Histórico de transferências** quando é **enviado**.
- Gerar outra lista, **Excluir lista** ou **Limpar base** não cancelam nem concluem a transferência. Ela sai da fila quando é
  enviada ou quando alguém toca em **Cancelar transferência** (em Separação e envio ou no Histórico, em "Aguardando envio").
- Lote já reservado pela lista: a transferência substitui a reserva do mesmo mercadinho; se faltar para outro mercadinho, a
  falta vai para o Comprar no mercado. O que já foi separado não é mexido.
- Ajuste para menos no central: corta primeiro as reservas da lista e depois as transferências (estas não viram compra).
- Transferência que sai de um **mercadinho** continua imediata.
