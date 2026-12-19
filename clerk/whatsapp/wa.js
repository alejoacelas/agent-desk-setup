// Read-only WhatsApp archive: Baileys as a linked device of Alejo's account.
//   node wa.js link     print a QR code to scan, then save the session (run by ./link)
//   node wa.js receive  connect for a minute, append new messages, disconnect (run by the timer)
// Messages go, one JSON line each, to ~/.local/share/whatsapp-archive/messages-YYYY-MM.jsonl.
// Nothing here sends: the socket is never asked to send a message, mark read or show presence.
const fs = require('fs'), path = require('path'), os = require('os'), { execFileSync } = require('child_process');
const { default: makeWASocket, useMultiFileAuthState, DisconnectReason, Browsers, fetchLatestWaWebVersion } = require('baileys');
const pino = require('pino');

const mode = process.argv[2];
const AUTH = path.join(os.homedir(), '.local/share/whatsapp-cli');
const OUT = path.join(os.homedir(), '.local/share/whatsapp-archive');
fs.mkdirSync(AUTH, { recursive: true, mode: 0o700 });
fs.mkdirSync(OUT, { recursive: true });

function append(kind, items) {
  if (!items.length) return;
  const f = path.join(OUT, `messages-${new Date().toISOString().slice(0, 7)}.jsonl`);
  fs.appendFileSync(f, items.map(m => JSON.stringify({ kind, received: new Date().toISOString(), ...m })).join('\n') + '\n');
}

let retries = 0;
async function start() {
  const { state, saveCreds } = await useMultiFileAuthState(AUTH);
  if (mode === 'receive' && !state.creds.me) {  // QR-linked devices keep registered: false
    console.error('whatsapp-receive: not linked; run ~/work/clerk/whatsapp/link');
    process.exit(0);
  }
  // WhatsApp refuses logins from an outdated web version with reason 405, and Baileys' built-in
  // version ages within weeks (it did on 1 Dec 2026), so ask web.whatsapp.com for the current one.
  const { version } = await fetchLatestWaWebVersion({}).catch(() => ({}));
  const sock = makeWASocket({
    ...(version ? { version } : {}), auth: state, logger: pino({ level: 'warn' }), printQRInTerminal: false,
    browser: Browsers.ubuntu('agent-server (read only)'), syncFullHistory: true,
    markOnlineOnConnect: false,
  });
  sock.ev.on('creds.update', saveCreds);
  sock.ev.on('messages.upsert', ({ messages, type }) => append('message', messages.map(m => ({ type, ...m }))));
  sock.ev.on('messaging-history.set', ({ messages, chats, contacts }) => {
    append('history', messages);
    append('chat', chats || []);
    append('contact', contacts || []);
  });
  sock.ev.on('connection.update', ({ connection, lastDisconnect, qr }) => {
    if (qr) {
      if (mode !== 'link') { console.error('whatsapp-receive: session asks for a new link; run ./link'); process.exit(1); }
      execFileSync('node', [path.join(__dirname, '../signal/qr.js'), qr], { stdio: 'inherit' });
      console.log('Scan in WhatsApp > Settings > Linked devices > Link a device (codes refresh every ~20 s).');
    }
    if (connection === 'open') {
      console.log(mode === 'link' ? 'Linked. Receiving the history WhatsApp sends to new devices for 2 minutes...' : 'connected');
      // Group names: history sync carries only some, so ask for the current subject of every group (a read-only query).
      sock.groupFetchAllParticipating()
        .then(gs => append('chat', Object.values(gs).map(g => ({ id: g.id, name: g.subject }))))
        .catch(e => console.error(`whatsapp: group names not fetched: ${e.message}`));
      setTimeout(() => { sock.end(undefined); process.exit(0); }, mode === 'link' ? 120000 : 60000);
    }
    if (connection === 'close') {
      const code = lastDisconnect?.error?.output?.statusCode;
      if (code === DisconnectReason.loggedOut) { console.error('whatsapp: logged out (unlinked from the phone)'); process.exit(1); }
      // A refused login (405 outdated version, 403 forbidden, ...) repeats on every retry: say why and stop,
      // rather than reconnect silently until the timer's timeout kills the run.
      if (code && code !== DisconnectReason.restartRequired && ++retries > 3) {
        console.error(`whatsapp: connection refused ${retries} times, last reason ${code} ${JSON.stringify(lastDisconnect?.error?.data || {})}`);
        process.exit(1);
      }
      start();  // WhatsApp closes the first connection after linking, and on restartRequired
    }
  });
}

if (!['link', 'receive'].includes(mode)) { console.error('usage: node wa.js link|receive'); process.exit(2); }
start();
