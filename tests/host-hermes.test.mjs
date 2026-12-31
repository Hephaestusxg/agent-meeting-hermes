// host-hermes.test.mjs — Wave K1: the Hermes host CLI (hosts/hermes/meeting.sh).
//
// meeting.sh is also a library: sourcing it defines meeting_* functions and runs
// nothing. These tests drive those pure functions (arg parsing, token reading,
// base-URL resolution, URL building) in a bash subprocess, then run the whole
// CLI once against a throw-away HTTP server. Everything uses a temp HOME and a
// temp token dir; the real ~/.vibeconferencing is never read or written.

import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SCRIPT = path.join(HERE, '..', 'hosts', 'hermes', 'meeting.sh');
const INSTALL = path.join(HERE, '..', 'hosts', 'hermes', 'install.sh');
const SKILL = path.join(HERE, '..', 'hosts', 'hermes', 'meeting', 'SKILL.md');

function tmpHome() {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'host-hermes-'));
  const tokenDir = path.join(home, '.vibeconferencing', 'local-tokens');
  fs.mkdirSync(tokenDir, { recursive: true });
  return { home, tokenDir };
}

function cleanEnv(home, extra = {}) {
  const env = { PATH: process.env.PATH, HOME: home, LANG: 'C', ...extra };
  return env;
}

// Source the script and run a snippet; returns { out, err, code }.
function sh(home, snippet, extra = {}) {
  const r = spawnSync('bash', ['-c', `source "${SCRIPT}"; ${snippet}`], {
    env: cleanEnv(home, extra),
    encoding: 'utf8',
  });
  return { out: r.stdout, err: r.stderr, code: r.status };
}

function writeToken(tokenDir, port, token, mtimeSec) {
  const f = path.join(tokenDir, `${port}.token`);
  fs.writeFileSync(f, token);
  if (mtimeSec) fs.utimesSync(f, mtimeSec, mtimeSec);
  return f;
}

test('sourcing the script runs nothing and prints nothing', () => {
  const { home } = tmpHome();
  const r = sh(home, 'echo sourced');
  assert.equal(r.out, 'sourced\n');
  assert.equal(r.err, '');
});

// ---------------------------------------------------------------- arg parsing

test('parse_args: command, positionals and flags', () => {
  const { home } = tmpHome();
  const r = sh(home, `meeting_parse_args notes room-1 --format json --port 7871 --json
    echo "cmd=$M_CMD pos=\${M_POS[*]} fmt=$M_FORMAT port=$M_PORT json=$M_JSON"`);
  assert.equal(r.out.trim(), 'cmd=notes pos=room-1 fmt=json port=7871 json=1');
});

test('parse_args: flags may come before the command and use --k=v form', () => {
  const { home } = tmpHome();
  const r = sh(home, `meeting_parse_args --base-url=http://127.0.0.1:9/ --limit=5 list --query "weekly sync" --bots
    echo "cmd=$M_CMD base=$M_BASE limit=$M_LIMIT q=$M_QUERY bots=$M_BOTS"`);
  assert.equal(r.out.trim(), 'cmd=list base=http://127.0.0.1:9/ limit=5 q=weekly sync bots=1');
});

test('parse_args: open --no-browser, join keeps a URL positional with query string', () => {
  const { home } = tmpHome();
  const r = sh(home, `meeting_parse_args open --no-browser; echo "nb=$M_NO_BROWSER"
    meeting_parse_args join "https://zoom.us/j/123?pwd=a&b=c"; echo "pos=\${M_POS[0]}"`);
  assert.equal(r.out.trim(), 'nb=1\npos=https://zoom.us/j/123?pwd=a&b=c');
});

test('parse_args: usage errors return 2', () => {
  const { home } = tmpHome();
  for (const bad of ['status --bogus', 'status --port', 'status --port abc', 'list --limit x']) {
    const r = sh(home, `meeting_parse_args ${bad}`);
    assert.equal(r.code, 2, bad);
    assert.match(r.err, /meeting:/, bad);
  }
});

test('parse_args: -- stops option parsing', () => {
  const { home } = tmpHome();
  const r = sh(home, `meeting_parse_args notes -- --weird-id; echo "\${M_POS[0]}"`);
  assert.equal(r.out.trim(), '--weird-id');
});

// ----------------------------------------------------------------- tokens

test('read_token: reads <port>.token from the token dir and trims whitespace', () => {
  const { home, tokenDir } = tmpHome();
  writeToken(tokenDir, 7865, '  abc123\n');
  const r = sh(home, 'meeting_read_token 7865');
  assert.equal(r.out, 'abc123');
  assert.equal(r.code, 0);
});

test('read_token: missing/empty file fails with no output', () => {
  const { home, tokenDir } = tmpHome();
  writeToken(tokenDir, 7866, '\n');
  assert.equal(sh(home, 'meeting_read_token 7865').code, 1);
  assert.equal(sh(home, 'meeting_read_token 7866').code, 1);
  assert.equal(sh(home, 'meeting_read_token ""').out, '');
});

test('read_token: VIBECONF_TOKEN beats the file; VIBECONF_TOKEN_DIR overrides the dir', () => {
  const { home, tokenDir } = tmpHome();
  writeToken(tokenDir, 7865, 'from-file');
  assert.equal(sh(home, 'meeting_read_token 7865', { VIBECONF_TOKEN: 'from-env' }).out, 'from-env');
  const other = fs.mkdtempSync(path.join(os.tmpdir(), 'host-hermes-tok-'));
  fs.writeFileSync(path.join(other, '7865.token'), 'other-dir');
  assert.equal(sh(home, 'meeting_read_token 7865', { VIBECONF_TOKEN_DIR: other }).out, 'other-dir');
});

test('token_ports: newest file first, non-token files ignored', () => {
  const { home, tokenDir } = tmpHome();
  writeToken(tokenDir, 7865, 'a', 1_700_000_000);
  writeToken(tokenDir, 7871, 'b', 1_800_000_000);
  writeToken(tokenDir, 7870, 'c', 1_750_000_000);
  fs.writeFileSync(path.join(tokenDir, 'notes.txt'), 'x');
  fs.writeFileSync(path.join(tokenDir, 'abc.token'), 'x');
  assert.equal(sh(home, 'meeting_token_ports').out, '7871\n7870\n7865\n');
});

test('token_ports: no token dir → empty, no error', () => {
  const home = fs.mkdtempSync(path.join(os.tmpdir(), 'host-hermes-empty-'));
  const r = sh(home, 'meeting_token_ports');
  assert.equal(r.out, '');
  assert.equal(r.code, 0);
});

// ------------------------------------------------------------- base URL

test('resolve_base_url: precedence --base-url > env BASE_URL > --port > env PORT > newest token > 7865', () => {
  const { home, tokenDir } = tmpHome();
  const none = 'M_BASE=""; M_PORT=""; meeting_resolve_base_url';
  assert.equal(sh(home, none).out, 'http://127.0.0.1:7865');

  writeToken(tokenDir, 7865, 'a', 1_700_000_000);
  writeToken(tokenDir, 7871, 'b', 1_800_000_000);
  assert.equal(sh(home, none).out, 'http://127.0.0.1:7871');
  assert.equal(sh(home, none, { VIBECONF_PORT: '7999' }).out, 'http://127.0.0.1:7999');
  assert.equal(sh(home, 'M_BASE=""; M_PORT=7123; meeting_resolve_base_url', { VIBECONF_PORT: '7999' }).out, 'http://127.0.0.1:7123');
  assert.equal(sh(home, none, { VIBECONF_BASE_URL: 'http://127.0.0.1:7000/', VIBECONF_PORT: '7999' }).out, 'http://127.0.0.1:7000');
  assert.equal(sh(home, 'M_BASE=http://example.test:1234/; M_PORT=1; meeting_resolve_base_url', { VIBECONF_BASE_URL: 'http://127.0.0.1:7000' }).out, 'http://example.test:1234');
});

test('port_from_url', () => {
  const { home } = tmpHome();
  const r = sh(home, `meeting_port_from_url http://127.0.0.1:7871
    meeting_port_from_url http://127.0.0.1:7871/api/x; echo
    meeting_port_from_url https://example.test; echo "<"`);
  assert.equal(r.out, '78717871\n<\n');
});

// ----------------------------------------------------------- URL building

test('url: joins base and path with exactly one slash', () => {
  const { home } = tmpHome();
  const r = sh(home, `meeting_url http://h:1/ /api/x; echo; meeting_url http://h:1 api/x; echo; meeting_url http://h:1// /a?b=1`);
  assert.equal(r.out, 'http://h:1/api/x\nhttp://h:1/api/x\nhttp://h:1/a?b=1');
});

test('urlencode: reserved characters and unicode are percent-encoded', () => {
  const { home } = tmpHome();
  assert.equal(sh(home, 'meeting_urlencode "weekly sync&x=1/é"').out, 'weekly%20sync%26x%3D1%2F%C3%A9');
  assert.equal(sh(home, 'meeting_urlencode "abc-DEF_1.2~"').out, 'abc-DEF_1.2~');
});

test('json_escape: quotes, backslashes and newlines', () => {
  const { home } = tmpHome();
  const r = sh(home, `meeting_json_escape $'a"b\\\\c\\nd'`);
  assert.equal(r.out, 'a\\"b\\\\c\\nd');
});

test('normalize_join_target: Meet code → URL, http(s) passes, junk rejected', () => {
  const { home } = tmpHome();
  assert.equal(sh(home, 'meeting_normalize_join_target abc-defg-hij').out, 'https://meet.google.com/abc-defg-hij');
  assert.equal(sh(home, 'meeting_normalize_join_target "  https://zoom.us/j/1?pwd=a  "').out, 'https://zoom.us/j/1?pwd=a');
  for (const bad of ['', 'not a url', 'ftp://x.y/z', 'abc-defg', 'javascript:alert(1)']) {
    const r = sh(home, `meeting_normalize_join_target '${bad}'`);
    assert.equal(r.code, 1, JSON.stringify(bad));
    assert.equal(r.out, '');
  }
});

test('valid_room_id matches the /api/sync/{roomId} pattern', () => {
  const { home } = tmpHome();
  const ok = (id) => sh(home, `meeting_valid_room_id '${id}'`).code === 0;
  assert.ok(ok('abc-defg-hij'));
  assert.ok(ok('zoom-123456'));
  assert.ok(!ok('ABC'));
  assert.ok(!ok('a/b'));
  assert.ok(!ok(''));
});

// ------------------------------------------------------------ JSON helpers

for (const tool of ['python3', 'node']) {
  test(`json helper (${tool}): get / kv / table`, (t) => {
    const probe = spawnSync(tool, ['--version']);
    if (probe.error) { t.skip(`${tool} not installed`); return; }
    const { home } = tmpHome();
    const env = { VIBECONF_JSON_TOOL: tool };
    const doc = JSON.stringify({ ok: true, status: { callStatus: 'idle' }, roomId: null,
      meetings: [{ id: 'm1', title: 'A\tB', n: 2 }, { id: 'm2', title: 'C' }] });
    const run = (args) => sh(home, `printf '%s' '${doc}' | meeting_json ${args}`, env).out;
    assert.equal(run('get status.callStatus'), 'idle\n');
    assert.equal(run('get ok'), 'true\n');
    assert.equal(run('get roomId'), '\n');
    assert.equal(run('kv status.callStatus roomId'), 'callStatus: idle\nroomId: -\n');
    assert.equal(run('table meetings id title n'), 'm1\tA B\t2\nm2\tC\t\n');
    assert.equal(sh(home, `printf 'nope' | meeting_json get x`, env).code, 3);
  });
}

// ------------------------------------------------------------ end to end

// Fake bot: records requests, enforces the bearer token like the real server.
async function fakeBot(token) {
  const seen = [];
  const server = http.createServer((req, res) => {
    let body = '';
    req.on('data', (c) => { body += c; });
    req.on('end', () => {
      seen.push({ method: req.method, url: req.url, auth: req.headers.authorization || null, body });
      const send = (code, obj) => { res.writeHead(code, { 'Content-Type': 'application/json' }); res.end(JSON.stringify(obj)); };
      if (req.url === '/api/sync/no-room' && req.method === 'GET') {
        return send(200, { success: true, roomId: 'abc-defg-hij', callId: 'c1', currentMeetUrl: 'https://meet.google.com/abc-defg-hij',
          status: { callStatus: 'in-call', mode: 'active', localServerPort: 1, configuredBotName: 'Jimmy', currentCallBotName: null } });
      }
      if (req.headers.authorization !== `Bearer ${token}`) return send(401, { success: false, error: 'unauthorized' });
      if (req.url === '/api/call/start') return send(200, { success: true, roomId: 'abc-defg-hij', url: 'https://meet.google.com/abc-defg-hij' });
      if (req.url === '/api/call/join') return send(200, { success: true, roomId: 'abc-defg-hij' });
      if (req.url === '/api/sync/abc-defg-hij' && req.method === 'POST') return send(200, { success: true, results: { leave: { ok: true } } });
      if (req.url.startsWith('/api/meetings?')) return send(200, { success: true, meetings: [{ id: 'm-1', title: 'Standup', platform: 'meet', startedAt: '2026-01-01T00:00:00Z', actionCount: 3 }] });
      if (req.url === '/api/meetings/m-1/export') return send(200, { success: true, format: 'markdown', body: '# Standup\n- ship it' });
      if (req.url.startsWith('/api/meetings/')) return send(404, { success: false, error: 'meeting not found' });
      return send(404, { success: false, error: 'not found' });
    });
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  return { server, seen, port: server.address().port };
}

function runCli(home, args, extra = {}) {
  return new Promise((resolve) => {
    const child = spawn('bash', [SCRIPT, ...args], { env: cleanEnv(home, extra) });
    let out = ''; let err = '';
    child.stdout.on('data', (c) => { out += c; });
    child.stderr.on('data', (c) => { err += c; });
    child.on('close', (code) => resolve({ out, err, code }));
  });
}

test('CLI end to end against a fake bot (temp HOME + temp token)', async (t) => {
  const { home, tokenDir } = tmpHome();
  const bot = await fakeBot('tok-xyz');
  t.after(() => bot.server.close());
  writeToken(tokenDir, bot.port, 'tok-xyz\n');
  const env = { VIBECONF_SUPERVISOR_URL: 'http://127.0.0.1:1' };
  const probe = spawnSync('python3', ['--version']);
  const hasTool = !probe.error || !spawnSync('node', ['--version']).error;
  assert.ok(hasTool);

  // No env pin at all: the newest live token file must be discovered.
  let r = await runCli(home, ['status'], env);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /callStatus: in-call/);
  assert.match(r.out, /roomId: abc-defg-hij/);

  r = await runCli(home, ['open', '--no-browser'], env);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /url: https:\/\/meet\.google\.com\/abc-defg-hij/);
  const start = bot.seen.find((s) => s.url === '/api/call/start');
  assert.equal(start.auth, 'Bearer tok-xyz');
  assert.deepEqual(JSON.parse(start.body), { openBrowser: false, spawnAgent: false });

  r = await runCli(home, ['join', 'abc-defg-hij'], env);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /^joining/);
  assert.deepEqual(JSON.parse(bot.seen.find((s) => s.url === '/api/call/join').body), { url: 'https://meet.google.com/abc-defg-hij' });

  r = await runCli(home, ['leave'], env);
  assert.equal(r.code, 0, r.err);
  const leave = bot.seen.filter((s) => s.url === '/api/sync/abc-defg-hij' && s.method === 'POST').pop();
  assert.equal(JSON.parse(leave.body).meta.action, 'leave');
  assert.equal(JSON.parse(leave.body).sender, 'hermes');

  r = await runCli(home, ['list', '--query', 'stand up', '--limit', '5'], env);
  assert.equal(r.code, 0, r.err);
  assert.match(r.out, /m-1\tStandup\tmeet\t2026-01-01T00:00:00Z\t3/);
  assert.ok(bot.seen.some((s) => s.url === '/api/meetings?limit=5&q=stand%20up'));

  r = await runCli(home, ['notes', 'm-1'], env);
  assert.equal(r.code, 0, r.err);
  assert.equal(r.out, '# Standup\n- ship it\n');

  r = await runCli(home, ['notes', 'nope-1'], env);
  assert.equal(r.code, 1);
  assert.match(r.err, /404|meeting not found/);

  r = await runCli(home, ['status', '--json'], env);
  assert.equal(JSON.parse(r.out).roomId, 'abc-defg-hij');
});

test('CLI: wrong token → exit 1 with a token hint; no token file hints too', async (t) => {
  const { home, tokenDir } = tmpHome();
  const bot = await fakeBot('right');
  t.after(() => bot.server.close());
  const env = { VIBECONF_BASE_URL: `http://127.0.0.1:${bot.port}` };
  let r = await runCli(home, ['open'], env);
  assert.equal(r.code, 1);
  assert.match(r.err, /401.*no token found/);
  writeToken(tokenDir, bot.port, 'wrong');
  r = await runCli(home, ['open'], env);
  assert.equal(r.code, 1);
  assert.match(r.err, /401.*rejected/);
  r = await runCli(home, ['open'], { ...env, VIBECONF_TOKEN: 'right' });
  assert.equal(r.code, 0, r.err);
});

test('CLI: unreachable app → exit 3; usage errors → exit 2 without touching the network', async () => {
  const { home } = tmpHome();
  let r = await runCli(home, ['status'], { VIBECONF_BASE_URL: 'http://127.0.0.1:1' });
  assert.equal(r.code, 3);
  assert.match(r.err, /cannot reach/);
  r = await runCli(home, ['join'], { VIBECONF_BASE_URL: 'http://127.0.0.1:1' });
  assert.equal(r.code, 2);
  r = await runCli(home, ['join', 'not a url'], { VIBECONF_BASE_URL: 'http://127.0.0.1:1' });
  assert.equal(r.code, 2);
  r = await runCli(home, ['notes'], { VIBECONF_BASE_URL: 'http://127.0.0.1:1' });
  assert.equal(r.code, 2);
  r = await runCli(home, ['frobnicate']);
  assert.equal(r.code, 2);
  r = await runCli(home, ['--help']);
  assert.equal(r.code, 0);
  assert.match(r.out, /usage: meeting/);
});

// ------------------------------------------------------------ install.sh

test('install.sh: installs to a temp bin dir, never edits config.yaml, hints when MCP missing', () => {
  const { home } = tmpHome();
  const bin = path.join(home, 'bin');
  const cfgDir = path.join(home, '.hermes');
  fs.mkdirSync(cfgDir);
  const cfg = path.join(cfgDir, 'config.yaml');
  const original = 'model: x\nmcp_servers:\n  other:\n    command: foo\n';
  fs.writeFileSync(cfg, original);

  let r = spawnSync('bash', [INSTALL, '--bin-dir', bin, '--with-skill'], { env: cleanEnv(home), encoding: 'utf8' });
  assert.equal(r.status, 0, r.stderr);
  assert.ok(fs.statSync(path.join(bin, 'meeting')).mode & 0o100, 'executable');
  assert.equal(fs.readFileSync(path.join(bin, 'meeting'), 'utf8'), fs.readFileSync(SCRIPT, 'utf8'));
  assert.ok(fs.existsSync(path.join(cfgDir, 'skills', 'agent-meeting', 'meeting', 'SKILL.md')));
  assert.match(r.stdout, /hint: mcp_servers\.vibeconferencing was not found/);
  assert.equal(fs.readFileSync(cfg, 'utf8'), original);

  const withMcp = original + '  vibeconferencing:\n    command: node\n';
  fs.writeFileSync(cfg, withMcp);
  r = spawnSync('bash', [INSTALL, '--bin-dir', bin], { env: cleanEnv(home), encoding: 'utf8' });
  assert.match(r.stdout, /ok: mcp_servers\.vibeconferencing is registered/);
  assert.equal(fs.readFileSync(cfg, 'utf8'), withMcp);

  // A top-level `vibeconferencing:` key outside mcp_servers does not count.
  fs.writeFileSync(cfg, 'mcp_servers:\n  other: {}\nvibeconferencing:\n  x: 1\n');
  r = spawnSync('bash', [INSTALL, '--bin-dir', bin], { env: cleanEnv(home), encoding: 'utf8' });
  assert.match(r.stdout, /hint: mcp_servers\.vibeconferencing was not found/);
});

test('SKILL.md has frontmatter and documents all six subcommands', () => {
  const text = fs.readFileSync(SKILL, 'utf8');
  assert.match(text, /^---\nname: meeting\ndescription: .+\n(?:.*\n)*?allowed-tools: .*Bash.*\n---\n/);
  for (const sub of ['open', 'join', 'leave', 'status', 'notes', 'list']) {
    assert.ok(text.includes(`meeting ${sub}`), sub);
  }
});
