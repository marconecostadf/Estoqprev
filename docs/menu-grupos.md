# Menu em grupos e tela Ordem do menu

Pedido de 04/12/2026: rotina para mover os links do menu, com grupos, e tirar o "Acesso rápido" do Início.

## Regras combinadas
- A arrumação do menu vale para **todos os usuários**. Cada um continua vendo só as telas do seu perfil.
- Quem tem a permissão nova **Ordem do menu** (`ordem_menu`) muda a arrumação. O Administrador já tem.
- O menu fica em **grupos**, que podem ser criados, renomeados, apagados e reordenados. Os links mudam de ordem e de grupo.
- Grupos padrão (já criados, editáveis):
  - **Compras**: Lista de compra, Comprar no mercado, Separação e envio, Recebimento
  - **Estoque**: Estoque central, Validade e transferências, Conferência física, Levantamento de quebras, Crítica de perdas, Importar planograma
  - **Prevenção de perdas**: Ocorrências, Pessoas e orçamento, Síndicos, Cobrança
  - **Cadastros e configurações**: Mercadinhos, Funcionários, Aprovação de acesso, Perfis e permissões, Parâmetros, Ordem do menu, Auditoria
- **Início** fica sempre em primeiro e **Minha senha** em último, fora dos grupos.
- No menu, cada grupo tem um título; tocar no título abre ou fecha. O grupo da tela atual abre sozinho.
- Grupo sem nenhuma tela liberada para o perfil não aparece no menu.
- Tela nova do app que ainda não está em grupo nenhum aparece no grupo **Outros**, no fim.
- Só dá para apagar grupo vazio (mova os links antes). Nomes de grupo não se repetem (até 40 letras).
- **Voltar ao padrão** apaga a arrumação salva e volta aos grupos padrão.
- O **Acesso rápido** (atalhos) saiu do Início. Quem não tem nenhuma tela liberada continua vendo o aviso.

## Técnico
- Backend: `backend/app/routers/menu.py`
  - `GET /api/menu/ordem` (qualquer usuário logado) → `{"grupos": [{"nome", "caminhos": [...]}]}`; lista vazia = grupos padrão.
  - `PUT /api/menu/ordem` (permissão `ordem_menu`) com `{"grupos": [...]}`; valida nomes, links repetidos e formato.
  - `DELETE /api/menu/ordem` (permissão `ordem_menu`) volta ao padrão.
  - Coleção `menu`, documento `_id: "ordem"`; alterações vão para a auditoria (`ordem_menu_alterada`, `ordem_menu_padrao`).
- Frontend: `GRUPOS_PADRAO` e `montarGrupos` em `src/telas.js`; `src/ordemMenu.js` (lê a arrumação e avisa o menu quando salva);
  `src/componentes/Layout.jsx` (menu em grupos); `src/paginas/OrdemMenu.jsx` (tela `/ordem-menu`).

## Roteiro de teste manual
### PC
1. Entre como Administrador. O menu mostra Início, os 4 grupos fechados (o da tela atual aberto) e Minha senha.
2. Clique no título **Compras**: abre. Clique de novo: fecha.
3. Abra **Cadastros e configurações → Ordem do menu**. Os 4 grupos aparecem com todos os links.
4. Arraste **Auditoria** e solte sobre **Recebimento**: Auditoria vai para Compras, antes de Recebimento.
5. Clique **Novo grupo**, troque o nome para "Favoritos" e, em **Ocorrências**, escolha "Mover para… Favoritos".
6. Use ↑ do grupo Favoritos para subir o grupo. Clique **Salvar**: aparece "Menu salvo…" e o menu lateral muda na hora.
7. Tente apagar um grupo com links: o botão fica desativado. Crie outro grupo e apague-o.
8. Entre com outro usuário (outro perfil): o menu segue a mesma arrumação, só com as telas do perfil dele.
9. Volte como Administrador e clique **Voltar ao padrão**: os grupos padrão voltam.
10. No **Início**, confira que não existe mais o bloco "Acesso rápido".

### Celular
1. Toque ☰: os grupos aparecem com o título; toque num título para abrir e escolha uma tela (o menu fecha).
2. Abra **Ordem do menu** e use ↑ e ↓ num link. No primeiro link de um grupo, ↑ leva o link para o fim do grupo de cima.
3. Use "Mover para…" para trocar um link de grupo, toque **Salvar** e abra o ☰ para conferir.

### Perfis
1. Em **Perfis e permissões**, confira a permissão nova "Ordem do menu (grupos e ordem dos links, vale para todos)".
2. Um perfil sem ela, ao abrir `/ordem-menu`, vê "Acesso negado".
