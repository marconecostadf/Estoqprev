# Fase 5: perfis, limpeza dos dados de teste e publicação (5.1 a 5.3)

## 5.1: Perfis e permissões

> **06/12/2026:** os perfis **Comprador** e **Operador do estoque central** deixaram de existir. Ficam o Administrador, o Operador de mercadinho e os perfis que o administrador criar. Ao iniciar, o backend apaga os dois perfis e passa quem estava neles para Operador de mercadinho. As colunas deles na tabela abaixo ficam só como histórico.

- **Administrador:** recebe sempre todas as permissões, inclusive as que forem criadas depois. Não dá para tirar.
- **Os outros 3 perfis** (Operador de mercadinho, Comprador e Operador do estoque central) começam **sem nenhuma permissão**. Quem libera é o administrador, na tela **Perfis e permissões**.
- **Funções que existem hoje:** 18. Todas aparecem na tela de perfis.
- **Planos:** o app não tem planos de assinatura. Se "planos" for uma configuração do Emergent, as 18 chaves abaixo são as que precisam entrar lá.

### Tabela para revisar
✔ = sugestão para liberar. Nada disso está aplicado: depois que você confirmar, é só marcar na tela Perfis e permissões (ou eu deixo como padrão para instalações novas).

| Função (chave) | Administrador | Operador de mercadinho | Comprador | Operador do estoque central |
|---|:-:|:-:|:-:|:-:|
| Cadastro de funcionários (`funcionarios`) | ✔ sempre | | | |
| Aprovar acesso de contas novas (`acessos`) | ✔ sempre | | | |
| Perfis e permissões (`perfis`) | ✔ sempre | | | |
| Cadastro de mercadinhos (`mercadinhos`) | ✔ sempre | | | |
| Parâmetros (`parametros`) | ✔ sempre | | | |
| Registro de auditoria (`auditoria`) | ✔ sempre | | | |
| Importação de planilhas do TouchPay (`importacao`) | ✔ sempre | | | ✔ |
| Importar planograma: lista do mercadinho e estoque central (`planograma`) | ✔ sempre | | | ✔ |
| Estoque central (`estoque_central`) | ✔ sempre | | | ✔ |
| Lista de compra: gerar e consultar (`lista_compra`) | ✔ sempre | | ✔ | ✔ |
| Comprar no mercado (`compras`) | ✔ sempre | | ✔ | |
| Separação e envio do central (`separacao`) | ✔ sempre | | | ✔ |
| Recebimento no mercadinho (`recebimento`) | ✔ sempre | ✔ | | |
| Validade e transferências (`validade`) | ✔ sempre | ✔ | | ✔ |
| Conferência física e trocas (`conferencia`) | ✔ sempre | ✔ | | ✔ |
| Crítica de quebra e divergência (`critica_perdas`) | ✔ sempre | | | |
| Pessoas e orçamento (`pessoas`) | ✔ sempre | ✔ | | |
| Cobrança e pagamentos pendentes (`cobranca`) | ✔ sempre | ✔ | | |

Por que essa sugestão:
- **Operador de mercadinho:** vai ao mercadinho, recebe a mercadoria, confere validade e estoque, e cadastra e cobra quem levou sem pagar.
- **Comprador:** gera a lista e compra no mercado.
- **Operador do estoque central:** importa as planilhas, cuida do central, separa e envia, transfere validade e faz a conferência do central.
- A **Crítica de perdas** e a configuração ficam só com o administrador.

## 5.2: Limpeza dos dados de teste

- **Comando:** `cd backend && python -m scripts.apagar_dados_teste`
- **O que apaga:** só o que tem `is_test: true`, em todas as coleções, inclusive fotos e vídeos de teste e os pedaços deles no GridFS.
- **O que nunca apaga:** parâmetros, perfis, mapeamentos de colunas e qualquer registro sem a marca.
- **Antes de apagar:** mostra quantos registros de cada coleção serão apagados e quantos ficam, e pede para digitar **APAGAR**. Com `--sim`, confirma direto, para o agente do Emergent rodar sem ninguém digitar.
- **Depois de apagar:** conta de novo e diz se ficou algum dado de teste e se os dados reais continuam iguais.

### Resultado da execução (banco de exemplo com 1 administrador real, 1 mercadinho real e os dados de `criar_dados_teste`)
```
Coleção                     Teste (apagar)   Reais (ficam)
funcionarios                             4               1
mercadinhos                              4               1

Total a apagar: 8 registro(s) de teste.
Digite APAGAR para confirmar: nao
Cancelado. Nada foi apagado.

Digite APAGAR para confirmar: APAGAR
Apagados: 8 registro(s).
Dados de teste restantes: 0. Dados reais intactos: sim.
```
Depois disso, o banco ficou com o administrador real, o mercadinho real, os 4 perfis e os parâmetros.

## 5.3: Preparação para publicação

- **README:** reescrito com instalação, todas as variáveis de ambiente, como rodar os testes, dados de teste, limpeza e publicação.
- **Prompt para o Emergent:** `docs/prompt-emergent.md`. Ele termina com o comando de limpeza e inclui as permissões, como pede o `CLAUDE.md`.
- **PWA:** conferido no Chromium.
  - PC e Android (Pixel 7 simulado): o navegador não aponta nenhum erro de instalação, e o manifesto está válido. Sem internet, o app abre a tela de entrar.
  - iPhone: as marcas do Safari estão presentes (app em tela cheia, nome "EstoqPrev") e o ícone da tela de início carrega.
  - **O teste no aparelho de verdade só dá para fazer depois de publicado com HTTPS.** Ele está no roteiro abaixo.

## Testes
- **Backend:**
  - 2 testes novos para a limpeza: apaga só o que é teste, preserva perfis, parâmetros e mapeamentos, apaga fotos e vídeos de teste com os pedaços, e mantém as mídias reais.
  - Também apaga o que o app criou em modo de teste.
- **Regressão completa:** backend 158 e frontend 76 passando; build ok.

## Roteiro de teste manual (depois de publicado)
1. **Perfis:** em Perfis e permissões, marque a tabela acima (ou a sua versão). Entre com um funcionário de cada perfil e confira o menu.
2. **Android:** abra o endereço no Chrome e toque **Instalar o app**. O ícone preto e dourado aparece na tela inicial e abre em tela cheia.
3. **iPhone:** no Safari, Compartilhar → **Adicionar à Tela de Início**. Abra pelo ícone e confira a tela cheia.
4. **PC:** no Chrome ou Edge, instale pelo ícone da barra de endereço.
5. **Limpeza:** rode `python -m scripts.apagar_dados_teste`, confira a tabela, digite APAGAR e veja "Dados reais intactos: sim".

## O que foi assumido
- **Perfis:** a sugestão da tabela não foi aplicada no código. Os perfis seguem começando vazios até você confirmar.
- **Planos:** o app não tem planos; tratei como as permissões a cadastrar no Emergent.
