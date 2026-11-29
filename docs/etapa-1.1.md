# Etapa 1.1 — Estrutura, login, funcionários e perfis

## O que foi feito
- Estrutura do projeto: `backend/` (FastAPI + MongoDB), `frontend/` (React + Vite) e Git.
- PWA instalável: manifesto em pt-BR, ícones, service worker e ícone para iPhone.
- Login por funcionário (usuário + senha). Sessão de 12 horas. Usuário inativo não entra, e a sessão dele cai na hora.
- Cadastro de funcionários: nome, usuário de login, senha, perfil e ativo/inativo. Funcionário não é apagado, só inativado.
- 4 perfis: Administrador, Operador de mercadinho, Comprador e Operador do estoque central. Tela para marcar quais telas cada perfil acessa. O bloqueio vale no servidor (erro 403) e na tela ("Acesso negado"); o menu só mostra o que o perfil pode ver.
- Cadastro de mercadinhos com a marcação "Prioritário" e ativo/inativo. Só um pode ser prioritário: ao marcar um, o anterior é desmarcado (fica registrado na auditoria).
- O administrador pode criar perfis novos, além dos 4 padrão, e renomeá-los.
- Tela "Minha senha": qualquer funcionário troca a própria senha informando a atual.
- Tela de parâmetros: percentual do custo (padrão 60%), prazo de alerta de validade (30 ou 40 dias) e simulador de custo (15,99 → 9,59).
- Auditoria: login, login com falha, criação/alteração de funcionário, de mercadinho, de permissões e de parâmetros, com quem fez, quando e o "antes/depois". Tela de consulta com filtro por ação.
- `MODO_TESTE=true` no `.env` marca todo registro criado com `is_test: true`. Script que cria um funcionário de cada perfil e 4 mercadinhos de teste.

## Testes automatizados
- Backend (pytest, MongoDB real em banco separado): **45 passaram, 0 falharam**.
  - login: certo, senha errada, usuário inexistente, maiúsculas, sem token, token inválido, inativo, auditoria do login;
  - permissões: admin acessa tudo; cada um dos 3 outros perfis recebe 403 em todas as telas; liberar uma permissão abre só aquela tela; retirar bloqueia na hora; não-admin não altera permissões nem cria funcionário; perfil Administrador não pode ser alterado;
  - parâmetros: padrão, alterar e persistir, só 30/40, percentual inválido, cálculo 15,99 → 9,59, auditoria antes/depois, sem permissão não altera;
  - ajustes das respostas: só um prioritário, desmarcar prioritário, criar/renomear perfil novo, nome de perfil repetido, trocar a própria senha (senha atual errada, senha curta, sem login);
  - cadastros: senha nunca exposta, login duplicado, senha curta, troca de senha, sempre um admin ativo, 4 mercadinhos com prioritário, `is_test` em tudo.
- Frontend (Vitest + Testing Library): **19 passaram, 0 falharam**.
  - login errado mostra mensagem, login certo mostra menu, sair, sessão expirada;
  - menu do perfil sem permissão, "Acesso negado" ao abrir as 5 telas pelo endereço, perfil com uma permissão;
  - tela de perfis (Administrador travado, salvar outro perfil);
  - minha senha (troca e confirmação diferente) e criação de perfil novo;
  - parâmetros (valores padrão, exemplo R$ 9,59, só 30/40, salvar, erro de percentual).
- Teste de ponta a ponta no navegador (iPhone simulado e PC): login, menu no celular, parâmetros, comprador recebendo "Acesso negado" e service worker registrado.

## Roteiro de teste manual

### Preparação
1. Instale Python 3.11+, Node 20+ e MongoDB (ou Docker: `docker run -d -p 27017:27017 mongo:7`).
2. `cd backend` → `pip install -r requirements.txt` → `cp .env.example .env`. No `.env`, defina `JWT_SECRET` (uma frase longa), `ADMIN_LOGIN=admin`, `ADMIN_SENHA=admin123` e `MODO_TESTE=true`.
3. `python -m scripts.criar_dados_teste` (cria `teste.admin`, `teste.operador`, `teste.comprador`, `teste.central`, todos com senha `teste123`, e 4 mercadinhos de teste).
4. `uvicorn app.main:app --port 8000 --host 0.0.0.0`
5. Outro terminal: `cd frontend` → `npm install` → `npm run dev -- --host`.
6. No PC abra http://localhost:5173. No celular (mesmo Wi-Fi) abra http://IP-DO-PC:5173.

### No PC
1. Entre com `admin` e senha errada → deve aparecer "Usuário ou senha incorretos."
2. Entre com `admin` / `admin123` → aparece "Olá, Administrador" e o menu com 5 telas.
3. **Funcionários** → Novo funcionário → crie "Fulano", usuário `fulano`, senha `abc` → deve recusar (mínimo 6). Use `abc123`, perfil Comprador → salvar → aparece na lista.
4. Tente criar outro com usuário `FULANO` → deve dizer que já existe.
5. **Perfis e permissões** → os quadros do Administrador ficam travados. No Comprador, marque "Cadastro de mercadinhos" → "Salvar Comprador".
5b. Ainda em Perfis, crie um perfil "Conferente", marque "Registro de auditoria" e salve. Ele aparece como opção no cadastro de funcionários.
6. **Mercadinhos** → os 4 "Teste Mercadinho" aparecem; o 1 com etiqueta "Prioritário". Edite o 2, marque Prioritário, salve → agora só o 2 fica com a etiqueta.
7. **Parâmetros** → mude o percentual para 50 e o prazo para 40 dias → Salvar → o simulador de 15,99 mostra R$ 8,00. Tente 150 → mensagem de erro. Volte para 60 e 30.
8. **Auditoria** → aparecem os logins, o funcionário criado, a permissão alterada, o mercadinho alterado e os parâmetros (com antes/depois), cada um com nome e hora.
9. Clique em Sair.

### Permissões (PC ou celular)
10. Entre como `fulano` / `abc123` → o menu mostra só "Mercadinhos".
11. Digite na barra de endereço `/parametros` → aparece "Acesso negado".
12. Entre como `teste.operador` / `teste123` → "Ainda não há telas liberadas para o seu perfil". Faça o mesmo com `teste.central`.
13. Como `admin`, inative `fulano`. Tente entrar como `fulano` → "Funcionário inativo".
14. Como `admin`, tente inativar o próprio usuário → deve ser recusado.
14b. Entre como `teste.comprador`, abra "Minha senha", troque `teste123` por `teste456`. Saia e entre com a senha nova.

### No celular (instalação do PWA)
15. Abra o endereço, entre e toque no ☰ → o menu abre em lista; navegue pelas telas.
16. **Android (Chrome)**: menu ⋮ → "Instalar app" ou "Adicionar à tela inicial". **iPhone (Safari)**: Compartilhar → "Adicionar à Tela de Início".
    Observação: no celular, a instalação completa como app pede HTTPS. Pelo IP local (http) o atalho é criado, mas a instalação "de verdade" fica para quando estiver publicado no Emergent (Etapa 5.3).
17. Abra pelo ícone → abre sem a barra do navegador, com o nome EstoqPrev.

## Pendências e o que foi assumido
Assumido (me diga se algum estiver errado):
- O perfil Administrador tem sempre todas as permissões e não pode ser editado (evita alguém trancar o sistema).
- Sempre precisa existir pelo menos um Administrador ativo, e ninguém inativa ou troca o perfil de si mesmo.
- Senha com pelo menos 6 caracteres; usuário de login sem diferença entre maiúsculas e minúsculas; sessão de 12 horas.
- Custo pelo percentual arredondado para 2 casas, meio para cima (15,99 × 60% = 9,594 → 9,59).
- Funcionário e mercadinho não são apagados, só inativados.
- O mapeamento de colunas das planilhas (item da seção 3) entra na Etapa 1.2, junto com a importação.
- Por enquanto só existem as permissões das telas desta etapa. Cada etapa nova acrescenta as suas.

Respondido pelo Marcone (29/11): só um prioritário; operador sem vínculo com mercadinho; pode criar outros perfis; funcionário pode trocar a própria senha.

Ainda em aberto: excluir um perfil criado não existe por enquanto (diga se precisa). Repositório no GitHub a definir.
