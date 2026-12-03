# Trocar a data e a hora de uma ocorrência

Pedido do Marcone em 03/12/2026: permitir trocar a data e a hora de uma ocorrência já cadastrada, porque pode haver cadastro errado.

## Regras combinadas
- Quem tem a permissão **Ocorrências** pode trocar a data e a hora **sempre**: com a ocorrência em andamento ou já concluída.
- Cada troca fica **guardada**: quem trocou, quando, a data antiga e a nova. Aparece na própria ocorrência ("Data trocada 1 vez") e na Auditoria (`ocorrencia_data_trocada`).
- Data e hora **no futuro** continuam bloqueadas, como no cadastro.
- Não aceita a mesma data e hora de antes.

## O que foi feito
- Na tela da ocorrência (passos 2 e 3 e na ocorrência concluída), ao lado de "mercadinho · data e hora", há o botão **Trocar data e hora**. Abre o campo já preenchido com a data atual, com **Salvar** e **Cancelar**.
- Abaixo aparece "Data trocada N vezes". Tocando, mostra a lista: "02/12/2026 10:00: Ana trocou de 01/12/2026 14:20 para 30/11/2026 09:05".
- A lista de Ocorrências e a lista de ocorrências da pessoa passam a ordenar pela data nova.
- Back-end: `PUT /api/ocorrencias/{id}/data-hora` com `{"data_hora": "..."}`. Grava em `trocas_data_hora` na ocorrência.
- Nenhuma permissão nova: usa a função `ocorrencias`.

## O que não muda
- O prazo de **180 dias** para apagar fotos e rosto de quem nunca foi identificado conta a partir do dia em que a ocorrência foi **concluída**, não da data do fato. Trocar a data não mexe nesse prazo.
- Valores e produtos da ocorrência concluída continuam sendo corrigidos pela Cobrança.

## Testes
- **Backend:** 193 passando, 1 novo (`test_trocar_data_e_hora` em `tests/test_ocorrencias.py`): troca em andamento e concluída, histórico, hora de Brasília, bloqueio de futuro, data inválida, mesma data, ocorrência inexistente, auditoria e permissão.
- **Frontend:** 91 passando, 1 novo em `ocorrencias.test.jsx`: troca numa ocorrência concluída e mostra o histórico.
- Build do frontend sem erros.

## Roteiro de teste manual
1. **PC, Ocorrências → Nova ocorrência:** cadastre uma ocorrência com a data de ontem e avance até o passo 2.
2. Ao lado de "mercadinho · data e hora", toque em **Trocar data e hora**. O campo deve vir com a data de ontem. Mude para anteontem às 09:05 e toque em **Salvar**. Deve aparecer "Data e hora trocadas." e a data nova no topo.
3. Toque em **Data trocada 1 vez**: deve mostrar seu nome, a data antiga e a nova.
4. Tente uma data de amanhã: o campo não deixa, ou aparece "A data e a hora não podem ser no futuro."
5. Termine a ocorrência (pessoa e produtos) e conclua. Na tela da concluída, troque a data de novo. Deve aparecer "Data trocada 2 vezes".
6. Volte em **Ocorrências**: a linha mostra a data nova e fica na posição certa pela data.
7. **Auditoria:** filtre por `ocorrencia_data_trocada`. Devem aparecer as 2 trocas.
8. **Perfil sem Ocorrências:** entre com um funcionário sem essa permissão. A tela de Ocorrências não aparece.
9. **Celular:** abra uma ocorrência e troque a data. O campo de data e hora do celular abre, e a tela não tem rolagem lateral.

## Prompt para o Emergent

---

Atualize o EstoqPrev com a branch `claude/project-thread-pkgj3c` do repositório `marconecostadf/estoqprev`. Não reescreva o código: ele já está pronto e testado. Esta mudança só permite trocar a data e a hora de uma ocorrência já cadastrada.

1. **Backend:** nada novo para instalar e nenhuma variável nova. Reinicie o backend.
2. **Frontend:** rode `npm ci` e `npm run build` e publique `frontend/dist`.
3. **Testes:** `cd backend && python -m pytest` (193 testes) e `cd frontend && npm test` (91 testes). Todos devem passar.
4. **Perfis de acesso e planos:** a rotina nova "Trocar data e hora da ocorrência" faz parte da função `ocorrencias` ("Ocorrências e reconhecimento de reincidentes"). Confira que essa função está nos perfis de acesso e nos planos. O Administrador já recebe todas.
5. **Ao terminar os testes, apague todos os dados criados para teste:** troque `MODO_TESTE` para `false`, reinicie o backend e rode, na pasta `backend`:

```bash
python -m scripts.apagar_dados_teste --sim
```
