# Câmeras (Intelbras SIM Next): ícone no início e arrastar e soltar

> **Atualização 03/12/2026:** o cartão Câmeras saiu do Início e o campo "Endereço das câmeras" saiu dos Parâmetros (não há integração com o SIM Next). As ocorrências agora começam pela agenda da pesquisa: veja `pesquisa-cameras.md`.

Pedido do Marcone em 30/11/2026: abrir as câmeras de dentro do app, alternar com ele e salvar foto e vídeo arrastando.

## O que dá e o que não dá
- O **SIM Next** é um programa instalado no PC (e um app de celular), não um site. Por isso ele **não abre dentro** de uma janela do EstoqPrev.
- O que foi feito é o mais perto disso: um atalho no início e uma área de arrastar e soltar para o que você exporta do SIM Next.

## O que foi feito
- **Ícone "Câmeras" no início** (para quem tem "Pessoas e orçamento" ou "Cobrança"):
  - **Sem endereço configurado** (o caso de hoje): explica o caminho: abra o SIM Next, exporte a foto ou o vídeo e arraste para o cadastro da pessoa.
  - **Com endereço** (se um dia você acessar as câmeras pelo navegador): o botão **Abrir câmeras** abre esse endereço numa janela separada, e você alterna entre as duas.
  - **Cadastrar pessoa** leva direto para "Nova pessoa".
- **Parâmetros:** novo campo opcional "Endereço das câmeras pela web". Só aceita endereço que começa com http:// ou https://.
- **Arrastar e soltar** no cadastro da pessoa:
  - **Foto** na "Nova pessoa" e "Trocar a foto" no cadastro.
  - **Vídeo do momento** (até 50 MB), só no PC.
  - Também dá para clicar na área e escolher o arquivo. No celular, a área abre a câmera ou a galeria.
  - Arquivo do tipo errado (ex.: um PDF no lugar da foto) é recusado com aviso.

## Testes
- Backend: 156 passando (1 novo: endereço das câmeras nos Parâmetros e no início).
- Frontend: 76 passando (2 novos: área de arrastar e soltar; ícone Câmeras com e sem endereço).
- No navegador (PC): soltei a foto na "Nova pessoa", a comparação apareceu e a pessoa foi cadastrada; soltei um vídeo no cadastro e apareceu "Vídeo enviado.". Com endereço nos Parâmetros, "Abrir câmeras" abriu uma janela separada. No celular não há rolagem lateral.

## Roteiro de teste manual
1. **No PC:** abra o SIM Next e exporte uma foto e um vídeo de um trecho da gravação.
2. **No EstoqPrev, Início → Câmeras → Cadastrar pessoa:** arraste a foto do explorador de arquivos para a área tracejada. Confira a comparação e cadastre.
3. **No cadastro da pessoa:** arraste o vídeo para "Vídeo do momento". Deve aparecer "Vídeo enviado." e o player.
4. **Arraste um arquivo que não é imagem** para a área da foto: deve aparecer "Este arquivo não é uma imagem."
5. **No celular:** toque na área da foto. Deve abrir a câmera ou a galeria. O campo de vídeo não aparece.
6. **Opcional:** em Parâmetros, coloque um endereço https:// e salve. No Início, "Abrir câmeras" abre uma janela separada.

## O que foi assumido
- O endereço das câmeras é um só para todos os mercadinhos.
- O ícone aparece para quem tem "Pessoas e orçamento" ou "Cobrança". "Cadastrar pessoa" aparece só para quem tem "Pessoas e orçamento".
