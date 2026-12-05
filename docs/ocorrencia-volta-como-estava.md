# Ocorrência volta como estava ao sair da tela (05/12/2026)

Pedido do Marcone: se o operador sai da tela no meio do registro de uma ocorrência, ao voltar ela está como ele deixou.

- **Passo 1 (Nova ocorrência):** hora, observação e as fotos e vídeos escolhidos ficam guardados no aparelho, inclusive se o app for fechado ou o celular trocar de aplicativo. Ao voltar aparece "Voltou como você deixou" e o botão **Limpar rascunho**. Se o rascunho foi começado em outro mercadinho ou dia, aparece um aviso. O rascunho some quando a ocorrência é criada.
- **Passos 2 e 3:** já ficam salvos no servidor. Ao voltar para Ocorrências, o app abre direto na ocorrência em andamento.
- Tocar em **← Agenda e ocorrências**, concluir ou descartar a ocorrência faz o app parar de reabrir sozinho.
- Fica guardado por usuário e por aparelho (texto no localStorage, arquivos no IndexedDB do navegador). Nada muda no backend.

## Roteiro manual
1. Pegue um dia, toque em Nova ocorrência, preencha a hora, a observação e uma foto. Vá para outra tela do menu e volte em Ocorrências: está tudo lá.
2. Feche o app (ou recarregue a página) e abra de novo em Ocorrências: continua lá.
3. Avance para o passo 2, vá para outra tela e volte: abre na mesma ocorrência.
4. Toque em ← Agenda e ocorrências, saia e volte: fica na agenda.
