# EstoqPrev

App web/PWA de prevenção de perdas, validade, lista de compras e estoque central para quatro mercadinhos autônomos em condomínios.

- **frontend/**: React + Vite, PWA instalável (um único código para PC e celular).
- **backend/**: FastAPI (Python 3.11+), com tudo sob `/api`.
- **Banco**: MongoDB. Fotos e vídeos ficam no próprio Mongo (GridFS, bucket `midias`).

## Como trabalhamos
- Código e evolução: Claude Code, neste repositório.
- Build e publicação: plataforma Emergent. O prompt de publicação está em `docs/prompt-emergent.md`.
- Regras do agente e dos prompts: `CLAUDE.md`.
- Cada etapa tem testes, roteiro de teste manual e o que foi assumido em `docs/`.

| Documento | Assunto |
|---|---|
| `docs/etapa-1.1.md` a `docs/etapa-1.3.md` | Base, importação do TouchPay, estoque central |
| `docs/etapa-2.1.md` a `docs/etapa-2.4.md` | Lista de compra, compras, separação, recebimento, validade |
| `docs/login-e-contas.md` | Login por e-mail, criar conta, aprovação |
| `docs/fase-3.md` | Conferência física e crítica de perdas |
| `docs/acerto-estoque.md` | Acerto de estoque do central, em lista |
| `docs/fase-4.md` | Pessoas, orçamento, cobrança (WhatsApp e Asaas), síndico |
| `docs/cameras.md` | Câmeras (SIM Next) e arrastar e soltar |
| `docs/fase-5.md` | Perfis, limpeza dos dados de teste e publicação |

## Instalação local

Pré-requisitos: Python 3.11+, Node 20+ e MongoDB 6+ (ou `docker run -d -p 27017:27017 mongo:7`).

```bash
# Backend
cd backend
pip install -r requirements.txt
cp .env.example .env      # ajuste pelo menos JWT_SECRET, ADMIN_LOGIN e ADMIN_SENHA
uvicorn app.main:app --reload --port 8000

# Frontend (outro terminal)
cd frontend
npm install
npm run dev               # abre em http://localhost:5173
```

No primeiro start, o backend cria os 4 perfis, os parâmetros padrão e o administrador do `.env` (só se ainda não houver nenhum funcionário). Para conferir se está no ar: `GET /api/saude`.

## Variáveis de ambiente

Segredos ficam **só no `.env`** (ou nas variáveis do Emergent), nunca no código nem no Git.

### Backend (`backend/.env`)
| Variável | Obrigatória | Para que serve |
|---|---|---|
| `MONGO_URL` | sim | Endereço do MongoDB |
| `DB_NAME` | sim | Nome do banco (ex.: `estoqprev`) |
| `JWT_SECRET` | sim | Chave longa e aleatória para os logins. Trocar invalida todas as sessões. |
| `JWT_EXPIRA_HORAS` | não | Duração do login (padrão 12) |
| `CORS_ORIGINS` | sim | Endereço(s) do frontend, separados por vírgula |
| `ADMIN_LOGIN`, `ADMIN_SENHA`, `ADMIN_NOME` | no 1º start | Administrador inicial (e-mail no login) |
| `MODO_TESTE` | não | `true` marca tudo que for criado com `is_test: true`. Em produção: `false`. |
| `FUSO_HORARIO` | não | Fuso das datas de validade (padrão `America/Sao_Paulo`) |
| `ASAAS_API_KEY` | para cobrar pela Asaas | Chave da conta Asaas. Sem ela, o resto da cobrança funciona e o botão do link avisa. |
| `ASAAS_URL` | não | Sandbox: `https://sandbox.asaas.com/api/v3`. Produção: `https://api.asaas.com/v3`. |
| `ASAAS_WEBHOOK_TOKEN` | com a Asaas | Texto longo que você inventa e repete na configuração do webhook da Asaas |
| `RECONHECIMENTO_FACIAL`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_REGION` | opcional | Comparação automática de rostos (AWS Rekognition, precisa de `pip install boto3`). Veja a LGPD em `docs/fase-4.md`. |

### Frontend (`frontend/.env`)
| Variável | Para que serve |
|---|---|
| `VITE_API_URL` | Endereço do backend quando ele está em outro domínio. Vazio quando o `/api` é servido no mesmo endereço do app. |

## Testes

```bash
cd backend && python -m pytest          # usa o banco estoqprev_pytest, apagado ao final
cd frontend && npm test                 # Vitest + Testing Library
cd frontend && npm run build            # confere que o build de produção sai sem erro
```

A Asaas e o reconhecimento facial são simulados nos testes automáticos.

## Dados de teste

Com `MODO_TESTE=true`, todo registro criado recebe `is_test: true`.

```bash
cd backend
python -m scripts.criar_dados_teste     # 1 funcionário de cada perfil (senha teste123) e 4 mercadinhos de teste
python -m scripts.apagar_dados_teste    # mostra quanto será apagado por coleção e pede "APAGAR"
python -m scripts.apagar_dados_teste --sim   # o mesmo, sem perguntar (para rodar no Emergent)
```

A limpeza apaga **só** o que tem `is_test: true`, em todas as coleções, inclusive fotos e vídeos de teste. Ela não mexe em parâmetros, perfis, mapeamentos de colunas nem em qualquer registro sem a marca. No fim, mostra se os dados reais ficaram intactos.

## Publicação (Emergent)

O passo a passo para o agente do Emergent está em `docs/prompt-emergent.md`. Em resumo:

1. **Backend:** `pip install -r requirements.txt` e `uvicorn app.main:app --host 0.0.0.0 --port 8000`, com as variáveis acima (`MODO_TESTE=false`).
2. **Frontend:** `npm ci && npm run build`. Publique a pasta `frontend/dist`.
3. **Mesmo endereço:** o app chama `/api` no mesmo domínio. Se o backend ficar em outro domínio, preencha `VITE_API_URL` antes do build e coloque o domínio do app em `CORS_ORIGINS`. O tempo real usa WebSocket em `/api`, então o proxy precisa repassar WebSocket.
4. **HTTPS é obrigatório** para instalar o app de verdade no celular.
5. **Asaas:** em Integrações → Webhooks, a URL `https://SEU-ENDERECO/api/asaas/webhook` com o mesmo token de `ASAAS_WEBHOOK_TOKEN` e os eventos de cobrança.
6. **Perfis:** depois do primeiro acesso, ajuste as permissões em **Perfis e permissões** (tabela sugerida em `docs/fase-5.md`).
7. **Limpeza:** ao terminar os testes, rode `python -m scripts.apagar_dados_teste`.

## App no celular e no PC (PWA)
- **Android (Chrome):** abra o endereço e toque **Instalar o app** no início (ou menu ⋮ → Instalar app).
- **iPhone (Safari):** Compartilhar → **Adicionar à Tela de Início**. O app mostra essas instruções no início.
- **PC (Chrome ou Edge):** ícone de instalar na barra de endereço.
- Sem internet, o app abre a tela, mas as informações precisam do servidor.

## Planilhas de exemplo
Em `docs/planilhas-exemplo/`, usadas nos roteiros de teste da importação.
