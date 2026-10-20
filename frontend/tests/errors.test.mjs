// Frontend error-mapping tests (node:test — no extra dependencies).
//
//   cd frontend && npm test
//
// The rule under test: a raw error object must never reach the UI. MetaMask
// and ethers embed the whole JSON-RPC payload in `message`; the app must
// show one clean sentence instead.

import assert from 'node:assert/strict';
import test from 'node:test';

import { isUserRejection, toUserMessage } from '../src/lib/errors.js';

// The exact error object captured from a real "user rejected" sign-in
// (ethers 6.17.0 / MetaMask) — verbatim, including the payload dump.
const METAMASK_REJECTION = {
  reason: 'rejected',
  code: 'ACTION_REJECTED',
  info: {
    error: {
      code: 4001,
      data: {
        cause: 'rejectedAllApprovals',
        message: 'ethers-user-denied: User rejected the request.',
      },
      payload: {
        id: 5,
        jsonrpc: '2.0',
        method: 'personal_sign',
        params: [
          '0x4553472045766c20280942041757468563fe7469696f6ea4e6f6ee3653a203238313563313303630339653439383863',
          '0x98d825e579045686f2c2238a515c4919a0035b7e',
        ],
      },
    },
    message: 'ethers-user-denied: User rejected the request.',
  },
  message:
    'user rejected action (action="signMessage", reason="rejected", info={ "error": { "code": 4001, "data": { "cause": "rejectedAllApprovals", "message": "ethers-user-denied: User rejected the request." }, "payload": { "id": 5, "jsonrpc": "2.0", "method": "personal_sign", "params": [ "0x4553472045766c20280942041757468563fe7469696f6ea4e6f6ee3653a20323831356331330363033965343 9383863", "0x98d825e579045686f2c2238a515c4919a0035b7e" ] } }, code=ACTION_REJECTED, version=6.17.0)',
};

test('the MetaMask rejection dump is recognised', () => {
  assert.equal(isUserRejection(METAMASK_REJECTION), true);
});

test('the MetaMask rejection renders as one clean sentence', () => {
  const message = toUserMessage(METAMASK_REJECTION, 'Sign-in failed.');
  assert.equal(
    message,
    'You rejected the request in MetaMask — nothing was signed. Click the button again when you are ready.',
  );
  // no part of the raw dump may survive
  assert.ok(!message.includes('jsonrpc'));
  assert.ok(!message.includes('ACTION_REJECTED'));
  assert.ok(!message.includes('personal_sign'));
  assert.ok(!message.includes('0x98d825e5'));
  assert.ok(!message.includes('info='));
});

test('a server detail string is used verbatim', () => {
  const error = { response: { data: { detail: 'That username is already taken.' } } };
  assert.equal(toUserMessage(error), 'That username is already taken.');
});

test('a FastAPI 422 list becomes one readable sentence', () => {
  const error = {
    response: {
      data: { detail: [{ loc: ['body', 'count'], msg: 'Input should be a valid integer' }] },
    },
  };
  const message = toUserMessage(error);
  assert.ok(message.includes('count'));
  assert.ok(message.includes('valid integer'));
  assert.ok(!message.includes('['));
});

test('an unreachable API is reported as such', () => {
  const error = { isAxiosError: true, message: 'Network Error' };
  assert.match(toUserMessage(error), /Cannot reach the API/);
});

test('an unknown error falls back instead of leaking a dump', () => {
  const error = { message: 'Traceback (most recent call last):\n  File "x.py", line 1' };
  assert.equal(toUserMessage(error, 'Sign-in failed.'), 'Sign-in failed.');
});

test('a plain error message is kept, but only its first line', () => {
  const error = { message: 'Something specific went wrong.\nstack line 1\nstack line 2' };
  assert.equal(toUserMessage(error), 'Something specific went wrong.');
});

test('a long message is capped', () => {
  const message = toUserMessage({ message: 'x'.repeat(1000) });
  assert.ok(message.length <= 220);
  assert.ok(message.endsWith('…'));
});

test('no error still returns the fallback', () => {
  assert.equal(toUserMessage(null, 'Sign-in failed.'), 'Sign-in failed.');
});
