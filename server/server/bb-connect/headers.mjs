// Preload for the bb CLI on a BB Connect machine (friction bb-cli-not-connected-on-server).
// bb 0.50.1 reads serverUrl from the machine's config.json but never sends its serverHeaders,
// so every call through the BB Connect gate gets 401. This adds those headers to fetch calls
// that go to the server URL, and to nothing else. The credential stays in this process.
import { readFileSync } from "node:fs";
const cfg = JSON.parse(readFileSync(process.env.BB_CONNECT_CONFIG, "utf8"));
const origin = new URL(cfg.serverUrl).origin;
const extra = cfg.serverHeaders ?? {};
const realFetch = globalThis.fetch;
globalThis.fetch = (input, init = {}) => {
  const url = new URL(input instanceof Request ? input.url : String(input));
  if (url.origin !== origin) return realFetch(input, init);
  const headers = new Headers(init.headers ?? (input instanceof Request ? input.headers : undefined));
  for (const [k, v] of Object.entries(extra)) headers.set(k, v);
  return realFetch(input, { ...init, headers });
};
