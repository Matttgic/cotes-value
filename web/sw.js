// Désactive l’ancien worker de notifications sur les navigateurs qui l’avaient installé.
self.addEventListener('install', event => event.waitUntil(self.skipWaiting()));
self.addEventListener('activate', event => event.waitUntil((async () => {
  try {
    const abonnement = await self.registration.pushManager?.getSubscription();
    if (abonnement) await abonnement.unsubscribe();
    for (const notification of await self.registration.getNotifications()) notification.close();
  } finally {
    await self.registration.unregister();
  }
})()));
