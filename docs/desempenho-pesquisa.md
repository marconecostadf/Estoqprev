# Desempenho na pesquisa: tempo de conferência por funcionário

Pedido do Marcone em 07/12/2026. Tela **Desempenho na pesquisa** (menu Prevenção de perdas), **só do Administrador**.

## Regras combinadas
- **Conferência** = um dia de um mercadinho no calendário da Pesquisa nas câmeras, já fechado ("Terminei o dia" ou "Não houve quebra").
- **Conta a partir de 07/12/2026**, pela data em que o funcionário trabalhou (data do "Pegou o dia"), e não pela data do dia conferido. O filtro "De" não volta antes de 07/12.
- **Tempo de trabalho** = do "Pegou o dia" até o fim, **sem o almoço** e sem a pausa de "Fim/Início do expediente". Se o dia foi reaberto, vale a última vez que alguém pegou.
- **Ranking** (10 mais rápidas e 10 mais demoradas) pelo **tempo por ocorrência** = tempo de trabalho ÷ ocorrências registradas no dia. Conferência **sem ocorrência** fica fora do ranking e aparece só no histórico. "Não houve quebra" marcado direto, sem pegar o dia, aparece como "Marcado direto", sem tempo.
- **Almoço**: soma das saídas para almoço do funcionário no dia (data da saída). Acima de **1 hora** ganha a etiqueta vermelha "Almoço acima de 1 h".
- **Por funcionário**: conferências, ocorrências, dias trabalhados, média por dia, média por conferência, média por ocorrência (só das conferências com ocorrência) e quantos dias passou de 1 h de almoço.

## Técnica
- `GET /api/pesquisa-desempenho?de&ate&operador_id` (`backend/app/routers/desempenho_pesquisa.py`), 403 para quem não é do perfil Administrador, mesmo com todas as permissões.
- Front: `frontend/src/paginas/DesempenhoPesquisa.jsx`, rota `/desempenho-pesquisa`. Em `telas.js` a permissão `'administrador'` não é uma chave do catálogo: `auth.jsx` libera só para `perfil_id === 'administrador'`.
- Não grava nada novo: usa os horários que a agenda já registra em `pesquisa_dias.eventos`.
