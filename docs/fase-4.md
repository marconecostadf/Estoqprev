# Fase 4: orçamento, cobrança e pagamentos (4.1 a 4.4)

Regras combinadas com o Marcone em 30/11/2026:
- pagamento parcial é aceito, e a pendência só recebe baixa quando o saldo zera;
- não há permissão especial para a foto;
- o vídeo entra por upload, só no PC;
- o acréscimo vale sempre;
- a foto nova é comparada lado a lado, e também de forma automática quando houver licença;
- nas demais perguntas, valem as recomendações.

## O que foi feito

### 4.1: Pessoas e orçamento (tela "Pessoas e orçamento", permissão "Pessoas e orçamento")
- **Cadastro da pessoa:** mercadinho e **foto obrigatória**, tirada das câmeras do mercado. No celular, o botão da foto abre a câmera.
  - Nome, telefone (WhatsApp), apartamento e observação são opcionais.
- **Comparar com quem já está cadastrado:** ao escolher a foto, o app mostra a foto nova **lado a lado** com as pessoas daquele mercadinho, com quem deve em primeiro lugar.
  - "É esta pessoa" abre o cadastro dela.
  - "Não é nenhuma delas" cadastra uma pessoa nova.
  - **Comparação automática:** se houver licença do reconhecimento facial (AWS Rekognition) no .env, as fotos aparecem ordenadas pela semelhança (ex.: "92% parecida").
  - Sem licença, a comparação é só a olho.
- **Vídeo do momento:** enviado **só pelo PC**, até 50 MB. No celular dá para assistir, mas o campo de envio não aparece.
- **Orçamento:**
  - Os produtos vêm da tabela de preços do mercadinho, pelo **preço de venda**.
  - **No PC, você arrasta o produto para a caixa.** No celular, toca em **+**. Os botões − e + ajustam a quantidade.
  - O app soma a quantidade e o valor.
  - **Fechar orçamento:** entra o **acréscimo dos Parâmetros** (10% por padrão, sempre). Os itens viram **furto/pendente** e a dívida vai para a Cobrança.
- **Na conferência:** num produto marcado como **furto**, aparece "Quem levou?".
  - Você escolhe a pessoa e a quantidade, e essas unidades vão para o orçamento dela.
  - Na **Crítica de perdas**, essas unidades aparecem como **Furto/pendente** e, depois de pagas, como **Recuperado**. O recuperado sai das perdas.

### 4.2: WhatsApp e Asaas (tela "Cobrança", permissão "Cobrança e pagamentos pendentes")
- **Enviar no WhatsApp:** abre a conversa (wa.me) com o texto pronto. A lista mostra só produto e quantidade, **sem valor unitário**:
  > Olá, Carlos! No mercadinho Meridian houve retirada de produtos e o pagamento não foi concluído:
  > • 2x Coca-Cola 350ml
  > • 1x Pipoca Bacon
  > Total: R$ 18,70. Para regularizar, pague por este link: https://…
- **Gerar link de pagamento (Asaas):**
  - No link, a pessoa escolhe **Pix, débito ou crédito**. O link vence em 7 dias.
  - O valor vem preenchido com o saldo e **pode ser menor (pagamento parcial)**. O mínimo da Asaas é R$ 5,00.
  - Um link novo desativa o anterior.
- **Pagamento parcial:**
  - Cada pagamento abate do saldo, e a pendência **continua aberta** com o que falta. A mensagem do WhatsApp passa a dizer "Já recebemos R$ X; falta R$ Y".
  - Quando o saldo zera, a dívida vira **recuperado**.
- **Webhook da Asaas** (`/api/asaas/webhook`, protegido por token):
  - **confirmado ou recebido:** abate do saldo;
  - **o mesmo aviso duas vezes:** não duplica;
  - **cancelado, estornado ou chargeback:** tira o pagamento, e a dívida **volta às pendências**;
  - **vencido:** o link deixa de valer, e você gera outro.
- **Registrar pagamento:** para dinheiro, Pix direto ou cartão recebido por fora, com valor, forma e quem recebeu.

### 4.3: Pagamentos pendentes
- **Pendências:** cada pendência mostra foto, pessoa, mercadinho, itens, total com acréscimo, o que já foi pago e o que falta, o link ativo e o histórico de links e pagamentos.
- **Uso:** funciona no PC e no celular, para cobrar durante a conferência.
- **Indicadores:** valor **recuperado** e **pendente** por período e por mercadinho, com o número de pessoas devendo.

### 4.4: Identificação pelo síndico (LGPD)
- **Síndico no cadastro do mercadinho:** nome e WhatsApp, na tela Mercadinhos.
- **"Enviar foto ao síndico":** manda **só a foto**, sem a lista de produtos nem valores, pedindo a identificação.
  - **No celular:** abre o compartilhamento do aparelho (WhatsApp) com a imagem.
  - **No PC:** baixa a foto e abre a conversa do síndico pelo link.
- **Registro de cada envio:** quem enviou, para quem e quando, no cadastro da pessoa e na Auditoria.
- **Quando o síndico responde:** você preenche o nome ou o telefone em "Dados da pessoa".
- **Foto e vídeo são apagados 90 dias depois do pagamento.**
  - O prazo fica nos Parâmetros.
  - A rotina roda quando o app sobe e a cada 12 horas.
  - Quem ainda deve não tem nada apagado.
  - Os dados da pessoa e o histórico ficam.

## Para usar a Asaas (sandbox)
1. Crie uma conta em **sandbox.asaas.com**. Depois, em Integrações → Chave de API, gere a chave.
2. No .env do servidor:
   - `ASAAS_API_KEY=` com a chave;
   - `ASAAS_URL=https://sandbox.asaas.com/api/v3` (em produção: `https://api.asaas.com/v3`);
   - `ASAAS_WEBHOOK_TOKEN=` com um texto longo que você inventa.
3. Na Asaas, em Integrações → Webhooks, configure:
   - a URL `https://SEU-ENDERECO/api/asaas/webhook`;
   - o mesmo token do `ASAAS_WEBHOOK_TOKEN`;
   - os eventos de **cobrança** (Payment).
4. Sem a chave, o botão "Gerar link" avisa que a Asaas ainda não está configurada. O WhatsApp e o pagamento registrado à mão funcionam normalmente.

**Reconhecimento facial automático (opcional):** precisa de licença da AWS. No .env:
- `RECONHECIMENTO_FACIAL=aws`
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `AWS_REGION`

Também é preciso instalar o `boto3`. Antes de ligar, veja a base legal da LGPD, porque é **dado biométrico sensível**. O app não guarda nada no serviço: em cada comparação ele envia as fotos e recebe só a semelhança.

## Testes
- **Backend:**
  - 14 testes novos:
    - foto obrigatória e vídeo;
    - orçamento pelo preço de venda com acréscimo;
    - texto do WhatsApp sem valor unitário;
    - **webhook confirmado, duplicado e cancelado/estornado**, com pagamento parcial;
    - link novo e link vencido;
    - pagamento à mão e indicadores;
    - **furto da conferência → furto/pendente → recuperado**;
    - **foto ao síndico sem a lista**;
    - apagar depois de 90 dias;
    - comparação lado a lado e automática;
    - permissões;
    - síndico no mercadinho;
    - parâmetros novos.
  - A Asaas e o reconhecimento facial são **simulados** nos testes, porque este ambiente não alcança esses serviços.
- **Frontend:** 4 testes novos (cadastro com comparação, orçamento, cobrança e acesso negado).
- **No navegador:**
  - **PC:** cadastrei a pessoa e arrastei 2 Coca para a caixa e +1 Pipoca: R$ 17,00. Ao fechar, ficou R$ 18,70 (+10%). Registrei R$ 10,00 à mão, e a pendência ficou em R$ 8,70.
  - **Celular:** a foto nova apareceu lado a lado com a do Carlos, e "É esta pessoa" abriu o cadastro dele. O campo de vídeo não aparece no celular.

## Roteiro de teste manual (PC + celular)
1. **Perfis:** libere "Pessoas e orçamento" e "Cobrança e pagamentos pendentes".
2. **Mercadinhos:** preencha o nome e o WhatsApp do síndico.
3. **Parâmetros:** confira o acréscimo (10%) e o prazo de 90 dias.
4. **No celular, "Pessoas e orçamento" → Nova pessoa:**
   1. Tire ou escolha a foto.
   2. Confira a comparação com as pessoas já cadastradas.
   3. Cadastre a pessoa só com o apartamento.
5. **No cadastro da pessoa:** toque **Enviar foto ao síndico**. O WhatsApp deve abrir só com a foto e o pedido de identificação, e o envio aparece registrado.
6. **No PC, abra a mesma pessoa:**
   1. Envie o vídeo.
   2. No orçamento, **arraste** 2 produtos para a caixa.
   3. Toque **Fechar orçamento**.
7. **Cobrança:**
   1. Toque **Enviar no WhatsApp** e confira o texto.
   2. Gere um link de R$ 5,00 (parcial) e pague pelo sandbox da Asaas. O saldo baixa e a pendência continua.
   3. Gere o link do restante e pague. A dívida some das pendências e o indicador mostra o valor recuperado.
8. **Conferência de mercadinho:**
   1. Marque uma falta como **furto**.
   2. Em "Quem levou?", escolha a pessoa.
   3. Finalize e feche o orçamento dela.
   4. Na Crítica, essas unidades aparecem como Furto/pendente.

## O que foi assumido
- **Acréscimo:** é calculado sobre o total do orçamento no momento em que ele é fechado. Mudar o parâmetro depois não altera as dívidas já fechadas.
- **Mínimo da Asaas:** o link tem um mínimo de R$ 5,00, que é o limite da própria Asaas.
- **Pagamento por fora:** pode ser registrado só até o valor do saldo.
- **Cancelar orçamento:** só é possível antes de qualquer pagamento. As unidades da conferência voltam a ser furto, sem pessoa.
- **"É esta pessoa":** abre o cadastro existente, e a foto nova não é guardada. Se quiser trocar a foto, use o cadastro.

### Contato de cobrança (22/12/2026)
- Na Cobrança, ícones de **WhatsApp** e **telefone** ao lado do nome da pessoa (uma cobrança) ou no cabeçalho do grupo (várias cobranças; a mensagem lista todas e o contato vale para todas). Sem telefone, ficam cinza e levam ao cadastro da pessoa; se houver responsável, o telefone é o dele.
- Tocar no ícone (ou em "Enviar no WhatsApp") marca **Entrado em contato** com data, meio e operador. **Desfazer** tira a última marca. O mesmo toque em até 2 minutos não conta de novo.
- O card da pessoa em Pessoas e orçamento mostra o último contato; ao abrir a pessoa, aparece a lista **Contatos de cobrança**.
- Coleção `contatos_cobranca`; permissão: a mesma da Cobrança.
