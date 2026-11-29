# estoqprev — instruções para o Claude Code

## Projeto
Sistema de estoque (nome do repositório: `estoqprev`). Desenvolvimento com Claude Code; build e publicação feitos na plataforma Emergent.

## Fluxo de trabalho
- Desenvolvimento acontece neste repositório.
- Build e publicação são feitos no Emergent. Prompts para o agente do Emergent são montados a partir do que foi feito aqui.
- Antes de qualquer mudança grande, descreva o plano curto e espere aprovação.
- Commits pequenos, com mensagem clara em português.

## Regras para prompts do Emergent
- Todo prompt para o Emergent termina com o comando que apaga todos os dados criados para teste durante a implementação.
- Todo prompt inclui a instrução de adicionar as rotinas/funções novas aos perfis de acesso e aos planos.
- Quando o usuário escrever "implementado", o prompt anterior já foi aplicado. Tudo o que vier depois vai num prompt novo, sem repetir o que já foi implementado.

## Stack (preencher)
- Front-end: _a definir_
- Back-end: _a definir_
- Banco de dados: _a definir_
- Comandos de build/teste: _a definir_

## Convenções
- Não commitar segredos (`.env`, chaves, tokens).
- Dados de teste devem ser identificáveis para poderem ser apagados depois.
