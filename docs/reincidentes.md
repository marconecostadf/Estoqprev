# Ocorrências e reconhecimento de reincidentes

Pedido do Marcone em 02/12/2026: registrar cada furto visto nas câmeras (mercadinho, data e hora, fotos e trechos de vídeo, produtos não pagos) e fazer o sistema reconhecer quem já é reincidente. Rotina intuitiva e de fácil operação.

## Regras combinadas
- O sistema só **sugere** quem é. Quem confirma é sempre o usuário ("É ela", "Não é" ou "Pessoa nova").
- A sugestão aparece a partir de **75%** de semelhança (Parâmetros, entre 50% e 99%).
- A comparação é só com as pessoas do **mesmo mercadinho** (os mercados são longe uns dos outros).
- Quem **nunca foi identificado** (sem nome) tem fotos, vídeos e assinatura do rosto apagados depois de **180 dias sem ocorrência nova** (Parâmetros). O histórico de valores fica.

## O que foi feito
**Tela "Ocorrências"** (menu e botão **Nova ocorrência** no cartão Câmeras do Início), em 3 passos:
1. **O que aconteceu:** mercadinho (lembra o último usado), data e hora (já vem com agora) e as fotos e vídeos arrastados de uma vez (até 10; vídeo até 50 MB, só no PC). Observação opcional.
2. **Quem é:** o servidor acha os rostos nas fotos e em 12 quadros de cada vídeo e junta os da mesma pessoa. Mostra o rosto e "Parece ser a Pessoa #12 · 92% parecida", com quantas ocorrências ela já tem e quanto deve.
   - **É ela:** liga a ocorrência à pessoa e guarda a assinatura nova, o que melhora as próximas sugestões.
   - **Não é:** tira a pessoa das sugestões desta ocorrência.
   - **Pessoa nova:** cria "Pessoa #13", com a foto do rosto e sem nome.
   - **Escolher na lista do mercadinho:** escolha a olho (serve também quando a foto não mostra o rosto).
   - Se aparecerem várias pessoas nas imagens, você toca em quem levou os produtos.
3. **O que levou:** a mesma caixa de produtos do orçamento (arrastar no PC, tocar em + no celular). **Concluir ocorrência** fecha o orçamento com o acréscimo e manda a dívida para a Cobrança. Dá para **Trocar pessoa** (volta ao passo 2) ou **Descartar** a ocorrência antes de concluir.

**Outras mudanças:**
- Pessoa sem nome aparece como "Pessoa #N" em todas as telas. A busca em Pessoas aceita "#12".
- O cadastro da pessoa mostra a lista de ocorrências dela. Ao colocar o nome, todo o histórico vai junto.
- A comparação da tela "Nova pessoa" agora usa o mesmo reconhecimento. Antes ela dependia de uma conta da AWS.
- Pessoas cadastradas antes desta etapa ganham número e assinatura (tirada da foto do cadastro) automaticamente.
- **Parâmetros:** "Sugerir a pessoa a partir de (%)" e "Apagar fotos e rosto de quem nunca foi identificado depois de (dias)".
- **Permissão nova:** `ocorrencias` ("Ocorrências e reconhecimento de reincidentes").

## Como o reconhecimento funciona
- Roda no próprio servidor com o OpenCV e dois modelos gratuitos (YuNet acha o rosto, SFace gera a "assinatura" de 128 números). Não precisa de conta externa nem de placa de vídeo. Os modelos estão em `backend/modelos/`.
- Não usei o InsightFace porque é pesado de instalar no Emergent (compilação e modelos grandes). O SFace tem precisão parecida em fotos frontais.
- A % é uma escala sobre o resultado do modelo: o limite recomendado pelos autores para "mesma pessoa" vale 75%.
- A assinatura fica só no banco do app. Para desligar o reconhecimento: `RECONHECIMENTO_FACIAL=nao` no `.env`. Aí a escolha é só a olho.

## Testes
- **Backend:** 185 passando, 14 novos em `tests/test_ocorrencias.py`. Usam rostos reais: a mesma pessoa em outra foto dá 90% ou mais, uma pessoa diferente fica abaixo de 75%, e uma foto sem rosto não gera assinatura. Também cobrem: vídeo vira rosto, só o mesmo mercadinho, mínimo dos Parâmetros, "Não é", voltar e descartar apagando o que foi criado, prazo de 180 dias e permissão.
- **Frontend:** 87 passando, 4 novos em `ocorrencias.test.jsx` (os 3 passos e o cartão do Início).
- **No navegador:** no PC, fiz uma ocorrência com foto e vídeo, que virou "Pessoa #1". No celular (iPhone 13), uma foto diferente da mesma pessoa sugeriu "Pessoa #1 · 100%". Toquei em "É ela", lancei os produtos e concluí. A dívida foi para a Cobrança, e o celular não tem rolagem lateral.

## Roteiro de teste manual
1. **PC, Início → Câmeras → Nova ocorrência:** escolha o mercadinho, deixe a hora e arraste 2 fotos e 1 vídeo exportados do SIM Next. Tire uma das fotos no "×". Toque em **Próximo**.
2. **Passo 2 (pessoa ainda não cadastrada):** deve aparecer o rosto e "Ninguém parecido neste mercadinho". Toque em **É uma pessoa nova**. O topo mostra "Pessoa #N".
3. **Passo 3:** adicione 2 produtos e toque em **Concluir ocorrência → Confirmar**. Deve aparecer "R$ X foi para a Cobrança de Pessoa #N".
4. **Nova ocorrência com outra foto da mesma pessoa:** deve sugerir "Parece ser a Pessoa #N" com 75% ou mais. Toque em **Não é**: a sugestão some. Volte em Ocorrências, abra essa ocorrência (está "Em andamento") e toque em **Escolher na lista do mercadinho → É esta**.
5. **Pessoas → Pessoa #N:** confira a lista de ocorrências. Coloque um nome e salve. Em Ocorrências, a linha passa a mostrar o nome.
6. **Outro mercadinho:** faça uma ocorrência com a mesma foto num mercadinho diferente. Não deve sugerir ninguém.
7. **Celular:** toque na área. Deve abrir a câmera ou a galeria, só com fotos. Faça os 3 passos. Não pode haver rolagem lateral.
8. **Descartar:** comece uma ocorrência, escolha "Pessoa nova" e toque em **Descartar esta ocorrência → Sim**. A pessoa nova não deve aparecer em Pessoas.
9. **Parâmetros:** mude a semelhança para 99% e repita o passo 4. Não deve sugerir, a menos que seja quase a mesma foto. Volte para 75%.

## O que foi assumido (confirme)
- A ocorrência exige pelo menos 1 produto para ser concluída. Se não souber os produtos, ela fica "Em andamento".
- Ocorrência concluída não se edita, exceto a data e a hora (ver `docs/ocorrencia-trocar-data.md`). Para corrigir os valores, use a Cobrança, como hoje.
- Depois do pagamento, as fotos e vídeos das ocorrências seguem o mesmo prazo de 90 dias das fotos da pessoa. A **assinatura** de quem já tem nome fica guardada, para reconhecer se a pessoa voltar.
- O vídeo precisa estar em MP4 (ou outro formato que o navegador abra). Se o SIM Next exportar em .dav, exporte em MP4.
- Ocorrências "Em andamento" abandonadas não são apagadas sozinhas. Dá para descartá-las na tela.

## Prompt para o Emergent
> Use este prompt só para esta etapa. O de publicação completa está em `docs/prompt-emergent.md`.

---

Atualize o EstoqPrev com a branch `claude/project-thread-06rs28` do repositório `marconecostadf/estoqprev`. Não reescreva o código: ele já está pronto e testado.

1. **Backend:** rode `pip install -r requirements.txt` de novo. Entraram `opencv-python-headless` e `numpy`. Os modelos de reconhecimento já estão em `backend/modelos/`: não baixe nada nem troque por outra biblioteca. Não é preciso nenhuma variável nova. Para desligar o reconhecimento, existe `RECONHECIMENTO_FACIAL=nao`, mas deixe ligado.
2. **Frontend:** rode `npm ci` e `npm run build` e publique `frontend/dist`.
3. **Testes:** `cd backend && python -m pytest` (185 testes) e `cd frontend && npm test` (87 testes). Todos devem passar.
4. **Perfis de acesso e planos:** adicione a função nova `ocorrencias` ("Ocorrências e reconhecimento de reincidentes") aos perfis de acesso e aos planos. O Administrador já recebe todas.
5. **Ao terminar os testes, apague todos os dados criados para teste:** troque `MODO_TESTE` para `false`, reinicie o backend e rode, na pasta `backend`:

```bash
python -m scripts.apagar_dados_teste --sim
```

## Fotos de rosto mais nítidas (13/12/2026)

A foto da pessoa criada pela ocorrência é o recorte do rosto. Antes ele saía da imagem já reduzida (1.600 px) e nunca
era ampliado, por isso em foto de câmera ficava cheio de pixels. Agora:

- o recorte sai da imagem **original** (a reduzida serve só para achar o rosto);
- recorte menor que 360 px é ampliado sem IA, sem inventar traços: tira o ruído/blocos do JPEG, amplia com Lanczos
  e dá uma nitidez leve; recorte maior que 480 px é reduzido; JPEG com qualidade 92 (`rostos._melhorar`);
- `python -m scripts.refazer_fotos_rostos` refaz, uma vez, os recortes já gravados a partir das fotos/vídeos da
  ocorrência que ainda existem, e troca a foto da pessoa só quando ela ainda é a cópia exata do recorte antigo
  (foto trocada à mão fica). Ocorrência refeita recebe `fotos_refeitas_em` e não é refeita de novo.

## Juntar duas pessoas (16/12/2026)

A mesma pessoa às vezes é cadastrada duas vezes (pega em dias diferentes, com fotos diferentes). Na tela da pessoa,
**Juntar com outra pessoa** mostra as pessoas do mesmo mercadinho (busca por nome, apto, telefone ou #número), as duas
lado a lado, e pergunta qual fica (por padrão, a que já tem nome).

- Tudo da que sai passa para a que fica: ocorrências, orçamentos/dívidas, cobranças, pagamentos, envios ao síndico e
  assinaturas do rosto (o reconhecimento passa a achar as duas aparências). Sugestão recusada da que sai vale para a que fica.
- Ficam as duas fotos (regra do Marcone): a foto da que sai vai para **Outras fotos** (`outras_fotos` na pessoa,
  `GET /api/pessoas/{id}/outras-fotos/{foto}`). O vídeo dela também fica guardado (`outros_videos`). Todas saem no prazo da LGPD.
- Nome, telefone, apto, observação e responsável são os da que fica; o que estiver vazio nela vem da outra.
- Só pessoas do mesmo mercadinho; permissão `pessoas`; registro `pessoas_juntadas` na Auditoria; sem desfazer.
- Rotas: `GET /api/pessoas/{id}/juntar-candidatas?busca=` e `POST /api/pessoas/juntar` (`{"fica_id", "sai_id"}`).
