// One place that turns any thrown value into a short, safe, human message.
//
// Nothing raw may reach the UI. MetaMask/ethers errors embed the whole
// JSON-RPC payload in `message`, e.g.
//
//   user rejected action (action="signMessage", reason="rejected",
//   info={ "error": { "code": 4001, "data": { … "params": [ "0x4553…",
//   "0x98d8…" ] } }, code=ACTION_REJECTED, version=6.17.0)
//
// That is unreadable, wraps unpredictably and leaks internals. This module
// classifies the error and returns exactly one clean line.

const MAX_LENGTH = 220;

export const REJECTED_MESSAGE =
  'You rejected the request in MetaMask — nothing was signed. Click the button again when you are ready.';

export const NETWORK_MESSAGE =
  'Cannot reach the API. Check that the backend is running and that the API URL is correct.';

const REJECTION_PATTERN = /user rejected|rejectedAllApprovals|ACTION_REJECTED|code"?\s*:\s*4001/i;

// Shapes that are dumps rather than sentences.
const DUMP_PATTERN =
  /jsonrpc|ACTION_REJECTED|reason=|info=\{|data=\{|code=|Traceback \(most recent call last\)|\{\s*"[a-z_]+"\s*:/i;

/** EIP-1193 "user rejected request" (code 4001) in any of its wrappers. */
export function isUserRejection(error) {
  if (!error) return false;
  const code =
    error.code ?? error?.info?.error?.code ?? error?.error?.code ?? error?.cause?.code;
  if (code === 4001 || code === 'ACTION_REJECTED') return true;
  const text = `${error?.message ?? ''} ${error?.info?.error?.message ?? ''}`;
  return REJECTION_PATTERN.test(text);
}

/** True when a string is a raw dump / stack trace rather than a sentence. */
function looksLikeDump(text) {
  return DUMP_PATTERN.test(text);
}

/** Collapse to one line and cap the length. */
function clean(text) {
  const flat = String(text ?? '').replace(/\s+/g, ' ').trim();
  if (!flat) return '';
  return flat.length > MAX_LENGTH ? `${flat.slice(0, MAX_LENGTH - 1)}…` : flat;
}

/**
 * Turn any error into a message that is safe to render.
 *
 * Server `detail` strings win (they are written for humans); everything else
 * is classified, and anything that still looks like a dump is dropped in
 * favour of the caller's fallback.
 */
export function toUserMessage(error, fallback = 'Something went wrong. Please try again.') {
  if (!error) return fallback;

  // 1. FastAPI `detail` (string) — written for humans, but still sanitized.
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string' && detail.trim()) {
    const flat = clean(detail);
    return flat && !looksLikeDump(flat) ? flat : fallback;
  }
  // FastAPI 422 validation errors arrive as a list of objects.
  if (Array.isArray(detail)) {
    const parts = detail
      .map((d) => {
        if (typeof d === 'string') return clean(d);
        const field = Array.isArray(d?.loc)
          ? d.loc
              .filter((p) => p !== 'body' && p !== 'query' && p !== 'path')
              .join('.')
          : '';
        const msg = d?.msg || 'invalid value';
        return clean(field ? `${field}: ${msg}` : msg);
      })
      .filter(Boolean);
    if (parts.length) return parts.join('; ');
  }

  // 2. The user dismissed the wallet prompt.
  if (isUserRejection(error)) return REJECTED_MESSAGE;

  // 3. The API could not be reached.
  if (error?.isAxiosError && !error?.response) return NETWORK_MESSAGE;
  if (/network\s*error|failed to fetch|load failed/i.test(String(error?.message ?? ''))) {
    return NETWORK_MESSAGE;
  }

  // 4. Anything else — first line only, and never a dump.
  const message = clean(String(error?.message ?? '').split('\n')[0]);
  if (!message || looksLikeDump(message)) return fallback;
  return message;
}
