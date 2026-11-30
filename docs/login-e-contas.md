# Login por e-mail, "Esqueci a senha", "Criar minha conta" e aprovação de acesso

## O que foi feito
- **Login por e-mail.** A tela de entrada pede E-mail e Senha.
  - Quem foi cadastrado antes, só com usuário, continua entrando pelo usuário até o administrador cadastrar o e-mail.
- **A senha pode ter qualquer quantidade de caracteres.** Só não pode ficar vazia. Isso vale para o cadastro, para "Minha senha" e para "Esqueci a senha".
- **Esqueci a senha:**
  1. A pessoa informa o e-mail.
  2. O app mostra o e-mail protegido, só com dicas (ex.: `ma***********@g****.com`).
  3. Ela **digita o e-mail completo de novo** para confirmar, informa a **data de nascimento** e **cria uma senha nova** na tela. A senha antiga nunca é mostrada.
  - Depois de 5 datas erradas em 15 minutos, o app bloqueia novas tentativas por 15 minutos.
  - Cada troca e cada data errada ficam na **Auditoria**.
  - Uma conta sem data de nascimento cadastrada recebe o aviso para pedir a troca ao administrador.
- **Criar minha conta:**
  - na tela de entrada, um formulário pede nome, e-mail, data de nascimento e senha;
  - a conta fica **aguardando aprovação** e, até lá, o login responde "Sua conta está aguardando a aprovação do administrador".
- **Aprovação de acesso:**
  - é uma tela nova, com a permissão nova **"Aprovar acesso de contas novas"**;
  - para cada pedido, o administrador escolhe o **perfil** e toca **Aprovar**, ou toca **Recusar**;
  - uma conta recusada não entra.
- **Funcionários:**
  - o cadastro agora tem **E-mail**, que é usado para entrar, e **Data de nascimento**, usada no "Esqueci a senha";
  - a lista mostra "Aguardando aprovação" e "Acesso recusado".
- Se o `ADMIN_LOGIN` do `.env` for um e-mail, o administrador inicial já entra por ele.

## Testes
- **Backend:**
  - 8 testes novos:
    - cadastro e login por e-mail;
    - usuário antigo ganhando e-mail;
    - criar conta aguardando aprovação;
    - aprovar com perfil e recusar;
    - permissão da tela;
    - esqueci a senha (e-mail protegido, data errada, senha nova);
    - bloqueio depois de 5 erros;
    - conta sem data de nascimento.
  - Total: **127 passaram, 0 falharam**.
- **Frontend:**
  - 4 testes novos: esqueci a senha, data errada, criar minha conta e tela de aprovação.
  - Total: **56 passaram, 0 falharam**. O build está ok.
- **No navegador**, com o celular simulado:
  1. Criei uma conta.
  2. Tentei entrar e recebi "aguardando aprovação".
  3. Vi o e-mail protegido no "Esqueci a senha".
  4. O administrador aprovou como Comprador.
  5. A pessoa entrou.

## Roteiro de teste manual (PC + celular)
1. **No celular, criar conta:**
   1. Na tela de entrada, toque **Criar minha conta**.
   2. Preencha nome, e-mail, data de nascimento e uma senha curta (ex.: "1") e toque Criar conta. Aparece "Aguarde a aprovação".
   3. Tente entrar. Aparece "Sua conta está aguardando a aprovação do administrador".
2. **No PC, aprovar:**
   1. Como administrador, abra **Aprovação de acesso**.
   2. Escolha o perfil e toque **Aprovar**.
   3. No celular, entre de novo. Agora entra, com o menu do perfil escolhido.
3. **Esqueci a senha:**
   1. Saia e toque **Esqueci a senha**.
   2. Informe o e-mail e confira o e-mail protegido.
   3. Coloque uma data de nascimento errada. Aparece "não confere".
   4. Digite um e-mail diferente na confirmação: aparece "O e-mail digitado não confere". Depois digite o e-mail certo, a data certa e uma senha nova. Entre com a senha nova.
4. **Usuário antigo:**
   1. Em **Funcionários**, edite um funcionário antigo e cadastre o e-mail e a data de nascimento.
   2. Ele passa a entrar pelo e-mail.
5. **Auditoria:** confira "Conta criada", "Acesso aprovado" e "Senha nova criada em Esqueci a senha".

## Atenção
- No "Esqueci a senha", quem souber o e-mail e a data de nascimento de alguém consegue trocar a senha dessa pessoa. Isso foi combinado assim. O bloqueio de tentativas e a auditoria reduzem o risco.
- **No Emergent:** adicionar a permissão nova `acessos` ("Aprovar acesso de contas novas") aos perfis e planos.
