// Run once inside Scriptable. Secrets stay in Keychain, not in this source.
const alert = new Alert(); alert.title='Configuration Pronote';
alert.addTextField('https://serveur.tailnet.ts.net:8443');
alert.addSecureTextField('Jeton calendrier (64 caractères)');
alert.addAction('Enregistrer');alert.addCancelAction('Annuler');
if(await alert.presentAlert()===-1) return;
const url=alert.textFieldValue(0).trim().replace(/\/$/,'');
const token=alert.textFieldValue(1).trim();
if(!/^https:\/\/[a-zA-Z0-9.-]+\.ts\.net(?::\d+)?$/.test(url)||! /^[a-f0-9]{64}$/.test(token)) throw Error('URL ou jeton invalide');
const calendars=(await Calendar.forEvents()).filter(c=>c.title==='Pronote privé'&&c.allowsContentModifications&&!c.isSubscribed);
if(calendars.length!==1) throw Error('Créer exactement un calendrier modifiable nommé Pronote privé');
Keychain.set('pronote-v2',JSON.stringify({url,token,calendar:calendars[0].identifier}));
