// 构建脚本：把 TypeScript 核心打成桌面版与安卓版都能用的前端资源。
import { build } from 'esbuild';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(here, '..');
const webui = path.join(root, 'webui');
const dist = path.join(root, 'dist');
const outRenderer = path.join(dist, 'renderer');

function patch(text, from, to, label) {
  if (text.indexOf(from) < 0) {
    throw new Error('补丁没对上：' + label);
  }
  return text.split(from).join(to);
}

/* --------------------------------------------------------------- 前端改造 */
// 界面逻辑一行不动，只把「跟本机服务说话」换成「跟程序内部说话」，
// 并把账号口令改由程序保管。
function patchAppJs(src) {
  let s = src;

  s = patch(
    s,
    [
      'async function api(action, payload = {}) {',
      "  if (!apiBaseReady) await connectService();",
      "  const headers = { 'Content-Type': 'application/json' };",
      "  // 服务设了访问令牌时必须带上（令牌从网址 ?token= 读进来后存在本地）",
      "  const svcToken = (localStorage.getItem('yh-token') || '').trim();",
      "  if (svcToken) headers['X-YH-Token'] = svcToken;",
      "  // 会话标识：告诉服务端「我是谁」，服务端才知道该用哪个账号",
      "  const sid = (localStorage.getItem(SID_KEY) || '').trim();",
      "  if (sid) headers['X-YH-Sid'] = sid;",
      '  let res;',
      '  try {',
      "    res = await fetch((apiBase || '') + '/api/action', {",
      "      method: 'POST',",
      '      headers,',
      '      body: JSON.stringify({ action, ...payload }),',
      '    });',
      '  } catch (e) {',
      '    apiBaseReady = false;',
      "    showConnect(true, '连接断开了。请确认「优题助手」还在运行，然后点「重新连接」。', '连接断开了');",
      "    throw new Error('连接不上本机服务，请确认程序仍在运行');",
      '  }',
      '  let data;',
      '  try { data = await res.json(); }',
      "  catch (e) { throw new Error('服务返回异常'); }",
      '  if (!data.ok) {',
      '    // 登录状态失效（优题网同一账号只允许一个会话，或服务刚重启）：',
      '    // 用本机存着的账号自动重登一次，再把刚才那件事重做一遍',
      "    if (action !== 'login' && isLoginError(data.error) && await autoRelogin()) {",
      '      return api(action, payload);',
      '    }',
      "    throw new Error(data.error || '操作失败');",
      '  }',
      '  return data;',
      '}',
    ].join('\n'),
    [
      'async function api(action, payload = {}) {',
      '  // 桌面版与手机版：功能都在程序内部，直接调用即可，不再连「本机服务」。',
      '  const bridge = window.yh;',
      "  if (!bridge) throw new Error('程序还没准备好，请稍候重试');",
      '  let data;',
      '  try {',
      '    data = await bridge.call(action, payload || {});',
      '  } catch (e) {',
      "    throw new Error(e && e.message ? e.message : '操作失败');",
      '  }',
      '  if (!data || !data.ok) {',
      "    const msg = (data && data.error) || '操作失败';",
      '    // 登录状态失效（优题网同一账号只允许一个会话）：用本机存着的账号自动重登一次',
      "    if (action !== 'login' && isLoginError(msg) && await autoRelogin()) {",
      '      return api(action, payload);',
      '    }',
      '    throw new Error(msg);',
      '  }',
      '  return data;',
      '}',
    ].join('\n'),
    'api() 传输层'
  );

  s = patch(
    s,
    [
      'async function connectService() {',
      "  let saved = '';",
      "  try { saved = (localStorage.getItem('yh-api-base') || '').trim(); } catch (e) { /* 忽略 */ }",
      '',
      '  // 先试同源：本地直接打开时地址就是空的，一步到位不打扰用户',
      "  const same = await ping('');",
      '  if (same) {',
      "    apiBase = '';",
      '    apiBaseReady = true;',
      '    rememberToken(same);',
      '    showConnect(false);',
      '    return same;',
      '  }',
      '',
      '  // 页面和程序不在一处时，显示引导并去找本机端口',
      "  showConnect(true, '正在连接本机的优题助手…');",
      '  const cands = [];',
      '  if (saved) cands.push(saved);',
      "  for (const p of LOCAL_PORTS) cands.push('http://127.0.0.1:' + p);",
      '  // 页面本身也跑在本机时，把页面所在端口一并试一遍（例如用静态服务器预览）',
      "  if (location.hostname === '127.0.0.1' || location.hostname === 'localhost') {",
      "    const here = 'http://' + location.hostname + ':' + (location.port || '80');",
      '    if (cands.indexOf(here) < 0) cands.push(here);',
      '  }',
      '  for (const b of cands) {',
      '    const info = await ping(b);',
      '    if (info) {',
      '      apiBase = b;',
      '      apiBaseReady = true;',
      '      rememberToken(info);',
      "      try { localStorage.setItem('yh-api-base', b); } catch (e) { /* 忽略 */ }",
      '      showConnect(false);',
      '      return info;',
      '    }',
      '  }',
      '  apiBaseReady = true;',
      '  showConnect(true,',
      "    '没有找到正在运行的「优题助手」。电脑关机或程序没启动时，这里当然用不了 —— ' +",
      "    '把电脑打开、运行一下「优题助手」，再点「重新连接」。',",
      "    '优题助手还没运行');",
      '  return null;',
      '}',
    ].join('\n'),
    [
      'async function connectService() {',
      '  // 桌面版与手机版：程序和界面在同一进程里，不需要再找服务。',
      "  apiBase = '';",
      '  apiBaseReady = true;',
      '  showConnect(false);',
      "  return { app: 'youthelper', version: (window.yh && window.yh.version) || '' };",
      '}',
    ].join('\n'),
    'connectService()'
  );

  s = patch(
    s,
    [
      'function loadCred() {',
      "  try { return JSON.parse(localStorage.getItem(CRED_KEY) || 'null'); }",
      '  catch (e) { return null; }',
      '}',
      'function saveCred(c) {',
      '  try {',
      "    if (c && c.account && c.password) localStorage.setItem(CRED_KEY, JSON.stringify(c));",
      '    else localStorage.removeItem(CRED_KEY);',
      '  } catch (e) { /* 忽略 */ }',
      '}',
    ].join('\n'),
    [
      'async function loadCred() {',
      '  // 桌面版由程序用系统钥匙串保管口令，手机版存在本机。',
      '  if (window.yh && window.yh.cred) {',
      "    try { return await window.yh.cred.get(); } catch (e) { /* 忽略 */ }",
      '  }',
      "  try { return JSON.parse(localStorage.getItem(CRED_KEY) || 'null'); }",
      '  catch (e) { return null; }',
      '}',
      'async function saveCred(c) {',
      '  if (window.yh && window.yh.cred) {',
      "    try { await window.yh.cred.set(c); } catch (e) { /* 忽略 */ }",
      '    return;',
      '  }',
      '  try {',
      "    if (c && c.account && c.password) localStorage.setItem(CRED_KEY, JSON.stringify(c));",
      '    else localStorage.removeItem(CRED_KEY);',
      '  } catch (e) { /* 忽略 */ }',
      '}',
    ].join('\n'),
    '账号口令存储'
  );

  s = patch(s, '  const c = loadCred();', '  const c = await loadCred();', 'autoRelogin 读账号');
  s = patch(s, '  const cred = loadCred();', '  const cred = await loadCred();', 'restoreSession 读账号');

  s = patch(
    s,
    [
      '      if (r.sid) saveSid(r.sid);',
      '      if (r.local) {',
      '        // 本机的账号由程序用加密方式保管，不必在浏览器里再存一份',
      '        saveCred(null);',
      '      } else if (remember) {',
      '        // 记住我：账号口令只存在这台设备的浏览器里，服务器不落盘',
      '        saveCred({ account, password });',
      '      } else {',
      '        saveCred(null);',
      '      }',
    ].join('\n'),
    [
      '      if (r.sid) saveSid(r.sid);',
      '      if (remember) {',
      '        // 记住我：账号口令只存在这台设备上（桌面版由程序加密保管）',
      '        await saveCred({ account, password });',
      '      } else {',
      '        await saveCred(null);',
      '      }',
    ].join('\n'),
    '登录后保存账号'
  );

  const wording = [
    ['记住我（账号密码只存在这台设备的浏览器里，不写进服务器）', '记住我（账号密码只存在这台设备上，不写进服务器）'],
    ['界面主题会保存在浏览器本地。', '界面主题会保存在本机。'],
    ['你在这里登录的优题网账号，凭证只保存在这台设备的浏览器里；', '你在这里登录的优题网账号，凭证只保存在这台设备上；'],
    ['程序只在内存里记一个会话，关掉就失效，不会写成文件。', '登录状态经系统加密后保存在本机，只有这台电脑能解开。'],
    ['勾了「记住我」时，账号和密码会存在这台设备的浏览器本地存储里，只有这台设备能用。', '勾了「记住我」时，账号和口令由系统加密后存在这台设备上，只有这台设备能用。'],
  ];
  for (const [from, to] of wording) s = s.split(from).join(to);

  return s;
}

function patchIndexHtml(src) {
  if (src.indexOf('core.js') >= 0) return src;
  const re = /([ \t]*)<script src="app\.js"><\/script>/;
  if (!re.test(src)) throw new Error('补丁没对上：index.html 引入 core.js');
  return src.replace(
    re,
    (_m, indent) =>
      indent +
      '<script src="core.js"></script>\n' +
      indent +
      '<script src="app.js"></script>'
  );
}

/* --------------------------------------------------------------- 构建 */
async function main() {
  fs.mkdirSync(outRenderer, { recursive: true });

  const appJs = patchAppJs(fs.readFileSync(path.join(webui, 'app.js'), 'utf8'));
  fs.writeFileSync(path.join(outRenderer, 'app.js'), appJs, 'utf8');
  fs.writeFileSync(
    path.join(outRenderer, 'index.html'),
    patchIndexHtml(fs.readFileSync(path.join(webui, 'index.html'), 'utf8')),
    'utf8'
  );
  fs.copyFileSync(path.join(webui, 'styles.css'), path.join(outRenderer, 'styles.css'));

  await build({
    entryPoints: [path.join(root, 'src', 'renderer', 'index.ts')],
    bundle: true,
    outfile: path.join(outRenderer, 'core.js'),
    format: 'iife',
    platform: 'browser',
    target: ['chrome110', 'safari15'],
    sourcemap: false,
    minify: false,
    logLevel: 'info',
  });

  await build({
    entryPoints: [path.join(root, 'src', 'electron', 'main.ts')],
    bundle: true,
    outfile: path.join(dist, 'main.js'),
    format: 'cjs',
    platform: 'node',
    target: ['node20'],
    external: ['electron'],
    logLevel: 'info',
  });

  await build({
    entryPoints: [path.join(root, 'src', 'electron', 'preload.ts')],
    bundle: true,
    outfile: path.join(dist, 'preload.js'),
    format: 'cjs',
    platform: 'node',
    target: ['node20'],
    external: ['electron'],
    logLevel: 'info',
  });

  console.log('构建完成 → ' + dist);
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
