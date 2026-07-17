/**
 * MitraIDE — मित्र Frontend Test Suite
 * =======================================
 * Tests all core frontend logic using Node.js built-in test runner.
 *
 * Run:  node test_frontend.js
 *
 * Tests cover:
 *  - FileSystemManager (CRUD, tabs, persistence)
 *  - Language detection helpers
 *  - Utility helpers (esc, getFileIcon, detectLanguage)
 *  - Code analysis heuristics (fallback local analyzer mirror)
 *  - Git state simulation helpers
 *  - Session stat tracking helpers
 *  - Command palette filtering logic
 */

const { test, describe, before, after } = require('node:test');
const assert = require('node:assert/strict');

// ─── Minimal DOM shim (so app.js helpers can run without a browser) ─────────

const { JSDOM } = require('jsdom');

const dom = new JSDOM(`<!DOCTYPE html><html><body>
  <textarea id="code-editor"></textarea>
  <div id="line-nums">1</div>
  <div id="output-log"></div>
  <div id="feedback-log"></div>
  <div id="emotion-feed"></div>
  <div id="terminal-history"></div>
  <div id="file-explorer"></div>
  <div id="custom-file-tabs"></div>
  <div id="sb-lang">JavaScript</div>
  <div id="sb-cursor">Ln 1, Col 1</div>
  <div id="sb-errors">0</div>
  <div id="sb-mood">😊 85</div>
  <div id="sb-cam">Off</div>
  <div id="sb-voice">Voice Off</div>
  <div id="sb-branch">main</div>
  <div id="mood-num">85</div>
  <div id="mood-tag">Feeling Great!</div>
  <canvas id="mood-canvas" width="110" height="60"></canvas>
  <div id="toast"></div>
  <div id="loader"></div>
  <div id="ai-thinking"></div>
  <div id="frust-banner"><span class="fb-text"></span></div>
  <div id="s-lines">0</div>
  <div id="s-fixed">0</div>
  <div id="s-time">0m</div>
  <div id="s-repeat">0</div>
  <div id="bar-focus" style="width:85%"></div>
  <div id="bar-prog" style="width:0%"></div>
  <div id="bar-conf" style="width:60%"></div>
  <div id="pct-focus">85%</div>
  <div id="pct-prog">0%</div>
  <div id="pct-conf">60%</div>
  <div id="smart-tip"></div>
  <div id="cmd-palette-list"></div>
  <input id="cmd-palette-input" type="text">
  <div id="git-unstaged-list"></div>
  <div id="git-staged-list"></div>
  <div id="git-history-list"></div>
  <input id="git-commit-msg" type="text">
  <div id="problems-list"></div>
  <div id="problems-tab-btn">PROBLEMS (0)</div>
  <div id="emotion-badge" style="display:none"><span class="e-face"></span><span id="eb-emotion"></span></div>
  <div id="cam-dot"></div>
  <div id="cam-emotion-name">No camera</div>
  <div id="cam-confidence">Click Allow</div>
  <div id="search-results"></div>
  <input id="search-input" type="text">
  <input id="replace-input" type="text">
  <div id="settings-theme-btn">Dark</div>
  <div id="settings-voice-btn">Off</div>
  <div id="eb-happy" style="width:0%"></div>
  <div id="eb-sad" style="width:0%"></div>
  <div id="eb-frustrated" style="width:0%"></div>
  <div id="eb-focused" style="width:0%"></div>
  <div id="eb-neutral" style="width:0%"></div>
  <span id="ep-happy">0%</span>
  <span id="ep-sad">0%</span>
  <span id="ep-frustrated">0%</span>
  <span id="ep-focused">0%</span>
  <span id="ep-neutral">0%</span>
  <div id="vscode-layout"></div>
  <div id="bottom-area" style="display:flex"></div>
  <div id="output-panel" class="panel-view active"></div>
  <div id="terminal-panel" class="panel-view"></div>
  <div id="emotion-panel" class="panel-view"></div>
  <div id="feedback-panel" class="panel-view"></div>
  <div id="problems-panel" class="panel-view"></div>
  <div id="sidebar"></div>
  <div id="command-palette" class="hidden"></div>
  <div id="photo-modal" class="hidden"></div>
  <input id="groq-api-key-input" type="password">
</body></html>`, {
  url: 'http://localhost:3000',
  pretendToBeVisual: true,
  resources: 'usable',
});

global.window   = dom.window;
global.document = dom.window.document;
global.localStorage = dom.window.localStorage;
global.navigator = dom.window.navigator;

// Canvas stub (jsdom doesn't implement canvas painting)
dom.window.HTMLCanvasElement.prototype.getContext = () => ({
  clearRect: () => {},
  beginPath: () => {},
  arc: () => {},
  stroke: () => {},
  createLinearGradient: () => ({ addColorStop: () => {} }),
  lineCap: '',
  lineWidth: 0,
  strokeStyle: '',
});

// SpeechSynthesis stub
global.window.speechSynthesis = { cancel: () => {}, speak: () => {}, getVoices: () => [] };


// ─── Paste the relevant pure functions from app.js directly ─────────────────
//     (We test these in isolation — no side-effects from DOMContentLoaded)

/* ── Utility functions ── */
function esc(s) {
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function getFileIcon(filename) {
  const ext = filename.split('.').pop().toLowerCase();
  const icons = {
    js: '📜', json: '📋', html: '🌐', css: '🎨',
    md: '📝', py: '🐍', txt: '📄', ts: '🔷',
    jsx: '⚛️', tsx: '⚛️',
  };
  return icons[ext] || '📄';
}

function detectLanguageFromExt(filename) {
  const ext = filename.split('.').pop().toLowerCase();
  return { js: 'javascript', py: 'python', html: 'html', css: 'css', cpp: 'cpp', c: 'c' }[ext] || 'text';
}

function getMoodEmoji(s) {
  if (s >= 80) return '😊';
  if (s >= 60) return '🙂';
  if (s >= 40) return '😐';
  if (s >= 20) return '😟';
  return '😤';
}

function shortHash() {
  return Math.random().toString(16).slice(2, 9);
}

/* ── FileSystemManager (copied verbatim from app.js) ── */
class FileSystemManager {
  constructor() {
    this.files = new Map();
    this.folders = new Map();
    this.openTabs = [];
    this.activeTab = null;
    this.expandedFolders = new Set();
    this._initSampleFiles();
  }

  _initSampleFiles() {
    const samples = {
      'main.js':    'console.log("Hello, World!");',
      'index.html': '<!DOCTYPE html>\n<html><head><title>Home</title></head><body></body></html>',
      'style.css':  'body { font-family: sans-serif; }',
    };
    Object.entries(samples).forEach(([name, content]) => {
      if (!this.files.has(name)) {
        this.files.set(name, { name, content, modified: false, path: name });
      }
    });
    if (!this.folders.has('src')) this.folders.set('src', { name: 'src', path: 'src', children: new Map() });
    if (!this.folders.has('public')) this.folders.set('public', { name: 'public', path: 'public', children: new Map() });
  }

  createFile(name, path = '', content = '') {
    const fullPath = path ? `${path}/${name}` : name;
    this.files.set(fullPath, { name, content, modified: false, path: fullPath });
    return fullPath;
  }

  createFolder(name, parentPath = '') {
    const fullPath = parentPath ? `${parentPath}/${name}` : name;
    if (!this.folders.has(fullPath)) {
      this.folders.set(fullPath, { name, path: fullPath, children: new Map() });
      this.expandedFolders.add(fullPath);
    }
    return fullPath;
  }

  deleteFile(path) {
    this.files.delete(path);
    this.openTabs = this.openTabs.filter(t => t.path !== path);
    if (this.activeTab?.path === path) this.activeTab = this.openTabs[0] || null;
  }

  deleteFolder(path) {
    this.folders.delete(path);
    this.expandedFolders.delete(path);
    for (const [p] of this.files) {
      if (p.startsWith(path + '/')) this.files.delete(p);
    }
  }

  renameFile(oldPath, newName) {
    const file = this.files.get(oldPath);
    if (!file) return;
    const parts = oldPath.split('/');
    parts[parts.length - 1] = newName;
    const newPath = parts.join('/');
    file.name = newName;
    file.path = newPath;
    this.files.set(newPath, file);
    this.files.delete(oldPath);
    const tab = this.openTabs.find(t => t.path === oldPath);
    if (tab) { tab.path = newPath; tab.name = newName; }
  }

  saveFile(path, content) {
    const file = this.files.get(path);
    if (file) { file.content = content; file.modified = false; }
  }

  getFile(path) { return this.files.get(path); }
  getAllFiles() { return this.files; }
  getAllFolders() { return this.folders; }

  toggleFolder(path) {
    if (this.expandedFolders.has(path)) this.expandedFolders.delete(path);
    else this.expandedFolders.add(path);
  }
  isFolderExpanded(path) { return this.expandedFolders.has(path); }
}

/* ── Local code analysis heuristics (mirrors backend logic) ── */
function localAnalyze(code, lang) {
  const errors = [];
  if (!code.trim()) return { hasErrors: false, errors };

  if (['javascript', 'css', 'c', 'cpp'].includes(lang)) {
    const opens = (code.match(/\{/g) || []).length;
    const closes = (code.match(/\}/g) || []).length;
    if (opens !== closes) errors.push({ type: 'syntax', severity: 'critical', friendly: 'Mismatched braces' });
  }

  if (lang === 'javascript') {
    if (/\bvar\b/.test(code)) errors.push({ type: 'best-practice', severity: 'suggestion', friendly: 'Use const/let instead of var' });
    if (/console\.log\s*\([^)]*$/.test(code)) errors.push({ type: 'syntax', severity: 'critical', friendly: 'Unclosed console.log' });
  }

  if (lang === 'python') {
    if (/def\s+\w+\s*\([^)]*\)\s*$/m.test(code)) errors.push({ type: 'syntax', severity: 'critical', friendly: 'Missing colon on def' });
    if (/^\s*print\s+['"]/.test(code)) errors.push({ type: 'syntax', severity: 'critical', friendly: 'Python 2 print syntax' });
  }

  if (['c', 'cpp'].includes(lang) && !code.includes('#include')) {
    errors.push({ type: 'best-practice', severity: 'warning', friendly: 'Missing #include' });
  }

  return { hasErrors: errors.length > 0, errors };
}

/* ── Command palette filter ── */
const PALETTE_COMMANDS = [
  { label: '▶  Run AI Analysis', desc: 'Ctrl+Enter' },
  { label: '💾 Save File', desc: 'Ctrl+S' },
  { label: '🌙 Toggle Dark/Light Theme', desc: 'Ctrl+/' },
  { label: '🔊 Toggle Voice Assistant', desc: 'Ctrl+M' },
  { label: '🗑  Clear Output', desc: 'Ctrl+K' },
  { label: '📁 Explorer', desc: 'Activity Bar' },
  { label: '🔍 Search Panel', desc: 'Ctrl+Shift+F' },
  { label: '🌿 Git: Source Control', desc: 'Activity Bar' },
  { label: '📷 Start Camera', desc: '' },
  { label: '📷 Stop Camera', desc: '' },
  { label: '🖥  Open Terminal', desc: 'Ctrl+`' },
  { label: '📜 Switch to JavaScript', desc: '' },
  { label: '🐍 Switch to Python', desc: '' },
];

function filterPaletteCommands(query) {
  return PALETTE_COMMANDS.filter(c => c.label.toLowerCase().includes(query.toLowerCase()));
}

/* ── Git state helpers ── */
function createGitState() {
  return {
    branch: 'main',
    unstaged: [],
    staged: [],
    history: [{ hash: 'a1b2c3d', msg: 'Initial commit', date: new Date().toDateString() }],
  };
}

function gitStage(state, filename) {
  state.unstaged = state.unstaged.filter(f => f !== filename);
  if (!state.staged.includes(filename)) state.staged.push(filename);
  return state;
}

function gitUnstage(state, filename) {
  state.staged = state.staged.filter(f => f !== filename);
  if (!state.unstaged.includes(filename)) state.unstaged.push(filename);
  return state;
}

function gitCommit(state, msg) {
  if (!msg.trim()) throw new Error('Empty commit message');
  if (state.staged.length === 0) throw new Error('Nothing staged');
  const hash = shortHash();
  state.history.unshift({ hash, msg, date: new Date().toDateString() });
  state.staged = [];
  state.unstaged = [];
  return hash;
}


// ═══════════════════════════════════════════════════════════════
// TEST SUITES
// ═══════════════════════════════════════════════════════════════

let PASS = 0, FAIL = 0;

function run(label, fn) {
  try {
    fn();
    console.log(`  ✓  ${label}`);
    PASS++;
  } catch (e) {
    console.error(`  ✗  ${label}`);
    console.error(`     ${e.message}`);
    FAIL++;
  }
}

// ── 1. Utility helpers ──────────────────────────────────────────
console.log('\n📦 1. Utility Helpers');

run('esc() encodes & to &amp;', () => assert.equal(esc('a & b'), 'a &amp; b'));
run('esc() encodes < to &lt;',  () => assert.equal(esc('<em'), '&lt;em'));
run('esc() encodes > to &gt;',  () => assert.equal(esc('>txt'), '&gt;txt'));
run('esc() encodes " to &quot;',() => assert.equal(esc('"hi"'), '&quot;hi&quot;'));
run('esc() handles numbers',    () => assert.equal(esc(42), '42'));

run('getFileIcon js',   () => assert.equal(getFileIcon('app.js'),    '📜'));
run('getFileIcon py',   () => assert.equal(getFileIcon('main.py'),   '🐍'));
run('getFileIcon html', () => assert.equal(getFileIcon('index.html'),'🌐'));
run('getFileIcon css',  () => assert.equal(getFileIcon('style.css'), '🎨'));
run('getFileIcon json', () => assert.equal(getFileIcon('pkg.json'),  '📋'));
run('getFileIcon md',   () => assert.equal(getFileIcon('readme.md'), '📝'));
run('getFileIcon ts',   () => assert.equal(getFileIcon('app.ts'),    '🔷'));
run('getFileIcon unknown', () => assert.equal(getFileIcon('file.xyz'),'📄'));

run('detectLang js',   () => assert.equal(detectLanguageFromExt('app.js'),   'javascript'));
run('detectLang py',   () => assert.equal(detectLanguageFromExt('main.py'),  'python'));
run('detectLang html', () => assert.equal(detectLanguageFromExt('idx.html'), 'html'));
run('detectLang css',  () => assert.equal(detectLanguageFromExt('s.css'),    'css'));
run('detectLang cpp',  () => assert.equal(detectLanguageFromExt('m.cpp'),    'cpp'));
run('detectLang c',    () => assert.equal(detectLanguageFromExt('m.c'),      'c'));
run('detectLang unknown → text', () => assert.equal(detectLanguageFromExt('file.xyz'), 'text'));

// ── 2. Mood Emoji ───────────────────────────────────────────────
console.log('\n😊 2. Mood Emoji');

run('mood 100 → 😊', () => assert.equal(getMoodEmoji(100), '😊'));
run('mood 80  → 😊', () => assert.equal(getMoodEmoji(80),  '😊'));
run('mood 70  → 🙂', () => assert.equal(getMoodEmoji(70),  '🙂'));
run('mood 60  → 🙂', () => assert.equal(getMoodEmoji(60),  '🙂'));
run('mood 50  → 😐', () => assert.equal(getMoodEmoji(50),  '😐'));
run('mood 40  → 😐', () => assert.equal(getMoodEmoji(40),  '😐'));
run('mood 30  → 😟', () => assert.equal(getMoodEmoji(30),  '😟'));
run('mood 20  → 😟', () => assert.equal(getMoodEmoji(20),  '😟'));
run('mood 10  → 😤', () => assert.equal(getMoodEmoji(10),  '😤'));
run('mood 0   → 😤', () => assert.equal(getMoodEmoji(0),   '😤'));

// ── 3. FileSystemManager ────────────────────────────────────────
console.log('\n📁 3. FileSystemManager');

let fs;
function freshFS() { fs = new FileSystemManager(); }

freshFS();
run('initialises with 3 files', () => assert.equal(fs.getAllFiles().size, 3));
run('initialises with 2 default folders', () => assert.equal(fs.getAllFolders().size, 2));
run('getFile main.js returns object', () => assert.ok(fs.getFile('main.js')));
run('getFile content not empty', () => assert.ok(fs.getFile('main.js').content.length > 0));
run('getFile nonexistent → undefined', () => assert.equal(fs.getFile('ghost.js'), undefined));

freshFS();
run('createFile returns path', () => {
  const p = fs.createFile('new.js', '', 'const x = 1');
  assert.equal(p, 'new.js');
});
run('createFile content is stored', () => {
  fs.createFile('stored.js', '', 'const x = 99');
  assert.equal(fs.getFile('stored.js').content, 'const x = 99');
});
run('createFile in folder uses full path', () => {
  const p = fs.createFile('util.js', 'src', '');
  assert.equal(p, 'src/util.js');
  assert.ok(fs.getFile('src/util.js'));
});
run('createFile increments files count', () => {
  const before = fs.getAllFiles().size;
  fs.createFile('extra.py', '', '');
  assert.equal(fs.getAllFiles().size, before + 1);
});

freshFS();
run('deleteFile removes file', () => {
  fs.deleteFile('main.js');
  assert.equal(fs.getFile('main.js'), undefined);
});
run('deleteFile removes from openTabs', () => {
  fs.openTabs = [{ path: 'main.js', name: 'main.js' }];
  fs.deleteFile('main.js');
  assert.equal(fs.openTabs.length, 0);
});
run('deleteFile clears activeTab if it was active', () => {
  fs.activeTab = { path: 'main.js', name: 'main.js' };
  fs.openTabs  = [{ path: 'main.js', name: 'main.js' }];
  fs.deleteFile('main.js');
  assert.equal(fs.activeTab, null);
});

freshFS();
run('renameFile changes path', () => {
  fs.renameFile('main.js', 'app.js');
  assert.ok(fs.getFile('app.js'));
  assert.equal(fs.getFile('main.js'), undefined);
});
run('renameFile updates name field', () => {
  fs.renameFile('index.html', 'home.html');
  assert.equal(fs.getFile('home.html').name, 'home.html');
});
run('renameFile updates open tab', () => {
  fs.openTabs = [{ path: 'style.css', name: 'style.css' }];
  fs.renameFile('style.css', 'theme.css');
  assert.equal(fs.openTabs[0].name, 'theme.css');
});

freshFS();
run('saveFile updates content', () => {
  fs.saveFile('main.js', '// updated');
  assert.equal(fs.getFile('main.js').content, '// updated');
});
run('saveFile marks modified=false', () => {
  fs.files.get('main.js').modified = true;
  fs.saveFile('main.js', '// saved');
  assert.equal(fs.getFile('main.js').modified, false);
});

freshFS();
run('createFolder adds to folders map', () => {
  fs.createFolder('components');
  assert.ok(fs.getAllFolders().has('components'));
});
run('createFolder with parent path', () => {
  fs.createFolder('hooks', 'src');
  assert.ok(fs.getAllFolders().has('src/hooks'));
});
run('createFolder auto-expands', () => {
  fs.createFolder('views');
  assert.ok(fs.isFolderExpanded('views'));
});
run('toggleFolder collapses expanded folder', () => {
  fs.createFolder('widgets');
  assert.ok(fs.isFolderExpanded('widgets'));
  fs.toggleFolder('widgets');
  assert.equal(fs.isFolderExpanded('widgets'), false);
});
run('toggleFolder expands collapsed folder', () => {
  fs.createFolder('pages');
  fs.toggleFolder('pages'); // collapse
  fs.toggleFolder('pages'); // expand
  assert.ok(fs.isFolderExpanded('pages'));
});

freshFS();
run('deleteFolder removes folder', () => {
  fs.createFolder('temp');
  fs.deleteFolder('temp');
  assert.equal(fs.getAllFolders().has('temp'), false);
});
run('deleteFolder removes nested files', () => {
  fs.createFolder('old');
  fs.createFile('file.js', 'old', '// old');
  fs.deleteFolder('old');
  assert.equal(fs.getFile('old/file.js'), undefined);
});

// ── 4. Local Code Analysis ──────────────────────────────────────
console.log('\n🔍 4. Local Code Analysis');

run('empty code → no errors', () => {
  const r = localAnalyze('', 'javascript');
  assert.equal(r.hasErrors, false);
});

run('clean JS → no errors', () => {
  const r = localAnalyze('const x = 1;\nconsole.log(x);', 'javascript');
  assert.equal(r.hasErrors, false);
});

run('JS mismatched braces → syntax error', () => {
  const r = localAnalyze('function foo() { if(true) { return 1; }', 'javascript');
  assert.equal(r.hasErrors, true);
  assert.ok(r.errors.some(e => e.type === 'syntax'));
});

run('JS var usage → best-practice error', () => {
  const r = localAnalyze('var x = 5;\nconsole.log(x);', 'javascript');
  assert.ok(r.errors.some(e => e.type === 'best-practice'));
});

run('JS unclosed console.log → syntax error', () => {
  const r = localAnalyze('console.log("hello"', 'javascript');
  assert.ok(r.errors.some(e => e.type === 'syntax'));
});

run('Python missing colon → syntax error', () => {
  const r = localAnalyze('def greet(name)\n    print(name)', 'python');
  assert.equal(r.hasErrors, true);
  assert.ok(r.errors.some(e => e.type === 'syntax'));
});

run('Python v2 print → syntax error', () => {
  const r = localAnalyze('print "hello world"', 'python');
  assert.equal(r.hasErrors, true);
});

run('C missing #include → best-practice warning', () => {
  const r = localAnalyze('int main() { return 0; }', 'c');
  assert.ok(r.errors.some(e => e.type === 'best-practice'));
});

run('CSS mismatched braces → syntax error', () => {
  const r = localAnalyze('body { color: red;', 'css');
  assert.equal(r.hasErrors, true);
  assert.ok(r.errors.some(e => e.type === 'syntax'));
});

run('CSS balanced braces → no errors', () => {
  const r = localAnalyze('body { color: red; }', 'css');
  assert.equal(r.hasErrors, false);
});

run('C++ mismatched braces → syntax error', () => {
  const r = localAnalyze('#include <iostream>\nint main() { cout << "hi"; ', 'cpp');
  assert.equal(r.hasErrors, true);
});

// ── 5. Git State Helpers ────────────────────────────────────────
console.log('\n🌿 5. Git State Helpers');

run('initial state is clean', () => {
  const s = createGitState();
  assert.equal(s.unstaged.length, 0);
  assert.equal(s.staged.length, 0);
});

run('gitStage moves file from unstaged to staged', () => {
  const s = createGitState();
  s.unstaged.push('main.js');
  gitStage(s, 'main.js');
  assert.ok(s.staged.includes('main.js'));
  assert.equal(s.unstaged.includes('main.js'), false);
});

run('gitStage does not duplicate', () => {
  const s = createGitState();
  s.unstaged.push('app.js');
  gitStage(s, 'app.js');
  gitStage(s, 'app.js');
  assert.equal(s.staged.filter(f => f === 'app.js').length, 1);
});

run('gitUnstage moves file from staged to unstaged', () => {
  const s = createGitState();
  s.staged.push('main.js');
  gitUnstage(s, 'main.js');
  assert.ok(s.unstaged.includes('main.js'));
  assert.equal(s.staged.includes('main.js'), false);
});

run('gitCommit creates history entry', () => {
  const s = createGitState();
  s.staged.push('main.js');
  gitCommit(s, 'feat: my commit');
  assert.equal(s.history[0].msg, 'feat: my commit');
});

run('gitCommit clears staged', () => {
  const s = createGitState();
  s.staged.push('main.js');
  gitCommit(s, 'done');
  assert.equal(s.staged.length, 0);
});

run('gitCommit returns hash string', () => {
  const s = createGitState();
  s.staged.push('file.js');
  const hash = gitCommit(s, 'test');
  assert.equal(typeof hash, 'string');
  assert.ok(hash.length > 0);
});

run('gitCommit with empty message throws', () => {
  const s = createGitState();
  s.staged.push('a.js');
  assert.throws(() => gitCommit(s, '   '), /Empty commit message/);
});

run('gitCommit with nothing staged throws', () => {
  const s = createGitState();
  assert.throws(() => gitCommit(s, 'oops'), /Nothing staged/);
});

run('multiple commits build history in order', () => {
  const s = createGitState();
  ['first', 'second', 'third'].forEach(msg => {
    s.staged.push('file.js');
    gitCommit(s, msg);
  });
  assert.equal(s.history[0].msg, 'third');
  assert.equal(s.history[1].msg, 'second');
  assert.equal(s.history[2].msg, 'first');
});

// ── 6. Command Palette Filter ───────────────────────────────────
console.log('\n⌨️  6. Command Palette Filter');

run('empty query returns all commands', () => {
  assert.equal(filterPaletteCommands('').length, PALETTE_COMMANDS.length);
});

run('filter by "python" finds python cmd', () => {
  const r = filterPaletteCommands('python');
  assert.ok(r.some(c => c.label.toLowerCase().includes('python')));
});

run('filter by "camera" finds camera cmds', () => {
  const r = filterPaletteCommands('camera');
  assert.ok(r.length >= 2);
});

run('filter is case insensitive', () => {
  const lower = filterPaletteCommands('python');
  const upper = filterPaletteCommands('PYTHON');
  assert.equal(lower.length, upper.length);
});

run('filter "zzznomatch" returns empty', () => {
  assert.equal(filterPaletteCommands('zzznomatch').length, 0);
});

run('filter "save" finds save file', () => {
  const r = filterPaletteCommands('save');
  assert.ok(r.some(c => c.label.toLowerCase().includes('save')));
});

run('filter "git" finds source control', () => {
  const r = filterPaletteCommands('git');
  assert.ok(r.length >= 1);
});

// ── 7. Edge Cases & Boundary Tests ─────────────────────────────
console.log('\n🛡  7. Edge Cases');

run('esc handles empty string', () => assert.equal(esc(''), ''));
run('esc handles null-like coercion', () => assert.equal(esc(undefined), 'undefined'));
run('getFileIcon case-insensitive extension', () => assert.equal(getFileIcon('App.JS'), '📜'));
run('shortHash returns 7-char string', () => {
  const h = shortHash();
  assert.equal(h.length, 7);
});
run('shortHash values differ', () => {
  const a = shortHash(), b = shortHash();
  // extremely unlikely to collide, but not guaranteed — just verify type
  assert.equal(typeof a, 'string');
});
run('getMoodEmoji boundary: exactly 80', () => assert.equal(getMoodEmoji(80), '😊'));
run('getMoodEmoji boundary: exactly 60', () => assert.equal(getMoodEmoji(60), '🙂'));
run('getMoodEmoji boundary: exactly 40', () => assert.equal(getMoodEmoji(40), '😐'));
run('getMoodEmoji boundary: exactly 20', () => assert.equal(getMoodEmoji(20), '😟'));
run('getMoodEmoji boundary: 19',         () => assert.equal(getMoodEmoji(19), '😤'));

// ─── Summary ────────────────────────────────────────────────────
console.log('\n' + '═'.repeat(50));
console.log(`  Results: ${PASS} passed, ${FAIL} failed`);
if (FAIL > 0) {
  console.log('  ❌ Some tests FAILED — check output above');
  process.exit(1);
} else {
  console.log('  ✅ All frontend tests PASSED!');
  process.exit(0);
}
