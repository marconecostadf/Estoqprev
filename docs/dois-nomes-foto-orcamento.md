# Dois primeiros nomes dos operadores e foto em Alterar orçamento (08/12/2026)

## O que mudou
- **Nomes dos operadores:** em toda a aplicação aparecem só os dois primeiros nomes de quem usa o sistema
  ("Maria Aparecida Souza Lima" vira "Maria Aparecida"). Partícula de ligação vai junto com o nome seguinte
  ("João da Silva Santos" vira "João da Silva"). O nome completo continua guardado no cadastro de Funcionários
  (o campo de edição mostra o nome inteiro; passar o mouse sobre o nome na lista também mostra).
  - A redução é feita na saída da API (`RespostaJSON` em `backend/app/main.py` + `encurtar_nomes` em `app/util.py`) e no
    tempo real das compras, então vale também para registros antigos. Campos: `por_nome`, `operador_nome`,
    `funcionario_nome`, tudo que termina em `_por_nome`, `cancelada_por`, `excluido_por`, `niveis_atualizados_por`.
  - Nome da pessoa da ocorrência, responsável, síndico, produto e mercadinho NÃO mudam.
  - No front: menu (nome de quem está logado), "Olá, ..." no Início, listas de Funcionários e Aprovação de acesso e o
    filtro de operador do Desempenho na pesquisa (`doisNomes` em `frontend/src/formatos.js`).
- **Alterar orçamento (ocorrência concluída):** mostra a foto da pessoa e a área "Trocar a foto". A foto nova grava na hora
  (não espera "Salvar alterações") e fica registrada na Auditoria (`pessoa_foto_enviado`).
  - `PUT /api/pessoas/{id}/midia/foto` agora aceita quem tem **Pessoas ou Ocorrências**. O vídeo continua só com Pessoas.

## Roteiro manual
1. Em Funcionários, crie "Maria Aparecida Souza Lima" (perfil com Compras e Ocorrências). A lista mostra "Maria Aparecida";
   ao editar, o campo mostra o nome completo.
2. Entre com ela: o menu e o "Olá" mostram "Maria Aparecida".
3. No Comprar no mercado, toque em um item ("Indo buscar"): aparece "por Maria Aparecida". Em outro celular, tentar pegar o
   mesmo item avisa "Outro operador (Maria Aparecida) está indo buscar este produto."
4. Confira também Levantamento de quebras, Estoque central (histórico), Agenda de pesquisa e Auditoria: só dois nomes.
5. Abra uma ocorrência concluída com valor a pagar, toque em **Alterar orçamento**: aparece a foto atual e "Trocar a foto".
   Escolha outra imagem: aparece "Foto trocada." e a foto muda no orçamento, no topo da ocorrência e em Pessoas.
6. Toque em Cancelar no orçamento: os itens não mudam, mas a foto nova fica.
