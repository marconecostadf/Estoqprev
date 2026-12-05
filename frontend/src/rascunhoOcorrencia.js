// Ocorrência "volta como estava" (pedido do Marcone, 05/12/2026).
// Ao sair da tela de Ocorrências no meio do registro (para outra tela, fechando o app ou trocando de aplicativo no
// celular), ao voltar o operador cai no mesmo ponto:
// - onde estava: na Nova ocorrência (passo 1) ou numa ocorrência em andamento (passos 2 e 3, que já ficam no servidor);
// - o rascunho do passo 1 (hora, observação e as fotos e vídeos escolhidos), que ainda não foi enviado.
// Texto vai no localStorage; os arquivos vão no IndexedDB do navegador (sem IndexedDB, ficam só na memória).
// Tudo é por usuário. Tocar em "← Agenda e ocorrências" esquece onde estava (o rascunho do passo 1 continua);
// o rascunho some ao criar a ocorrência ou ao tocar em "Limpar rascunho".

const chave = (uid) => `estoqprev_ocorrencia_${uid || 'anonimo'}`
const memoria = new Map()

function ler(uid) {
  try { return JSON.parse(localStorage.getItem(chave(uid))) || {} } catch { return {} }
}
function gravar(uid, dados) {
  try { localStorage.setItem(chave(uid), JSON.stringify(dados)) } catch { /* sem espaço: segue sem guardar */ }
}

export function ondeEstava(uid) {
  const d = ler(uid)
  return d.onde ? { onde: d.onde, id: d.id || null } : null
}
export function marcarOnde(uid, onde, id = null) { gravar(uid, { ...ler(uid), onde, id }) }
export function esquecerOnde(uid) { const d = ler(uid); delete d.onde; delete d.id; gravar(uid, d) }

export function lerTexto(uid) {
  const d = ler(uid)
  return d.rascunho || null
}
export function gravarTexto(uid, rascunho) { gravar(uid, { ...ler(uid), rascunho }) }

// ---------- arquivos (IndexedDB) ----------
function abrir() {
  return new Promise((ok, falha) => {
    if (typeof indexedDB === 'undefined') return falha(new Error('sem IndexedDB'))
    const r = indexedDB.open('estoqprev', 1)
    r.onupgradeneeded = () => r.result.createObjectStore('rascunhos')
    r.onsuccess = () => ok(r.result)
    r.onerror = () => falha(r.error)
  })
}
async function noBanco(modo, fazer) {
  const db = await abrir()
  return new Promise((ok, falha) => {
    const t = db.transaction('rascunhos', modo)
    const r = fazer(t.objectStore('rascunhos'))
    t.oncomplete = () => { db.close(); ok(r?.result) }
    t.onerror = () => { db.close(); falha(t.error) }
  })
}

export async function gravarArquivos(uid, arquivos) {
  memoria.set(chave(uid), arquivos)
  try { await noBanco('readwrite', (s) => (arquivos.length ? s.put(arquivos, chave(uid)) : s.delete(chave(uid)))) } catch { /* fica na memória */ }
}
export async function lerArquivos(uid) {
  try {
    const r = await noBanco('readonly', (s) => s.get(chave(uid)))
    if (Array.isArray(r)) return r
  } catch { /* sem IndexedDB */ }
  return memoria.get(chave(uid)) || []
}

export async function limparRascunho(uid) {
  const d = ler(uid); delete d.rascunho; gravar(uid, d)
  await gravarArquivos(uid, [])
}

export function esquecerTudo() { memoria.clear() } // testes
