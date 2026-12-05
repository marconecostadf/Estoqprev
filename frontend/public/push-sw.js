/* Notificações push do EstoqPrev (05/12/2026). Carregado pelo service worker do PWA (workbox importScripts). */
self.addEventListener('push', (evento) => {
  let dados = {}
  try { dados = evento.data ? evento.data.json() : {} } catch { dados = { texto: evento.data && evento.data.text() } }
  evento.waitUntil(self.registration.showNotification(dados.titulo || 'EstoqPrev', {
    body: dados.texto || '', icon: '/icone-192.png', badge: '/icone-192.png', data: { link: dados.link || '/' },
  }))
})

self.addEventListener('notificationclick', (evento) => {
  evento.notification.close()
  const link = (evento.notification.data && evento.notification.data.link) || '/'
  evento.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((janelas) => {
    for (const j of janelas) { if ('focus' in j) { j.navigate(link); return j.focus() } }
    return self.clients.openWindow(link)
  }))
})
