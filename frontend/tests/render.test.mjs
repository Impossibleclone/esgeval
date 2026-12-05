// Render smoke test: every screen must mount without throwing.
//
// A missing import or a bad hook call only shows up when the component
// actually renders — in the browser that is a blank white page. This test
// renders each screen server-side (React's renderToString) so such a crash
// fails here instead.
//
//   cd frontend && npm test

import assert from 'node:assert/strict';
import { createElement } from 'react';
import { renderToString } from 'react-dom/server';
import { MemoryRouter } from 'react-router-dom';
import test, { after, before } from 'node:test';
import { createServer } from 'vite';

let vite;

before(async () => {
  // Browser globals the modules touch at import/call time.
  globalThis.localStorage = {
    getItem: () => null,
    setItem: () => {},
    removeItem: () => {},
  };
  globalThis.window = {
    dispatchEvent: () => {},
    addEventListener: () => {},
    location: { href: 'http://localhost/', origin: 'http://localhost' },
  };
  globalThis.document = { createElement: () => ({ style: {} }) };

  vite = await createServer({
    server: { middlewareMode: true },
    appType: 'custom',
    logLevel: 'silent',
  });
});

after(async () => {
  await vite?.close();
});

const SCREENS = [
  '/src/pages/LoginPage.jsx',
  '/src/pages/HomePage.jsx',
  '/src/pages/UploadPage.jsx',
  '/src/pages/FormsPage.jsx',
  '/src/pages/AuditPage.jsx',
  '/src/pages/SubmissionsPage.jsx',
  '/src/pages/UsersRolesPage.jsx',
  '/src/pages/KpiRegistryPage.jsx',
  '/src/pages/SystemStatusPage.jsx',
  '/src/pages/PublicHistoryPage.jsx',
  '/src/pages/ComparisonPage.jsx',
  '/src/pages/VerifyPage.jsx',
  '/src/pages/ReceiptPage.jsx',
];

// The same screen behaves differently per role, and a crash can hide in a
// branch only an auditor (or admin) ever reaches. Every screen is therefore
// rendered in each role, not just signed out.
const IDENTITIES = [
  ['signed out', null],
  [
    'auditor',
    {
      wallet: '0x98d825e579045686f2c2238a515c4919a0035b7e',
      username: null,
      authType: 'wallet',
      role: 'auditor',
      isAuditor: true,
      isAdmin: false,
      canSign: true,
    },
  ],
  [
    'admin',
    {
      wallet: '0xebcabe332dc20c87748d5adcbfd9a099770a3cce',
      username: null,
      authType: 'wallet',
      role: 'admin',
      isAuditor: true,
      isAdmin: true,
      canSign: true,
    },
  ],
  [
    'password participant',
    {
      wallet: null,
      username: 'alice',
      authType: 'password',
      role: 'participant',
      isAuditor: false,
      isAdmin: false,
      canSign: false,
    },
  ],
];

for (const screen of SCREENS) {
  for (const [label, user] of IDENTITIES) {
    test(`${screen} renders as ${label}`, async () => {
      const mod = await vite.ssrLoadModule(screen);
      const Component = mod.default;
      assert.equal(typeof Component, 'function', 'screen has no default export');

      const { AuthContext } = await vite.ssrLoadModule('/src/context/authContext.js');
      const value = {
        user,
        checked: true,
        roleMeta: { label: user?.role, cls: '' },
        login: async () => {},
        loginWithPassword: async () => {},
        registerAccount: async () => {},
        logout: () => {},
      };
      const html = renderToString(
        createElement(
          AuthContext.Provider,
          { value },
          createElement(MemoryRouter, null, createElement(Component)),
        ),
      );
      // The point of the test is "it does not throw". A signed-in LoginPage
      // renders a redirect, which is empty output by design.
      assert.equal(typeof html, 'string');
    });
  }
}

test('the login page does not advertise role assignment copy', async () => {
  const { default: LoginPage } = await vite.ssrLoadModule('/src/pages/LoginPage.jsx');
  const { AuthContext } = await vite.ssrLoadModule('/src/context/authContext.js');
  const value = {
    user: null,
    checked: true,
    roleMeta: null,
    login: async () => {},
    loginWithPassword: async () => {},
    registerAccount: async () => {},
    logout: () => {},
  };
  const html = renderToString(
    createElement(
      AuthContext.Provider,
      { value },
      createElement(MemoryRouter, null, createElement(LoginPage)),
    ),
  );

  assert.ok(html.includes('Sign in to the workspace'), 'login page did not render');
  assert.ok(!html.includes('assigns your role'), 'removed role copy is still rendered');
});

test('the report ingestion page no longer shows the 5-phase pipeline', async () => {
  const { default: UploadPage } = await vite.ssrLoadModule('/src/pages/UploadPage.jsx');
  const { AuthContext } = await vite.ssrLoadModule('/src/context/authContext.js');
  const value = {
    user: null,
    checked: true,
    roleMeta: null,
    login: async () => {},
    loginWithPassword: async () => {},
    registerAccount: async () => {},
    logout: () => {},
  };
  const html = renderToString(
    createElement(
      AuthContext.Provider,
      { value },
      createElement(MemoryRouter, null, createElement(UploadPage)),
    ),
  );

  assert.ok(html.includes('Upload Sustainability Report'), 'upload page did not render');
  assert.ok(!html.includes('5-phase pipeline'), 'the removed pipeline panel is still rendered');
  assert.ok(!html.includes('pipeline phases'), 'removed pipeline status copy is still rendered');
});

test('the public ledger keeps the workspace sidebar when signed in', async () => {
  const { default: LedgerLayout } = await vite.ssrLoadModule('/src/layouts/LedgerLayout.jsx');
  const { AuthContext } = await vite.ssrLoadModule('/src/context/authContext.js');
  const base = {
    checked: true,
    roleMeta: { label: 'Auditor', cls: '' },
    login: async () => {},
    loginWithPassword: async () => {},
    registerAccount: async () => {},
    logout: () => {},
  };
  const renderWith = (user) =>
    renderToString(
      createElement(
        AuthContext.Provider,
        { value: { ...base, user } },
        createElement(MemoryRouter, null, createElement(LedgerLayout)),
      ),
    );

  const signedOut = renderWith(null);
  assert.ok(signedOut.includes('Regulator tools'), 'signed-out ledger lost its public shell');
  assert.ok(!signedOut.includes('Immutable ESG Suite'), 'signed-out ledger rendered the workspace sidebar');

  const signedIn = renderWith({
    wallet: '0x98d825e579045686f2c2238a515c4919a0035b7e',
    username: null,
    authType: 'wallet',
    role: 'auditor',
    isAuditor: true,
    isAdmin: false,
    canSign: true,
  });
  assert.ok(signedIn.includes('Immutable ESG Suite'), 'signed-in ledger did not render the workspace sidebar');
  assert.ok(signedIn.includes('Public Ledger'), 'signed-in ledger did not render its navigation item');
});

test('the error boundary shows a fallback instead of a blank page', async () => {
  const { default: ErrorBoundary } = await vite.ssrLoadModule(
    '/src/components/ErrorBoundary.jsx',
  );

  // React error boundaries do not trap errors during server rendering, so the
  // fallback is exercised directly: a boundary that has caught an error.
  const boundary = new ErrorBoundary({ children: null });
  const caught = ErrorBoundary.getDerivedStateFromError(new Error('kaboom'));
  assert.equal(caught.error.message, 'kaboom');

  boundary.state = { error: new Error('kaboom') };
  const html = renderToString(boundary.render());
  assert.ok(html.includes('This screen hit an error'), 'no fallback shown');
  assert.ok(html.includes('Reload'), 'no way out offered');
});
