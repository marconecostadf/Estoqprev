# Pesquisa nas câmeras: agenda dos dias por mercadinho

Pedido do Marcone em 03/12/2026: antes de registrar uma ocorrência, o operador pega um dia na agenda, assiste às gravações desse dia e, ao acabar, termina o dia. Tudo fica registrado num histórico para consulta.

## Regras combinadas
- **Uma agenda por mercadinho:** cada dia mostra os nomes dos mercadinhos, cada um com a sua cor:
  - **verde**: livre, ninguém pegou;
  - **amarelo**: um operador está pesquisando (também durante o almoço e fora do expediente: o dia continua dele);
  - **vermelho**: terminado;
  - **azul**: não houve quebra (05/12/2026).
- **Só dias que já passaram** podem ser pegos. Hoje e os dias futuros ficam cinza, sem botão.
- **Um operador por mercadinho e dia.** Quando um operador pega, ninguém mais pega o mesmo mercadinho naquele dia.
- **Um dia por operador:** quem já está com um dia e um mercadinho não pega outro até terminar (nem durante as pausas).
- **Pausas em par** (um botão só aparece depois do outro):
  - "Saí para o almoço" → "Voltei do almoço";
  - "Fim do expediente" → "Início do expediente".
- **"Terminei o dia"** pede confirmação e deixa o dia vermelho. Só dá para terminar com o dia em andamento (volte da pausa antes). Desde 11/12/2026 também é recusado enquanto houver **ocorrência desse dia em andamento** (começada e não concluída): o aviso mostra o número dela e pede para concluir ou excluir antes.
- **"Não houve quebra"** (botão azul, 05/12/2026) fica em dois lugares: na janela do mercadinho verde (marca direto, sem pegar o dia) e ao lado de "Terminei o dia" (pede confirmação e termina o dia). Nos dois o dia fica **azul** e a ação entra no histórico do dia (quem e quando) e na Auditoria. Se já houver ocorrência registrada no dia, o botão ao lado de "Terminei o dia" recusa (houve quebra). O administrador reabre um dia azul como reabre um vermelho.
- **Só o administrador** cancela o dia que está com um operador ou reabre um dia terminado. O dia volta a ficar verde.
  - **Cancelar o dia de (operador)** (04/12/2026): apaga os horários desse operador no dia (do "Pegou o dia" em diante) e deixa o dia livre para outro pegar. O motivo é opcional. As ocorrências que ele já registrou **continuam** no dia e aparecem para quem pegar depois. Fica só um registro na Auditoria (`pesquisa_cancelado`: quem cancelou, de quem e o motivo).
  - **Reabrir o dia** (terminado) pede o motivo, que fica no histórico do dia.
- **Nova ocorrência só a partir do dia pego:** o botão fica no painel "Você está com…", e só aparece com o dia em andamento (não no almoço nem fora do expediente). O mercadinho e a data vêm do dia; o operador informa só a hora. O back-end recusa ocorrência de outro mercadinho ou de outra data.
- O **cartão Câmeras saiu do Início** (não há integração com o SIM Next). O campo "Endereço das câmeras" saiu dos Parâmetros.

## O que foi feito
- A tela **Ocorrências** virou **Pesquisa nas câmeras e ocorrências**:
  - painel **"Você está com Lago Sul · 02/12/2026"**: situação, hora em que começou, tempo trabalhado (sem as pausas) e os botões;
  - aba **Agenda da pesquisa**: o mês, com ‹ e › para trocar. Tocar no nome de um mercadinho verde abre uma **janela sobreposta logo abaixo do nome tocado** (05/12/2026; sem espaço embaixo, abre em cima) para confirmar que você pegou o dia: "Confirmar que você pegou o dia · Lago Sul · 02/12/2026", com **Pegar o dia** e **Cancelar**; ao clicar em qualquer um dos dois a janela some (Esc ou tocar fora também fecham sem pegar). Tocar num amarelo ou vermelho mostra o histórico daquele dia;
  - aba **Histórico**: consulta por período (de/até), mercadinho e operador, com dia, situação, operador, início, término, tempo trabalhado e quantas ocorrências foram registradas;
  - abaixo, a lista de **Ocorrências registradas** (igual antes).
- No celular a agenda vira lista: um dia por linha, só os dias que já passaram.
- Histórico de cada dia: "Pegou o dia", "Saiu para o almoço", "Voltou do almoço", "Fim do expediente", "Início do expediente", "Terminou", "Dia reaberto pelo administrador", cada um com data, hora, quem e motivo. Tudo também vai para a Auditoria (`pesquisa_pegou`, `pesquisa_saiu_almoco` etc.).
- A ocorrência guarda o dia de pesquisa em que foi registrada (`pesquisa_id`).

## Back-end
- Rotas novas em `backend/app/routers/pesquisa.py` (`/api/pesquisa`):
  - `GET /agenda?mes=AAAA-MM`, `GET /meu-dia`, `GET /historico?de=&ate=&mercadinho_id=&operador_id=`, `GET /{id}`;
  - `POST /pegar` (`{mercadinho_id, dia}`), `POST /{id}/almoco`, `/voltar-almoco`, `/fim-expediente`, `/inicio-expediente`, `/terminar`;
  - `POST /{id}/cancelar` (só administrador, `{motivo}` opcional) e `POST /{id}/reabrir` (só administrador, `{motivo}` obrigatório).
- Coleção nova `pesquisa_dias` (um registro por mercadinho e dia), com índices únicos `(mercadinho_id, dia)` e `aberto_por` (garante um dia aberto por operador, mesmo com dois toques ao mesmo tempo). Criados sozinhos no start.
- `POST /api/ocorrencias` passou a exigir o dia pego (409/422 com mensagem clara).
- O cartão `cameras` saiu do `GET /api/dashboard`.
- **Permissão:** usa a mesma função `ocorrencias` (quem registra ocorrências é quem pesquisa). Nenhuma chave nova.

## Testes
- **Backend:** 7 testes novos em `tests/test_pesquisa.py` (só dias passados; um operador por dia e um dia por operador; pausas em par e histórico; tempo trabalhado sem pausas; agenda do mês; só o administrador cancela (apaga os horários do operador, mantém as ocorrências) e reabre, com motivo; Nova ocorrência só do dia pego, do mesmo mercadinho e data, e não em pausa; permissão). Os testes antigos de ocorrência passaram a pegar o dia antes.
- **Frontend:** 8 testes (o 8º, de 05/12, cobre a janela de confirmação fechando com Cancelar, Esc e toque fora); 7 testes novos em `pesquisa.test.jsx` (cores da agenda; pegar com confirmação; não pega com dia aberto; botões em par; histórico e cancelar o dia do operador; operador comum não cancela; aba Histórico com filtros). Ajustados: Nova ocorrência (mercadinho e data do dia pego; sem dia manda para a agenda) e Início sem cartão Câmeras.
- Conferido no navegador, PC e celular (sem rolagem lateral).

## Roteiro de teste manual
1. **Administrador → Perfis:** confira que o perfil do operador tem **Ocorrências**. Cadastre (ou use) dois operadores, Ana e Beto.
2. **Ana, no PC → Ocorrências:** a agenda do mês aparece com os mercadinhos em verde nos dias que já passaram. Hoje e os dias futuros ficam cinza, sem botão.
3. Toque no **Lago Sul de ontem**: abre a janela "Confirmar que você pegou o dia". Teste **Cancelar** (nada muda), depois toque de novo → **Pegar o dia**. O nome fica amarelo com "Ana" e aparece o painel "Você está com Lago Sul…".
4. Toque em outro mercadinho verde: deve aparecer "Você já está com Lago Sul… Termine esse antes de pegar outro."
5. **Beto, no celular:** a agenda aparece em lista. O Lago Sul de ontem está amarelo; tocando, mostra o histórico (Ana pegou às …). Beto pega o **Meridian de ontem** (pode: outro mercadinho).
6. **Ana:** toque em **Saí para o almoço**. Só aparece **Voltei do almoço**; a Nova ocorrência some. Toque em **Voltei do almoço**. Depois **Fim do expediente** → só aparece **Início do expediente**. Toque nele.
7. **Ana → Nova ocorrência:** a tela mostra "Lago Sul · dia (ontem)". Informe a hora, solte uma foto e siga os passos como antes.
8. **Ana → Terminei o dia → Sim, terminei:** o Lago Sul de ontem fica vermelho. Ninguém mais consegue pegar.
7a. **Ocorrência em andamento (11/12):** com o dia pego, comece uma Nova ocorrência e saia dela sem concluir. Toque em **Terminei o dia → Sim, terminei**: aparece "Há uma ocorrência nº N em andamento neste dia. Conclua ou exclua a ocorrência antes de terminar o dia." e o dia continua amarelo. Conclua (ou exclua) a ocorrência e tente de novo: agora termina.
8a. **Não houve quebra (05/12):** toque num mercadinho verde de anteontem → **Não houve quebra** (azul). A janela fecha e o nome fica azul; tocando nele, o histórico mostra "Não houve quebra · seu nome". Depois pegue outro dia verde e toque em **Não houve quebra** ao lado de "Terminei o dia" → **Sim, não houve quebra**: o dia fica azul e o painel some. Com uma ocorrência registrada no dia, o sistema recusa e pede "Terminei o dia".
9. **Administrador:** toque no Meridian de ontem (com Beto) → **Cancelar o dia de Beto** → **Sim, cancelar**. Fica verde e, tocando de novo, os horários do Beto sumiram. Se ele tinha registrado uma ocorrência, ela continua na lista. Toque no Lago Sul de ontem (vermelho) → **Reabrir o dia** com motivo. Fica verde.
10. **Aba Histórico:** filtre por operador **Ana** e confira o dia com início, término, tempo trabalhado e 1 ocorrência. Toque na linha para ver todos os horários.
11. **Início:** o cartão Câmeras não aparece mais.

## O que foi assumido
- O tempo trabalhado não conta o almoço nem o período fora do expediente.
- Cancelar ou reabrir volta o dia para verde (livre); quem pegar depois continua no mesmo registro do dia.
- As ocorrências já cadastradas antes desta mudança continuam como estão (sem dia de pesquisa).
