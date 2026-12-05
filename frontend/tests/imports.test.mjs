// Static guard: a React hook used in a file must be imported.
//
// A missing import (`useCallback` used but never imported) is a *runtime*
// ReferenceError — the build succeeds, the bundler treats it as a global —
// and the symptom is a blank white screen in the browser. It shipped once
// already (the Audit Dashboard), so it is checked here as well as by
// `npm run lint` (eslint/no-undef).

import assert from 'node:assert/strict';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { basename, dirname, extname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import test from 'node:test';

const SRC = resolve(dirname(fileURLToPath(import.meta.url)), '..', 'src');

function walk(dir) {
  const out = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) out.push(...walk(full));
    else if (/\.(jsx|js)$/.test(entry)) out.push(full);
  }
  return out;
}

const files = walk(SRC);

test('the source tree is not empty (guard against a broken path)', () => {
  assert.ok(files.length > 5, `only found ${files.length} files under ${SRC}`);
});

test('every React hook used in a file is imported', () => {
  const problems = [];

  for (const file of files) {
    const source = readFileSync(file, 'utf8');

    // Hooks used as calls: useState(, useEffect(, useCallback(, …
    const used = new Set();
    for (const match of source.matchAll(/(?<![\w.$])(use[A-Z][A-Za-z0-9]*)\s*\(/g)) {
      used.add(match[1]);
    }
    if (!used.size) continue;

    // Everything the file imports, plus anything it defines locally.
    const available = new Set();
    for (const match of source.matchAll(/import\s+(?:[\s\S]*?)\s+from\s+['"][^'"]+['"]/g)) {
      for (const name of match[0].matchAll(/([A-Za-z_$][\w$]*)/g)) available.add(name[1]);
    }
    for (const match of source.matchAll(/(?:function|const|let|var|class)\s+([A-Za-z_$][\w$]*)/g)) {
      available.add(match[1]);
    }

    for (const hook of used) {
      if (!available.has(hook)) problems.push(`${file}: '${hook}' is used but never imported`);
    }
  }

  assert.deepEqual(problems, [], problems.join('\n'));
});

test('no screen renders a raw error object', () => {
  const problems = [];
  for (const file of files) {
    const rel = file.slice(SRC.length + 1);
    // Screens (pages + layouts) are what users see: they must go through
    // the mapper. `lib/` inspects errors internally (never rendered), and
    // the error boundary shows the message in DEV only, on purpose.
    const isScreen = rel.startsWith('pages/') || rel.startsWith('layouts/');
    if (!isScreen) continue;

    const source = readFileSync(file, 'utf8');
    if (/(err|error)\??\.(message)\b/.test(source) && !source.includes('toUserMessage')) {
      problems.push(`${rel}: reads a raw error message`);
    }
    if (/\balert\(/.test(source)) problems.push(`${rel}: uses alert()`);
  }
  assert.deepEqual(problems, [], problems.join('\n'));
});

test('no two modules share a case-insensitive basename in one directory', () => {
  // Vite's resolver is case-insensitive on Windows. `AuthContext.jsx` next to
  // `authContext.js` made an extensionless import of `./context/AuthContext`
  // resolve to the wrong file there, while Linux resolved it correctly. This
  // guard fails on Linux CI before the bug can reach a Windows machine.
  const groups = new Map();
  for (const file of files) {
    const key = `${dirname(file).toLowerCase()}::${basename(file, extname(file)).toLowerCase()}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(file);
  }

  const problems = [];
  for (const group of groups.values()) {
    if (group.length > 1) {
      problems.push(group.map((file) => relative(SRC, file)).join(' vs '));
    }
  }
  assert.deepEqual(problems, [], problems.join('\n'));
});

// Note: undefined-identifier detection is left to oxlint (eslint/no-undef),
// which understands JSX and imports properly. `npm test` runs the linter too,
// so a constant that is used but never defined fails the test command.
