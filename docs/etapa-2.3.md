# Etapa 2.3 — Separação, envio e recebimento

## O que foi feito
- **Duas telas novas** e duas permissões:
  - **Separação e envio**: permissão "Separação e envio do estoque central";
  - **Recebimento**: permissão "Recebimento no mercadinho".
- **Situações:** Reservada (a lista gerou) → **Separada** → **Enviada** (em trânsito) → **Recebida**.
- **Separação e envio**, com três abas:
  - **A separar**: marque os itens (um por um ou o mercadinho inteiro) e toque **"Marcar como separado"**. O saldo do central ainda não muda. Dá para **desfazer a separação** enquanto o item não foi enviado.
  - **Separadas (a enviar)**: marque e toque **"Enviar (sai do central)"**. O saldo **sai do central** e o histórico registra a saída "Envio para (mercadinho)". **Lote vencido não é enviado.** Se o central não tiver saldo, o item continua separado e a tela mostra o motivo.
  - **Em trânsito**: o que foi enviado e ainda não chegou, com o total em unidades e o **valor pelo custo**, separado entre "do central" e "de compras" (as compras da Etapa 2.2).
- **Recebimento**, por mercadinho:
  - Cada item mostra o que foi enviado, a origem (central ou compra), quem enviou e a validade.
  - Você informa a **quantidade que chegou**. Se for diferente, o app mostra **"Divergência: N a menos / a mais"**, pede uma observação e **registra a divergência**.
  - **"Chegou tudo certo"** recebe o mercadinho inteiro sem divergência.
- A **validade fica em destaque** (amarelo para "vence em breve", vermelho para vencido) na separação, no envio, no trânsito, no recebimento e na **impressão**. As duas telas têm o botão Imprimir.
- **Quem separou, quem enviou e quem recebeu** ficam gravados, com data e hora, e também na auditoria.
- A próxima lista de compra desconta o que foi **recebido de fato** quando há divergência, e o que foi enviado enquanto ainda está em trânsito.
- O cartão "Separação do central" do Início agora abre esta tela.

## Testes automatizados
- **Backend, 11 novos:**
  - permissões das duas telas;
  - **fluxo completo**: separar → enviar (o central baixa e o histórico registra) → receber, com quem fez cada passo;
  - não dá para pular etapas;
  - **divergência a menos e a mais**;
  - **saldo em trânsito correto** em unidades e em valor, antes e depois de receber;
  - compra em trânsito e recebida (e a compra não pode mais ser desfeita);
  - lote vencido não é enviado;
  - envio sem saldo volta para separado;
  - desfazer a separação;
  - recebido com divergência descontado na próxima lista.
- **Frontend, 4 novos:**
  - acesso negado;
  - separar em lote com validade em destaque;
  - erro no envio e aba Em trânsito com o valor;
  - recebimento com divergência e "Chegou tudo certo".
- **Regressão completa (Fases 1 e 2 até aqui):** backend **129 passaram, 0 falharam**; frontend **53 passaram, 0 falharam**; build ok.
- **Teste real no navegador:** separar e enviar 8 un, ver o trânsito (12 un, das quais 8 do central e 4 de compras) e receber 7 (divergência de −1 registrada).

## Roteiro de teste manual (PC + celular)
1. Em **Perfis**:
   - libere **"Separação e envio"** para o Operador do estoque central;
   - libere **"Recebimento"** para o Operador de mercadinho.
2. Tenha uma lista gerada com itens separados do central (roteiro da 2.1, exemplo 10 / 8 / 6).
3. **Separação e envio → A separar**: confira a validade em destaque. Marque o Mercadinho 1 inteiro e toque **Marcar como separado**. Em **Estoque central**, o saldo continua igual.
4. Aba **Separadas**: aparece "Separado por (nome)". Teste **Desfazer separação** em um item e separe de novo.
5. Marque os itens e toque **Enviar**. Em **Estoque central → Histórico**, aparece "Envio para Mercadinho 1" e o saldo baixou.
6. Aba **Em trânsito**: confira as unidades e o valor (quantidade × custo). Toque **Imprimir**.
7. No celular, como operador do mercadinho, abra **Recebimento** e filtre o Mercadinho 1:
   - em um item, informe **1 a menos**. Aparece "Divergência: 1 a menos". Escreva uma observação e confirme;
   - em outro mercadinho, toque **Chegou tudo certo**.
8. Volte em **Em trânsito**: o que foi recebido saiu da conta.
9. Gere a lista de novo. O mercadinho que recebeu 1 a menos volta a ter necessidade dessa 1 unidade.
10. **Auditoria**: confira "Item separado no central", "Item enviado ao mercadinho" e "Item recebido no mercadinho" (com a divergência).

## Pendências e o que foi assumido
- **A divergência fica só registrada.** O que chegou a menos **não volta para o central** e não vira perda automaticamente. O tratamento (quebra, furto ou perda) entra na **Fase 3 (conferência)**. *Confirme se é isso.*
- Não há vínculo de funcionário com mercadinho (combinado na Fase 1), então quem tem "Recebimento" pode receber para qualquer mercadinho.
- O envio é valorizado pelo custo do lote **no momento do envio** (custo médio).
