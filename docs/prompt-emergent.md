# Prompt para o Emergent: publicar o EstoqPrev

> Copie o texto abaixo para o agente do Emergent. Se partes já foram aplicadas no Emergent, diga "implementado" e eu monto um prompt só com o que falta.

---

Publique o app EstoqPrev do repositório GitHub `marconecostadf/Estoqprev` (use a branch indicada pelo Marcone, com todas as fases até a Fase 5). Não reescreva o código: ele já está pronto e testado. Siga o `README.md` do repositório.

**1. Banco de dados**
- Use um MongoDB 6 ou mais novo. O app cria sozinho os índices, os 4 perfis e os parâmetros no primeiro start.

**2. Backend (pasta `backend/`, FastAPI, Python 3.11+)**
- Instale com `pip install -r requirements.txt` (inclui o OpenCV do reconhecimento de rostos; os modelos já estão em `backend/modelos/`, não baixe nada).
- Rode com `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- Configure estas variáveis de ambiente como segredos (nunca no código):
  - `MONGO_URL`, `DB_NAME=estoqprev`
  - `JWT_SECRET` (gere um texto aleatório longo), `JWT_EXPIRA_HORAS=12`
  - `CORS_ORIGINS` = o endereço público do app
  - `ADMIN_LOGIN` (e-mail do administrador), `ADMIN_SENHA`, `ADMIN_NOME`
  - `MODO_TESTE=true` enquanto estiver testando; `false` quando for para uso real
  - `FUSO_HORARIO=America/Sao_Paulo`
  - `ASAAS_API_KEY`, `ASAAS_URL=https://sandbox.asaas.com/api/v3`, `ASAAS_WEBHOOK_TOKEN` (o Marcone informa a chave)
- Confira que `GET /api/saude` responde.

**3. Frontend (pasta `frontend/`, React + Vite, PWA)**
- Rode `npm ci` e `npm run build`, e publique a pasta `frontend/dist`.
- Sirva o app e o backend no **mesmo domínio**, com `/api` encaminhado ao backend, inclusive WebSocket (o app usa tempo real em `/api`).
- Se não for possível usar o mesmo domínio, defina `VITE_API_URL` com o endereço do backend antes do build.
- O endereço precisa ser **HTTPS** para o app instalar no celular.

**4. Testes antes de liberar**
- Rode `cd backend && python -m pytest` e `cd frontend && npm test`. Todos devem passar.

**5. Asaas (webhook)**
- Informe ao Marcone a URL do webhook: `https://<endereço publicado>/api/asaas/webhook`. Ele cadastra essa URL na Asaas, com o mesmo token de `ASAAS_WEBHOOK_TOKEN`.

**6. Perfis de acesso e planos**
- Adicione aos perfis de acesso e aos planos todas as 21 funções do app: `funcionarios`, `acessos`, `perfis`, `mercadinhos`, `parametros`, `auditoria`, `importacao`, `planograma`, `estoque_central`, `lista_compra`, `compras`, `separacao`, `recebimento`, `validade`, `conferencia`, `acerto_estoque`, `critica_perdas`, `pessoas`, `cobranca`, `ocorrencias`, `sindicos`.
- O perfil Administrador já tem todas. Os outros perfis são ajustados pelo Marcone na tela **Perfis e permissões** (sugestão em `docs/fase-5.md`).

**7. Ao terminar os testes, apague todos os dados criados para teste**
- Troque `MODO_TESTE` para `false` e reinicie o backend.
- A saída do comando deve terminar com "Dados de teste restantes: 0. Dados reais intactos: sim."
- Rode, na pasta `backend`:

```bash
python -m scripts.apagar_dados_teste --sim
```
