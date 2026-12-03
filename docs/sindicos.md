# Síndicos: cadastro, envio pelo WhatsApp e acompanhamento

Pedido do Marcone em 03/12/2026: cadastro do síndico ligado ao mercadinho (só nome e telefone), envio da foto ao síndico pelo WhatsApp com o nome dele na mensagem, tela de conferência e acompanhamento dos envios com data e hora, e opção de dar baixa quando o síndico responder, para identificar a pessoa na ocorrência.

## Regras adotadas
- **Um síndico por mercadinho**, só **nome** e **telefone**. São os mesmos campos que já existiam no cadastro do mercadinho; a tela Síndicos só facilita.
- O envio é pelo **WhatsApp**, sem integração paga:
  - **PC (prioridade): WhatsApp Web.** A aba do WhatsApp Web abre na hora do clique, já na conversa do síndico com o texto pronto. A foto vai para a área de transferência (clique na conversa e aperte **Ctrl+V**) e também é baixada. Se o navegador bloquear a aba, aparece o botão **Abrir o WhatsApp Web**.
  - **Celular:** abre o "compartilhar" com a foto e o texto; se não der, abre o app do WhatsApp com o texto.
- Correção de 03/12/2026: antes a aba era aberta depois de falar com o servidor, e o navegador bloqueava. Também usava o "compartilhar" do Windows quando a janela do PC era estreita.
- A mensagem leva **só a foto**, sem produtos nem valores (regra da Fase 4), e o **nome do síndico**:
  > Olá, Sr. João! Tudo bem? Aqui é da equipe do mercadinho Meridian. Pedimos encarecidamente a sua ajuda no reconhecimento da pessoa desta foto (esteve no mercadinho em 02/12/2026 às 14:30). Se souber o nome, o apartamento ou o telefone, por favor nos responda por aqui. Muito obrigado!

  A parte "(esteve no mercadinho em ...)" só aparece quando o envio é feito pela ocorrência.
- Cada envio fica **aguardando resposta** até alguém dar baixa. A baixa tem duas opções:
  - **Identificou a pessoa:** nome obrigatório; apartamento e telefone opcionais. Os dados vão para a pessoa, e o nome aparece nas ocorrências, na cobrança e nos envios. Outros envios da mesma pessoa que ainda esperavam recebem baixa junto.
  - **Não reconheceu:** só registra a resposta.
  - As duas guardam data e hora da baixa, quem deu e uma observação opcional.
- **Desfazer baixa** devolve o envio para "aguardando". Os dados já gravados na pessoa ficam (corrija na tela da pessoa).
- **Reenviar** manda de novo no mesmo registro (conta quantas vezes e quando foi o último).
- Envios feitos antes desta mudança aparecem como "aguardando resposta".

## O que foi feito
- **Tela nova "Síndicos"** (menu lateral), com duas abas:
  - **Acompanhamento:** filtros "Aguardando resposta", "Respondidos" e "Todos", e por mercadinho. Cada envio mostra a foto, a pessoa (link para o cadastro), o mercadinho, o número da ocorrência, **data e hora do envio**, quem enviou, para qual síndico e telefone, e há quantos dias espera (fica vermelho a partir de 3 dias). Botões **Dar baixa** e **Reenviar pelo WhatsApp**. Quem espera há mais tempo aparece primeiro.
  - **Cadastro:** um cartão por mercadinho com nome e telefone do síndico e botão Salvar. A aba mostra quantos mercadinhos estão sem telefone.
- **Ocorrência concluída:** quando a pessoa ainda não tem nome, aparece o botão **Enviar foto ao síndico** (a mensagem diz o dia e a hora da ocorrência) e o link **Acompanhar envios**.
- **Tela da pessoa:** o botão que já existia usa a mensagem nova, e a lista de envios mostra "aguardando resposta" ou a resposta do síndico.
- **Auditoria:** `sindico_alterado`, `foto_reenviada_sindico`, `sindico_respondeu`, `sindico_baixa_desfeita` (além de `foto_enviada_sindico`, que já existia). A baixa "identificou" também gera `pessoa_alterada` com origem "resposta do síndico".
- **Permissão nova:** `sindicos` ("Síndicos: cadastro, envios pelo WhatsApp e acompanhamento das respostas"). Enviar a foto continua liberado para quem tem `pessoas` ou `ocorrencias`, e agora também `sindicos`.
- Back-end: `GET/PUT /api/sindicos`, `GET /api/sindicos/envios`, `GET /api/sindicos/envios/{id}/foto`, `POST /api/sindicos/envios/{id}/reenviar`, `/baixa` e `/reabrir`. `POST /api/pessoas/{id}/envios-sindico` aceita `ocorrencia_id`.

## Testes
- **Backend:** 199 passando, 6 novos em `tests/test_sindicos.py` (cadastro, mensagem com nome e data, acompanhamento e baixa "identificou", "não reconheceu", reenviar e desfazer, envio antigo, permissões).
- **Frontend:** 97 passando, 6 novos (5 em `sindicos.test.jsx` e 1 em `ocorrencias.test.jsx`).
- Build do frontend sem erros.

## Roteiro de teste manual
1. **PC, Síndicos → Cadastro:** no mercadinho de teste, coloque nome "TESTE Sr. João" e o **seu** telefone. Toque em **Salvar**: deve aparecer "Salvo." e o telefone formatado (61) 9xxxx-xxxx. Tente o telefone "123": deve dar erro.
2. **Ocorrências:** abra (ou crie) uma ocorrência concluída de uma "Pessoa #N" sem nome. Toque em **Enviar foto ao síndico**. No PC a foto é baixada e o WhatsApp abre na conversa do síndico com a mensagem pronta, começando por "Olá, TESTE Sr. João!" e com a data e a hora da ocorrência. Anexe a foto e envie para você mesmo.
3. **Síndicos → Acompanhamento:** o envio aparece em "Aguardando resposta (1)", com a data e a hora do envio, seu nome, o síndico e "enviado hoje".
4. Toque em **Reenviar pelo WhatsApp**: abre o WhatsApp de novo e o cartão mostra "Reenviado 1 vez".
5. Toque em **Dar baixa** → "Identificou a pessoa". Tente confirmar sem nome: deve pedir o nome. Coloque "TESTE Carlos", apartamento "B 302" e confirme. Deve aparecer "TESTE Carlos já aparece na ocorrência e na cobrança" e o envio sai de "Aguardando".
6. Em **Respondidos**, o envio mostra "Identificou", a data e a hora da baixa e os dados. Abra a ocorrência e a pessoa: o nome é "TESTE Carlos". Na Cobrança também.
7. Toque em **Desfazer baixa**: volta para "Aguardando". Dê baixa de novo como **Não reconheceu**: não pede nome.
8. **Tela da pessoa:** a lista de envios mostra a resposta do síndico.
9. **Auditoria:** filtre por "Baixa: síndico respondeu" e "Síndico alterado".
10. **Perfil sem a função Síndicos:** a tela Síndicos não aparece no menu.
11. **Celular:** repita o passo 2. Deve abrir o compartilhar com a foto e o texto; escolha o WhatsApp e o síndico. A tela Síndicos não tem rolagem lateral.

## Prompt para o Emergent

---

Atualize o EstoqPrev com a branch `main` do repositório `marconecostadf/estoqprev`. Não reescreva o código: ele já está pronto e testado. Esta mudança cria a tela **Síndicos** (cadastro do síndico de cada mercadinho com nome e telefone, envio da foto pelo WhatsApp com o nome do síndico na mensagem, acompanhamento dos envios com data e hora e baixa quando o síndico responde) e o botão "Enviar foto ao síndico" na ocorrência.

1. **Backend:** nada novo para instalar e nenhuma variável nova. Reinicie o backend (ele cria sozinho os índices novos de `envios_sindico`).
2. **Frontend:** rode `npm ci` e `npm run build` e publique `frontend/dist`.
3. **Testes:** `cd backend && python -m pytest` (199 testes) e `cd frontend && npm test` (97 testes). Todos devem passar.
4. **Perfis de acesso e planos:** adicione a função nova `sindicos` ("Síndicos: cadastro, envios pelo WhatsApp e acompanhamento das respostas") aos perfis de acesso e aos planos. Ela cobre as rotinas novas: cadastro do síndico, acompanhamento dos envios, reenviar, dar baixa e desfazer baixa. O envio da foto ao síndico também faz parte das funções `pessoas` e `ocorrencias`. O Administrador já recebe todas.
5. **Ao terminar os testes, apague todos os dados criados para teste:** troque `MODO_TESTE` para `false`, reinicie o backend e rode, na pasta `backend`:

```bash
python -m scripts.apagar_dados_teste --sim
```

## Correção de 03/12/2026: abrir o WhatsApp Web

Roteiro rápido (PC, com o WhatsApp Web já conectado no navegador):
1. Abra uma ocorrência concluída de uma "Pessoa #N" e toque em **Enviar foto ao síndico**.
2. Deve abrir uma aba do **WhatsApp Web** já na conversa do síndico, com a mensagem escrita.
3. Clique na conversa e aperte **Ctrl+V**: a foto aparece para enviar. Se não colar, arraste a foto baixada para a conversa.
4. Se a aba não abrir, deve aparecer na tela o botão verde **Abrir o WhatsApp Web**. Clique nele.
5. Repita em **Síndicos → Acompanhamento → Reenviar pelo WhatsApp**.

## Reaproveitar a aba do WhatsApp Web (03/12/2026)

Pedido: antes de abrir, ver se já há um WhatsApp Web aberto, para não abrir outro.

- **Limite do navegador:** por segurança, um site não consegue ver as abas de outros sites. Então o app **não consegue enxergar** um WhatsApp Web que você abriu por conta própria (pelo favorito, por exemplo).
- **O que o app faz:** reaproveita a aba do WhatsApp Web que **ele mesmo** abriu. Do segundo envio em diante, ele troca a conversa nessa mesma aba e traz ela para a frente, em vez de abrir outra. A aba tem um nome fixo, então isso vale também depois de recarregar a página do app, enquanto aquela aba continuar aberta.
- **Dica:** abra o WhatsApp Web sempre pelo botão do app (e não por um favorito), e deixe aquela aba aberta.
- **Se o WhatsApp não deixar:** o WhatsApp Web pode cortar a ligação com quem abriu a aba (proteção do próprio WhatsApp). Nesse caso abre uma aba nova e o WhatsApp mostra "Usar aqui": clique e feche a aba antiga. Não foi possível testar isso num navegador real daqui.

Roteiro rápido (PC):
1. Feche todas as abas do WhatsApp Web. Envie uma foto ao síndico: abre uma aba do WhatsApp Web.
2. Volte para o app e envie outra (ou toque em Reenviar). Deve aparecer "WhatsApp Web (a mesma aba de antes) aberto…" e **não** deve abrir aba nova: a aba de antes vem para a frente, já na conversa.
3. Recarregue a página do app (F5) e envie de novo: deve continuar usando a mesma aba.

## Reenvio no histórico e excluir registro (03/12/2026)

Pedido: se a ocorrência/pessoa já foi enviada ao síndico e está registrada, seguir com o envio e registrar cada reenvio no histórico, quantas vezes for preciso até a resposta; e botão para excluir o registro de envio da ocorrência ao síndico.

- **Envio repetido não bloqueia:** se a pessoa já tem um envio **aguardando resposta**, o WhatsApp abre normalmente, mas não nasce outro registro: o envio entra no **histórico** desse registro ("Enviado 3 vezes"). A mensagem na tela avisa: "Já estava registrado: este é o 3º envio, guardado no histórico."
- **Depois da resposta** (baixa dada), um envio novo cria um registro novo.
- **Histórico:** no Acompanhamento, toque em "Enviado N vezes" para ver cada envio com data, hora, quem enviou e a ocorrência.
- **Excluir registro:** botão em cada envio do Acompanhamento (aguardando ou respondido), com confirmação "Sim, excluir / Não". Exclui só o registro de envio; a ocorrência e a pessoa continuam. Fica na Auditoria ("Registro de envio ao síndico excluído") com o que havia no registro. Precisa da função `sindicos`.

Roteiro rápido:
1. Abra uma ocorrência concluída de uma "Pessoa #N" e toque em **Enviar foto ao síndico** duas vezes.
2. Na segunda, o WhatsApp abre de novo e aparece "Já estava registrado: este é o 2º envio".
3. Em **Síndicos → Acompanhamento** há **um** registro só, com "Enviado 2 vezes". Toque nele: aparecem os 2 envios com data e hora.
4. Toque em **Excluir registro** → **Não**: nada muda. De novo → **Sim, excluir**: o registro some. A ocorrência continua lá.
5. **Auditoria:** filtre por "Registro de envio ao síndico excluído".

Prompt para o Emergent:

---

Atualize o EstoqPrev com a branch `main` do repositório `marconecostadf/estoqprev`. Não reescreva o código: ele já está pronto e testado. Esta mudança: (1) no PC, o envio da foto ao síndico abre o WhatsApp Web na hora do clique e reaproveita a aba já aberta pelo app; (2) se a pessoa já foi enviada ao síndico e ainda espera resposta, o envio segue e entra no histórico do mesmo registro (sem criar outro); (3) botão **Excluir registro** em cada envio da tela Síndicos.

1. **Backend:** nada novo para instalar e nenhuma variável nova. Reinicie o backend.
2. **Frontend:** rode `npm ci` e `npm run build` e publique `frontend/dist`.
3. **Testes:** `cd backend && python -m pytest` e `cd frontend && npm test` (100 testes). Todos devem passar.
4. **Perfis de acesso e planos:** nenhuma função nova. A rotina nova "Excluir registro de envio ao síndico" faz parte da função `sindicos`; o envio continua também em `pessoas` e `ocorrencias`. Confira que essas funções estão nos perfis de acesso e nos planos. O Administrador já recebe todas.
5. **Ao terminar os testes, apague todos os dados criados para teste:** troque `MODO_TESTE` para `false`, reinicie o backend e rode, na pasta `backend`:

```bash
python -m scripts.apagar_dados_teste --sim
```
