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
];

for (const screen of SCREENS) {
  test(`${screen} renders without throwing`, async () => {
    const mod = await vite.ssrLoadModule(screen);
    const Component = mod.default;
    assert.equal(typeof Component, 'function', 'screen has no default export');

    const { AuthProvider } = await vite.ssrLoadModule('/src/context/AuthContext.jsx');
    const html = renderToString(
      createElement(
        AuthProvider,
        null,
        createElement(MemoryRouter, null, createElement(Component)),
      ),
    );
    assert.ok(html.length > 0, 'rendered empty output');
  });
}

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
