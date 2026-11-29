# EstoqPrev

App web/PWA de prevenção de perdas, validade, lista de compras e estoque central para quatro mercadinhos autônomos.

- **frontend/**: React + Vite, PWA instalável (um único código para PC e celular).
- **backend/**: FastAPI (Python 3.11+).
- **Banco**: MongoDB.

## Como trabalhamos
- Código e evolução: Claude Code, neste repositório.
- Build e publicação: plataforma Emergent.
- Regras do agente e prompts: veja `CLAUDE.md`.
- Entregas por etapa, com testes e roteiro de teste manual em `docs/etapa-*.md`.

> README completo (publicação no Emergent, variáveis de produção) fica para a Etapa 5.3.

## Rodar localmente

Pré-requisitos: Python 3.11+, Node 20+, MongoDB 6+ (ou `docker run -d -p 27017:27017 mongo:7`).

```bash
# Backend
cd backend
pip install -r requirements.txt
cp .env.example .env      # ajuste JWT_SECRET, ADMIN_LOGIN, ADMIN_SENHA
uvicorn app.main:app --reload --port 8000

# Frontend (outro terminal)
cd frontend
npm install
npm run dev               # abre em http://localhost:5173
```

No primeiro start, o backend cria os 4 perfis, os parâmetros padrão e o administrador definido no `.env`.

### Dados de teste
Com `MODO_TESTE=true` no `.env`, todo registro criado recebe `is_test: true`.
Para criar um funcionário de cada perfil (senha `teste123`) e 4 mercadinhos de teste:

```bash
cd backend && python -m scripts.criar_dados_teste
```

## Planilhas de exemplo
Em `docs/planilhas-exemplo/` (usadas no roteiro de teste da Etapa 1.2).

## Testes

```bash
cd backend && python -m pytest          # usa o banco estoqprev_pytest, apagado ao final
cd frontend && npm test                 # vitest + Testing Library
```

## Variáveis de ambiente
Veja `backend/.env.example` e `frontend/.env.example`. Segredos ficam só no `.env`, nunca no código.
