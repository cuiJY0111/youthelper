/* ==========================================================================
   优题助手 · 前端逻辑
   ========================================================================== */
'use strict';

const $  = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));

const state = {
  view: 'login',
  profile: null,
  owner: false,            // 是不是这台电脑的主人
  account: '',             // 当前登录的账号
  homeworks: [],
  papers: [],
  versionsets: [],
  current: null,          // {paperId, homeworkId, paper}
  busy: false,
  tts: { useVoice: true, ready: false },   // 语音只留开关和状态，界面不问技术细节
  hwCat: 'homework',       // 'homework' 作业 | 'exam' 模拟考试
  hwTab: 'todo',           // todo | makeup | done | expired
  hwBuckets: null,         // 后端返回的四组作业
  cacheInfo: null,         // 本次打开试卷时答案库的命中情况
};

function ttsPrefs() {
  try { return JSON.parse(localStorage.getItem('yh-tts') || '{}'); }
  catch (e) { return {}; }
}
function saveTtsPrefs(p) {
  localStorage.setItem('yh-tts', JSON.stringify(Object.assign(state.tts, p)));
}

/* ------------------------------------------------------------- 工具 */
const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

const ICON = {
  check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 6L9 17l-5-5"/></svg>',
  download: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M7 10l5 5 5-5"/><path d="M12 15V3"/></svg>',
  zap: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
  eye: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>',
  search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg>',
  back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5M12 19l-7-7 7-7"/></svg>',
  print: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>',
  copy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>',
  table: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18"/></svg>',
  logout: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>',
  empty: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><path d="M21 13V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l3-1.7"/><path d="M3.3 7L12 12l8.7-5M12 22V12"/></svg>',
  audio: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>',
};

/* ------------------------------------------------------------- 反馈组件 */
function toast(msg, kind = '') {
  const el = document.createElement('div');
  el.className = 'toast ' + kind;
  el.textContent = msg;
  $('#toasts').appendChild(el);
  setTimeout(() => { el.style.opacity = '0'; el.style.transform = 'translateX(20px)'; }, 3600);
  setTimeout(() => el.remove(), 4000);
}

let modalResolve = null;
let modalCollector = null;   // 自定义弹窗：确定时由它取出要返回的值
function confirmDialog(title, text, okText = '确定') {
  $('#modal-title').textContent = title;
  const mt = $('#modal-text');
  mt.textContent = text;
  mt.style.whiteSpace = 'pre-wrap';
  $('#modal-ok').textContent = okText;
  $('#modal').classList.add('on');
  $('#scrim').classList.add('on');
  return new Promise(res => { modalResolve = res; modalCollector = null; });
}
/** 带选项的弹窗：onOk 返回要交给调用方的值（取消时返回 false）。 */
function optionDialog(title, html, okText, onOk) {
  $('#modal-title').textContent = title;
  const mt = $('#modal-text');
  mt.innerHTML = html;
  mt.style.whiteSpace = 'normal';
  $('#modal-ok').textContent = okText;
  $('#modal').classList.add('on', 'wide');
  $('#scrim').classList.add('on');
  return new Promise(res => { modalResolve = res; modalCollector = onOk; });
}
function closeModal(v) {
  $('#modal').classList.remove('on', 'wide');
  if (! $('#drawer').classList.contains('open')) $('#scrim').classList.remove('on');
  if (modalResolve) {
    let val = v;
    if (v === true && modalCollector) { try { val = modalCollector(); } catch (e) { val = null; } }
    const r = modalResolve;
    modalResolve = null;
    modalCollector = null;
    r(val);
  }
}
$('#modal-ok').onclick = () => closeModal(true);
$('#modal-cancel').onclick = () => closeModal(false);
$('#connect-btn').onclick = async () => {
  const addr = ($('#connect-addr').value || '').trim();
  if (addr) { try { localStorage.setItem('yh-api-base', addr); } catch (e) { /* 忽略 */ } }
  const tk = ($('#connect-token').value || '').trim();
  try {
    if (tk) localStorage.setItem('yh-token', tk);
    else localStorage.removeItem('yh-token');
  } catch (e) { /* 忽略 */ }
  apiBaseReady = false;
  const info = await connectService();
  if (info) { toast('已连接', 'ok'); restoreSession(); }
  else toast('还是连不上，请确认程序已经启动', 'err');
};
try { $('#connect-addr').value = localStorage.getItem('yh-api-base') || 'http://127.0.0.1:8770'; } catch (e) { /* 忽略 */ }
try { if ($('#connect-token')) $('#connect-token').value = localStorage.getItem('yh-token') || ''; } catch (e) { /* 忽略 */ }
// 服务端设了访问令牌时，网址上带 ?token=xxx 就能连上（界面不暴露这个概念）
// ?addr=xxx 则是「分享链接」里指定的服务地址
try {
  const q = new URLSearchParams(location.search);
  const t = (q.get('token') || '').trim();
  if (t) localStorage.setItem('yh-token', t);
  const ad = (q.get('addr') || '').trim();
  if (ad) localStorage.setItem('yh-api-base', ad);
} catch (e) { /* 忽略 */ }
$('#progress-cancel').onclick = async () => {
  const id = solveJobId;
  if (!id) return;
  try {
    const r = await api('solve_cancel', { job_id: id });
    if (r.accepted) { closeProgress(); toast('已取消本次提交', 'err'); }
    else toast(r.error || '当前阶段无法取消，任务仍在进行', 'err');
  } catch (e) { toast(e.message, 'err'); }
};

/* ------------------------------------------------------------- 连接本机服务 */
/* 界面由「优题助手」自己提供：双击 exe 后浏览器打开的就是本机服务，同源。
   万一页面和服务不在一处，也会自动找本机的几个端口。 */
const LOCAL_PORTS = [8770, 8771, 8772, 8780];
let apiBase = '';
let apiBaseReady = false;

function showConnect(on, msg, title) {
  const el = $('#connect');
  if (!el) return;
  el.hidden = !on;
  if (msg) $('#connect-msg').textContent = msg;
  if (title) $('#connect-title').textContent = title;
}

async function ping(base) {
  try {
    const r = await fetch((base || '') + '/api/ping', { cache: 'no-store' });
    if (!r.ok) return null;
    const d = await r.json();
    return (d && d.app === 'youthelper') ? d : null;
  } catch (e) { return null; }
}

/* 服务设了访问令牌时，只有「从本机来的」浏览器能拿到它（局域网/公网访客拿不到）。
   这样双击 exe 打开的界面直接就能用，不用让人手工抄令牌。 */
function rememberToken(info) {
  const t = (info && info.token) || '';
  if (!t) return;
  try {
    if ((localStorage.getItem('yh-token') || '') !== t) localStorage.setItem('yh-token', t);
  } catch (e) { /* 忽略 */ }
}

async function connectService() {
  let saved = '';
  try { saved = (localStorage.getItem('yh-api-base') || '').trim(); } catch (e) { /* 忽略 */ }

  // 先试同源：本地直接打开时地址就是空的，一步到位不打扰用户
  const same = await ping('');
  if (same) {
    apiBase = '';
    apiBaseReady = true;
    rememberToken(same);
    showConnect(false);
    return same;
  }

  // 页面和程序不在一处时，显示引导并去找本机端口
  showConnect(true, '正在连接本机的优题助手…');
  const cands = [];
  if (saved) cands.push(saved);
  for (const p of LOCAL_PORTS) cands.push('http://127.0.0.1:' + p);
  // 页面本身也跑在本机时，把页面所在端口一并试一遍（例如用静态服务器预览）
  if (location.hostname === '127.0.0.1' || location.hostname === 'localhost') {
    const here = 'http://' + location.hostname + ':' + (location.port || '80');
    if (cands.indexOf(here) < 0) cands.push(here);
  }
  for (const b of cands) {
    const info = await ping(b);
    if (info) {
      apiBase = b;
      apiBaseReady = true;
      rememberToken(info);
      try { localStorage.setItem('yh-api-base', b); } catch (e) { /* 忽略 */ }
      showConnect(false);
      return info;
    }
  }
  apiBaseReady = true;
  showConnect(true,
    '没有找到正在运行的「优题助手」。电脑关机或程序没启动时，这里当然用不了 —— ' +
    '把电脑打开、运行一下「优题助手」，再点「重新连接」。',
    '优题助手还没运行');
  return null;
}

/* ------------------------------------------------------------- 网络 */
/* 每个人的账号只存在自己的浏览器里：
     yh-sid  会话标识 —— 服务器那边只放在内存里，重启就失效
     yh-cred 账号口令 —— 只在勾了「记住我」时保存，也只在这台设备上
   服务端看到 sid 才知道「你是谁」，谁也看不到别人的账号。 */
const SID_KEY = 'yh-sid';
const CRED_KEY = 'yh-cred';

function loadCred() {
  try { return JSON.parse(localStorage.getItem(CRED_KEY) || 'null'); }
  catch (e) { return null; }
}
function saveCred(c) {
  try {
    if (c && c.account && c.password) localStorage.setItem(CRED_KEY, JSON.stringify(c));
    else localStorage.removeItem(CRED_KEY);
  } catch (e) { /* 忽略 */ }
}
function saveSid(sid) {
  try {
    if (sid) localStorage.setItem(SID_KEY, sid);
    else localStorage.removeItem(SID_KEY);
  } catch (e) { /* 忽略 */ }
}
function clearSession() {
  saveSid('');
  saveCred(null);
}

function isLoginError(msg) {
  return /尚未登录|登录状态已失效|请先登录|重新登录/.test(String(msg || ''));
}

async function api(action, payload = {}) {
  if (!apiBaseReady) await connectService();
  const headers = { 'Content-Type': 'application/json' };
  // 服务设了访问令牌时必须带上（令牌从网址 ?token= 读进来后存在本地）
  const svcToken = (localStorage.getItem('yh-token') || '').trim();
  if (svcToken) headers['X-YH-Token'] = svcToken;
  // 会话标识：告诉服务端「我是谁」，服务端才知道该用哪个账号
  const sid = (localStorage.getItem(SID_KEY) || '').trim();
  if (sid) headers['X-YH-Sid'] = sid;
  let res;
  try {
    res = await fetch((apiBase || '') + '/api/action', {
      method: 'POST',
      headers,
      body: JSON.stringify({ action, ...payload }),
    });
  } catch (e) {
    apiBaseReady = false;
    showConnect(true, '连接断开了。请确认「优题助手」还在运行，然后点「重新连接」。', '连接断开了');
    throw new Error('连接不上本机服务，请确认程序仍在运行');
  }
  let data;
  try { data = await res.json(); }
  catch (e) { throw new Error('服务返回异常'); }
  if (!data.ok) {
    // 登录状态失效（优题网同一账号只允许一个会话，或服务刚重启）：
    // 用本机存着的账号自动重登一次，再把刚才那件事重做一遍
    if (action !== 'login' && isLoginError(data.error) && await autoRelogin()) {
      return api(action, payload);
    }
    throw new Error(data.error || '操作失败');
  }
  return data;
}

/** 用这台设备上存着的账号重新登录一次（优题网限制同一账号只能有一个会话）。 */
async function autoRelogin() {
  const c = loadCred();
  if (!c || !c.account || !c.password) return false;
  try {
    const r = await api('login', { account: c.account, password: c.password, remember: true });
    if (r.sid) saveSid(r.sid);
    return true;
  } catch (e) { return false; }
}

/* ------------------------------------------------------------- 主题 */
function applyTheme(t) {
  document.documentElement.setAttribute('data-theme', t);
  localStorage.setItem('yh-theme', t);
}
applyTheme(localStorage.getItem('yh-theme') || 'light');
$('#theme-btn').onclick = () => {
  applyTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
};

/* ------------------------------------------------------------- 导航 */
const TITLES = { home: '首页', homework: '我的作业', library: '题库试卷', paper: '试卷详情', settings: '设置', login: '登录' };
const DESCS = {
  home: '拉取老师布置的听说作业，提取试题、听力原文与标准答案；口语题合成录音后交给优题网官方评分服务打分。',
  homework: '沿用官方 App 的四个页签：未完成 / 补交 / 已完成 / 已过期，并可在作业与模拟考试之间切换。',
  library: '公开题库直接查看题目、标准答案与范文音频，无需作业权限。',
  paper: '试题、听力原文、标准答案，以及每道口语题的语音评分明细。',
  settings: '账号登录状态、语音评分与主题偏好。',
};
let viewSeq = 0;
function setView(v, title) {
  viewSeq++;
  state.view = v;
  const navKey = (v === 'paper') ? 'homework' : v;
  $$('.nav-btn').forEach(b => b.classList.toggle('on', b.dataset.view === navKey));
  if (v !== 'paper') $('#topbar-extra').innerHTML = '';   // 离开试卷页时清掉试卷专属按钮
  $('#page-title').textContent = title || TITLES[v] || '';
  $('#page-desc').textContent = DESCS[v] || '';
  $('#pagehead').hidden = (v === 'login');
  ({ login: viewLogin, home: viewHome, homework: viewHomework, library: viewLibrary,
     paper: renderPaper, settings: viewSettings }[v] || viewHome)();
}
$$('.nav-btn').forEach(b => b.onclick = () => {
  if (b.dataset.view === 'login') return;
  setView(b.dataset.view);
});
$('#drawer-close').onclick = () => {
  $('#drawer').classList.remove('open');
  if (!$('#modal').classList.contains('on')) $('#scrim').classList.remove('on');
};
$('#scrim').onclick = () => { closeModal(false); $('#drawer').classList.remove('open'); };

/* ------------------------------------------------------------- 登录 */
function viewLogin(account = '', remember = false) {
  state.profile = null;
  state.loginTouched = false;     // 新画的登录页：还没人动过
  $('#account-chip').hidden = true;
  $('#pagehead').hidden = true;
  $('#topbar-extra').innerHTML = '';
  $('#view').innerHTML = `
  <div class="login-wrap">
    <div class="card login-card">
      <div class="login-head">
        <span class="logo">
          <svg viewBox="0 0 64 64" width="46" height="46" aria-hidden="true">
            <path d="M30 5c0 14-5 26-17 32C13 24 19 12 30 5z" fill="#17d8cd"/>
            <path d="M34 5c0 14 5 26 17 32C51 24 45 12 34 5z" fill="#0fb3ab"/>
          </svg>
        </span>
        <h1>优题助手</h1>
        <p>登录优题网学生账号，提取作业答案</p>
      </div>
      <div class="stack">
        <div class="field">
          <label for="acc">账号</label>
          <input id="acc" placeholder="老师发的账号或手机号" autocomplete="username" value="${esc(account)}">
        </div>
        <div class="field">
          <label for="pwd">密码</label>
          <input id="pwd" type="password" placeholder="登录密码" autocomplete="current-password">
        </div>
        <label class="switch"><input type="checkbox" id="rem"${remember ? ' checked' : ''}> 记住我（账号密码只存在这台设备的浏览器里，不写进服务器）</label>
        <button class="btn primary" id="btn-login" style="padding:10px">登录</button>
        <div class="faint small" style="text-align:center">
          每个人用自己的优题网账号登录，服务器不会保存别人的账号
        </div>
      </div>
    </div>
  </div>`;
  const go = async () => {
    const btn = $('#btn-login');
    btn.disabled = true; btn.textContent = '登录中…';
    const account = $('#acc').value.trim();
    const password = $('#pwd').value;
    const remember = $('#rem').checked;
    try {
      const r = await api('login', { account, password, remember });
      // 会话标识存进这台设备的浏览器；服务器那边只放在内存里
      if (r.sid) saveSid(r.sid);
      if (r.local) {
        // 本机的账号由程序用加密方式保管，不必在浏览器里再存一份
        saveCred(null);
      } else if (remember) {
        // 记住我：账号口令只存在这台设备的浏览器里，服务器不落盘
        saveCred({ account, password });
      } else {
        saveCred(null);
      }
      toast(`欢迎，${r.name || '同学'}`, 'ok');
      restoreSession();
    } catch (e) {
      toast(e.message, 'err');
      btn.disabled = false; btn.textContent = '登录';
    }
  };
  $('#btn-login').onclick = go;
  $('#pwd').onkeydown = e => { if (e.key === 'Enter') go(); };
  // 用户一动输入框，后台的会话校验就别再把这页重画一遍（会把输入清掉）
  $('#acc').oninput = () => { state.loginTouched = true; };
  $('#pwd').oninput = () => { state.loginTouched = true; };
  // 手机上别自动弹键盘（挡掉半屏），点一下输入框再输入
  const coarse = window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
  if (!coarse) (account ? $('#pwd') : $('#acc')).focus();
}

/* ------------------------------------------------------------- 概览 */
async function viewHome() {
  const v = $('#view');
  const seq = viewSeq;
  v.innerHTML = `<div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div>`;
  try {
    const [{ profile }, hw] = await Promise.all([
      api('profile'),
      api('homework', { cat: 'homework' }).catch(() => null),
    ]);
    if (seq !== viewSeq) return;
    state.profile = profile;
    if (hw && hw.buckets) state.hwBuckets = hw.buckets;
    const todoCount = (hw && hw.buckets) ? (hw.buckets.todo || []).length : (profile.homework_number ?? 0);
    $('#account-chip').hidden = false;
    $('#account-name').textContent = profile.name || profile.phone || '已登录';
    $('.chip .dot', $('#account-chip')).classList.remove('off');
    $('#badge-hw').hidden = false;
    $('#badge-hw').textContent = todoCount;
    refreshTtsBadge();

    v.innerHTML = `
      <div class="hero">
        <div class="hero-inner">
          <div class="hero-text">
            <h2>优题网作业 · 一键<em>提取答案</em></h2>
            <p>题目、听力原文、标准答案与范文音频全部提取；口语题先合成标准录音，再交给优题网官方评分服务打分。</p>
            <div class="hero-tags">
              <span class="hero-tag">客观题自动作答</span>
              <span class="hero-tag accent">口语自动评分</span>
              <span class="hero-tag">答案册导出</span>
            </div>
          </div>
          <button class="hero-cta" id="hero-go">立即查看我的作业 ›</button>
        </div>
      </div>

      <div class="stat-grid">
        <div class="stat"><b>${todoCount}</b><span>待办作业</span></div>
        <div class="stat warn"><b>${profile.exam_number ?? 0}</b><span>待考模拟</span></div>
        <div class="stat ok"><b>${profile.wrongnote_number ?? 0}</b><span>错题本</span></div>
      </div>

      <div class="section-title">快速开始</div>
      <div class="grid-papers">
        ${card('我的作业', '查看老师布置的听说作业，一键提取题目、听力原文与标准答案', '查看', 'homework', 'list')}
        ${card('题库试卷', '公开题库直接查看标准答案与范文音频，无需作业权限', '浏览', 'library', 'layers')}
        ${card('批量导出', '把我所有作业的试卷合并导出一本答案册（HTML / Markdown）', '导出', 'export-all', 'download')}
      </div>

      <div class="card" style="margin-top:18px">
        <div class="small muted">在「我的作业」里点「自动作答」，程序会合成录音、交给优题网评分，再把成绩显示出来。整个过程大约 1～3 分钟，中途会显示进度条。</div>
      </div>

      <div class="card" style="margin-top:14px">
        <div class="spread">
          <div>
            <h3>账号信息</h3>
            <div class="small muted" style="margin-top:6px">
              ${esc(profile.name || '')} ｜ ${esc(profile.phone || '')}<br>
              学校 ${esc(profile.school || '未填写')} ｜ 班级 ${esc([].concat(profile.classes || []).join('、') || '—')}
            </div>
          </div>
          <div class="btn-group">
            <button class="btn ghost" id="btn-refresh">${ICON.zap} 刷新</button>
            <button class="btn ghost" id="btn-logout">${ICON.logout} 退出登录</button>
          </div>
        </div>
      </div>`;

    $('#hero-go').onclick = () => setView('homework');
    $('#btn-refresh').onclick = () => viewHome();
    $('#btn-logout').onclick = async () => {
      if (!await confirmDialog('退出登录', '将退出当前账号，并清除这台设备上保存的登录信息。', '退出')) return;
      try { await api('logout'); } catch (e) { /* 已经退出就算了 */ }
      clearSession();
      toast('已退出登录', 'ok');
      restoreSession();
    };
    $$('[data-jump]').forEach(b => b.onclick = () => {
      const t = b.dataset.jump;
      if (t === 'export-all') doExportAll();
      else setView(t);
    });
  } catch (e) {
    if (seq !== viewSeq) return;
    v.innerHTML = `<div class="empty">${ICON.empty}<h4>加载失败</h4><p>${esc(e.message)}</p>
      <button class="btn" onclick="viewLogin()">重新登录</button></div>`;
  }
}

function card(title, desc, btn, target, icon) {
  return `<div class="paper-card" data-jump="${target}">
    <div class="name">${esc(title)}</div>
    <div class="small muted" style="flex:1">${esc(desc)}</div>
    <div class="foot"><span class="pill brand">${btn}</span></div>
  </div>`;
}

/* ------------------------------------------------------------- 我的作业 */
/* 官方 App 的页签就是接口路径参数：type=1 未完成 / 2 已完成 / 3 已过期；
   「补交」是未完成里老师允许补交（make_up=true）的那部分作业。 */
const HW_TABS = [
  { key: 'todo',    name: '未完成' },
  { key: 'makeup',  name: '补交' },
  { key: 'done',    name: '已完成' },
  { key: 'expired', name: '已过期' },
];

async function viewHomework(cat) {
  const v = $('#view');
  const seq = viewSeq;
  const source = cat || state.hwCat || 'homework';
  state.hwCat = source;
  v.innerHTML = `<div class="skeleton"></div><div class="skeleton"></div>`;
  try {
    const r = await api('homework', { cat: source });
    if (seq !== viewSeq) return;
    const b = r.buckets || {};
    state.hwBuckets = b;
    state.homeworks = b.todo || [];
    $('#badge-hw').hidden = false;
    $('#badge-hw').textContent = state.homeworks.length;

    v.innerHTML = `
      <div class="spread" style="margin-bottom:14px">
        <div class="hstack">
          <div class="hw-source" id="hw-source">
            <button data-src="homework" class="${source === 'homework' ? 'on' : ''}">作业</button>
            <button data-src="exam" class="${source === 'exam' ? 'on' : ''}">模拟考试</button>
          </div>
          <div class="search">
            ${ICON.search}
            <input id="hw-search" placeholder="搜索作业名称 / paper_id" autocomplete="off">
          </div>
        </div>
        <div class="hstack">
          <button class="btn" id="hw-export-all">${ICON.download} 批量导出答案册</button>
        </div>
      </div>
      <div class="hw-tabs" id="hw-tabs">
        ${HW_TABS.map(t => {
          const n = (b[t.key] || []).length;
          return `<button class="hw-tab ${state.hwTab === t.key ? 'on' : ''}" data-tab="${t.key}">${t.name}<span class="cnt ${n ? '' : 'zero'}">${n}</span></button>`;
        }).join('')}
      </div>
      <div id="hw-list"></div>`;

    const render = () => {
      const kw = $('#hw-search').value.trim().toLowerCase();
      const pool = b[state.hwTab] || [];
      const list = pool.filter(h =>
        !kw || (h.name + ' ' + (h.paper_id || '') + ' ' + (h.homework_id || '')).toLowerCase().includes(kw));
      const box = $('#hw-list');
      if (!list.length) {
        const tabName = (HW_TABS.find(t => t.key === state.hwTab) || {}).name || '';
        const anyTotal = HW_TABS.reduce((n, t) => n + (b[t.key] || []).length, 0);
        box.innerHTML = `<div class="empty"><div class="empty-art">${ICON.empty}</div>
          <h4>${anyTotal ? `「${tabName}」下没有作业` : '当前账号没有作业'}</h4>
          <p>${anyTotal ? '换个关键词，或切换上方的页签看看。'
            : '若老师刚刚布置了作业，先在官方 App 里刷新一次再回来；也可以先去题库看看公开试卷。'}</p>
          <button class="btn" onclick="setView('library')">去题库看看</button></div>`;
        return;
      }
      box.innerHTML = `<div class="row-list">` + list.map((h, i) => `
        <div class="row-item">
          <div class="row-main">
            <div class="row-title">${esc(h.name)}
              ${h.make_up ? '<span class="makeup-flag">可补交</span>' : ''}
              ${h.status ? `<span class="pill ${/已完成|完成/.test(h.status) ? 'ok' : 'warn'}">${esc(h.status)}</span>` : ''}
              ${h.group ? `<span class="pill">${esc(h.group)}</span>` : ''}
            </div>
            <div class="row-meta">
              <span>homework_id ${h.homework_id || '—'}</span><span class="sep">|</span>
              <span>paper_id ${h.paper_id || '—'}</span>
              ${h.copy_time ? `<span class="sep">|</span><span>截止 ${esc(h.copy_time)}</span>` : ''}
            </div>
          </div>
          <div class="row-actions">
            <button class="btn sm" data-act="view" data-i="${i}">${ICON.eye} 看答案</button>
            <button class="btn sm primary" data-act="solve" data-i="${i}">${ICON.zap} 自动作答</button>
          </div>
        </div>`).join('') + `</div>`;
      $$('#hw-list [data-act]').forEach(btn => btn.onclick = () => {
        const h = list[+btn.dataset.i];
        if (btn.dataset.act === 'view') openPaper(h.paper_id, h.homework_id);
        else quickSolve(h);
      });
    };
    $('#hw-search').oninput = render;
    $('#hw-export-all').onclick = doExportAll;
    $$('#hw-tabs .hw-tab').forEach(btn => btn.onclick = () => {
      state.hwTab = btn.dataset.tab;
      $$('#hw-tabs .hw-tab').forEach(x => x.classList.toggle('on', x === btn));
      render();
    });
    $$('#hw-source button').forEach(btn => btn.onclick = () => viewHomework(btn.dataset.src));
    render();
  } catch (e) {
    if (seq !== viewSeq) return;
    v.innerHTML = `<div class="empty"><div class="empty-art">${ICON.empty}</div>
      <h4>加载失败</h4><p>${esc(e.message)}</p></div>`;
  }
}

async function quickSolve(h) {
  if (!h.paper_id) { toast('该作业没有关联试卷', 'err'); return; }
  // 先知道满分和卷名，弹窗里才能把「压分」换算成分数
  let full = 0;
  try {
    const r = await api('paper', { paper_id: h.paper_id, homework_id: h.homework_id || null, source: 'auto' });
    if (r && r.paper) full = Number(r.paper.total_score) || 0;
  } catch (e) { /* 拿不到满分也不影响作答 */ }
  const mode = await solveModeDialog(h.name, full);
  if (!mode) return;
  runSolve({
    paper_id: h.paper_id, homework_id: h.homework_id,
    blank: mode.mode === 'blank', press_drop: mode.press_drop, press_target: mode.press_target,
  });
}

/* ------------------------------------------------------------- 题库 */
async function viewLibrary(vsid) {
  const v = $('#view');
  const seq = viewSeq;
  v.innerHTML = `<div class="skeleton"></div><div class="skeleton"></div>`;
  try {
    const d = await api('library', vsid ? { versionset: vsid } : {});
    if (seq !== viewSeq) return;
    state.versionsets = d.versionsets || [];
    state.papers = d.papers || [];
    const cur = vsid || (state.versionsets[0] && state.versionsets[0].id);

    v.innerHTML = `
      <div class="spread" style="margin-bottom:14px">
        <div class="hstack">
          ${state.versionsets.map(x => `<button class="btn ${String(x.id) === String(cur) ? 'primary' : 'ghost'} sm" data-vs="${x.id}">${esc(x.name || x.id)}</button>`).join('')}
        </div>
        <div class="search">
          ${ICON.search}
          <input id="lib-search" placeholder="搜索试卷名称" autocomplete="off">
        </div>
      </div>
      <div id="lib-list" class="grid-papers"></div>`;

    const render = () => {
      const kw = $('#lib-search').value.trim().toLowerCase();
      const list = state.papers.filter(p => !kw || (p.name + ' ' + (p.grade || '') + ' ' + (p.cat || '')).toLowerCase().includes(kw));
      $('#lib-list').innerHTML = list.length ? list.map(p => `
        <div class="paper-card" data-pid="${p.id}">
          <div class="name">${esc(p.name)}</div>
          <div class="meta">paper_id ${p.id}</div>
          <div class="foot">
            ${p.grade ? `<span class="pill">${esc(p.grade)}</span>` : ''}
            ${p.cat ? `<span class="pill brand">${esc(p.cat)}</span>` : ''}
            <span class="pill ok" style="margin-left:auto">含标准答案</span>
          </div>
        </div>`).join('')
        : `<div class="empty" style="grid-column:1/-1">${ICON.empty}<h4>没有匹配的试卷</h4><p>换个关键词试试。</p></div>`;
      $$('#lib-list [data-pid]').forEach(c => c.onclick = () => openPaper(+c.dataset.pid, 0));
    };
    $('#lib-search').oninput = render;
    $$('[data-vs]').forEach(b => b.onclick = () => viewLibrary(+b.dataset.vs));
    render();
  } catch (e) {
    if (seq !== viewSeq) return;
    v.innerHTML = `<div class="empty">${ICON.empty}<h4>加载失败</h4><p>${esc(e.message)}</p></div>`;
  }
}

/* ------------------------------------------------------------- 试卷详情 */
async function openPaper(paperId, homeworkId) {
  if (!paperId) { toast('该作业没有关联试卷', 'err'); return; }
  const v = $('#view');
  const seq = viewSeq;
  const from = state.view === 'paper' ? (state.paperFrom || 'homework') : state.view;
  v.innerHTML = `<div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div>`;
  try {
    // 从题库点进来的一定走公开题库接口，否则会被当成作业试卷、来源显示错
    const r = await api('paper', { paper_id: paperId, homework_id: homeworkId || null, source: homeworkId ? 'auto' : 'public' });
    const paper = r.paper;
    state.cacheInfo = r.cache || null;
    if (seq !== viewSeq) return;
    state.current = { paperId, homeworkId: homeworkId || null, paper };
    state.paperFrom = from;
    setView('paper', paper.paper_name);
  } catch (e) {
    if (seq !== viewSeq) return;
    v.innerHTML = `<div class="empty">${ICON.empty}<h4>无法打开试卷</h4><p>${esc(e.message)}</p>
      <button class="btn" onclick="setView('homework')">返回</button></div>`;
  }
}

function renderPaper() {
  const { paper } = state.current;
  const pl = paper.plan || {};
  const v = $('#view');

  $('#topbar-extra').innerHTML = `
    <button class="btn sm ghost" id="p-back">${ICON.back} 返回</button>
    <button class="btn sm ghost" id="p-sheet">${ICON.table} 答案速查</button>
    <button class="btn sm ghost" id="p-print">${ICON.print} 打印</button>
    <button class="btn sm ghost" id="p-md">${ICON.download} MD</button>
    <button class="btn sm ghost" id="p-html">${ICON.download} HTML</button>
    <button class="btn sm primary" id="p-solve">${ICON.zap} 自动作答并提交</button>
    <button class="btn sm ghost" id="p-blank">交白卷（0 分）</button>`;

  v.innerHTML = `
    <div class="paper-layout">
      <aside class="toc">
        <div class="toc-title">题目目录</div>
        <div id="toc-list"></div>
      </aside>
      <div>
        <div class="card" style="margin-bottom:16px">
          <div class="spread">
            <div>
              <h3 style="font-size:17px">${esc(paper.paper_name)}</h3>
              <div class="hstack small muted" style="margin-top:8px">
                <span class="pill">paper_id ${paper.paper_id}</span>
                ${paper.cat ? `<span class="pill">${esc(paper.cat)}</span>` : ''}
                <span class="pill">满分 ${paper.total_score}</span>
                <span class="pill ok">可自动作答 ${pl.auto_items ?? 0}</span>
                <span class="pill warn">需真人录音 ${pl.manual_items ?? 0}</span>
                ${state.cacheInfo && state.cacheInfo.hits ? `<span class="pill brand">答案库命中 ${state.cacheInfo.hits} 题</span>` : ''}
                ${paper.source ? `<span class="pill brand">来源 ${paper.source === 'homework' ? '作业' : '公开题库'}</span>` : ''}
              </div>
              <div class="hstack" style="margin-top:12px">
                <button class="btn sm" id="p-score">查看成绩</button>
                <button class="btn sm" id="p-solve2">${ICON.zap} 自动作答并提交</button>
              </div>
              <div class="score-card" id="score-card" hidden></div>
            </div>
          </div>
        </div>
        <div id="groups"></div>
      </div>
    </div>`;

  // 题组
  $('#groups').innerHTML = paper.groups.map((g, gi) => `
    <section class="qgroup" id="g${gi + 1}">
      <h3>${esc(g.title || '题组')}<span class="cnt">${g.infos.reduce((n, i) => n + i.items.length, 0)} 题</span></h3>
      ${g.content ? `<div class="qdesc">${esc(g.content)}</div>` : ''}
      ${g.infos.map(i => `
        <div class="qcard">
          <div class="hstack" style="margin-bottom:4px">
            <b>${esc(i.content || i.type_name)}</b>
            <span class="pill">${esc(i.type_name)}</span>
            ${/回答|转述|朗读|模仿|句子|单词/.test(i.type_name) ? '<span class="pill warn">需真人录音</span>' : ''}
          </div>
          ${i.audio ? `<div class="audio-bar">${ICON.audio}<audio controls preload="none" src="${esc(i.audio)}"></audio></div>` : ''}
          ${i.tapescripts ? `<details open><summary>${/朗读/.test(i.type_name) ? '朗读文本' : '听力原文'}</summary><div class="script">${esc(i.tapescripts)}</div></details>` : ''}
          ${(i.ref_text && i.ref_text !== i.tapescripts) ? `<details><summary>参考文本</summary><div class="ref">${esc(i.ref_text)}</div></details>` : ''}
          ${i.speak_text ? `<details class="voice"><summary>🎙 将合成这段录音（${i.speak_text.length} 字）</summary>
            <div class="ref" style="margin-top:8px">${esc(i.speak_text)}</div></details>` : ''}
          ${i.items.map(it => `
            <div style="margin-top:12px;padding-top:12px;border-top:1px dashed var(--line-soft)">
              <div class="qcard-head">
                <div class="stem">${esc(it.content || (it.sort + '.'))}</div>
                ${it.score ? `<div class="score">${it.score} 分</div>` : ''}
              </div>
              ${it.standard ? `<div class="answer-line">${ICON.check} 标准答案：${esc(it.standard)}${it.from_cache ? ' <span class="pill brand">来自本机答案库</span>' : ''}</div>` : ''}
              ${it.answers.length ? `<div class="opts">${it.answers.map(a => `
                <div class="opt ${a.is_right ? 'right' : ''}">
                  <span class="mark">${a.is_right ? '★' : '·'}</span>
                  <span>${esc(a.content)}</span>
                </div>`).join('')}</div>` : ''}
              ${(!it.standard && it.reference) ? `<div class="ref">参考答案：${esc(it.reference)}</div>` : ''}
            </div>`).join('')}
        </div>`).join('')}
    </section>`).join('');

  // 目录
  const toc = $('#toc-list');
  toc.innerHTML = paper.outline.map((o, i) =>
    `<a href="#g${i + 1}" data-g="${i + 1}"><span>${esc(o.title)}</span><span class="n">${o.items}</span></a>`).join('');
  $$('#toc-list a').forEach(a => a.onclick = e => {
    e.preventDefault();
    const t = $('#' + a.dataset.g);
    if (t) t.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });

  // 滚动高亮
  const spy = new IntersectionObserver(es => {
    es.forEach(en => {
      if (en.isIntersecting) {
        $$('#toc-list a').forEach(a => a.classList.toggle('on', a.dataset.g === en.target.id.slice(1)));
      }
    });
  }, { rootMargin: '-84px 0px -70% 0px' });
  $$('.qgroup').forEach(s => spy.observe(s));

  $('#p-back').onclick = () => setView(state.paperFrom || (state.profile ? 'homework' : 'home'));
  $('#p-print').onclick = () => window.print();
  $('#p-sheet').onclick = () => openSheet(paper);
  $('#p-md').onclick = () => doExport('md');
  $('#p-html').onclick = () => doExport('html');
  $('#p-solve').onclick = doSolve;
  $('#p-solve2').onclick = doSolve;
  $('#p-blank').onclick = async () => {
    if (!await confirmDialog('交白卷（0 分）',
      '这份试卷的每一道题都会提交空白内容，服务端会记 0 分。\n如果之前已经提交过，这次提交会覆盖之前的成绩。\n提交过程中会显示进度条。', '提交白卷')) return;
    const c = state.current;
    if (!c) return;
    runSolve({ paper_id: c.paperId, homework_id: c.homeworkId, blank: true, press: 0 });
  };
  $('#p-score').onclick = async () => {
    toast('正在获取成绩…');
    const rep = await loadScore();
    if (!rep) toast('暂时取不到成绩（可能还没有作答记录）', 'warn');
    else toast(`成绩 ${rep.total}/${rep.full}`, 'ok');
  };
  loadScore(true);
  window.scrollTo({ top: 0 });
}

/* ------------------------------------------------------------- 答案速查抽屉 */
function openSheet(paper) {
  const rows = paper.sheet || [];
  $('#drawer-title').textContent = `答案速查 · ${paper.paper_name}`;
  $('#drawer-body').innerHTML = rows.length ? `
    <table class="sheet-table">
      <thead><tr><th>题号</th><th>题型</th><th>答案</th></tr></thead>
      <tbody>${rows.map(r => `
        <tr><td class="k">第 ${r.no} 题</td>
            <td class="faint small">${esc(r.group === r.type ? r.group : r.group + ' · ' + r.type)}</td>
            <td class="a">${esc(r.answer || '—')}</td></tr>`).join('')}
      </tbody>
    </table>` : '<div class="empty">暂无答案数据</div>';
  $('#drawer').classList.add('open');
  $('#scrim').classList.add('on');
  $('#drawer-copy').onclick = async () => {
    const text = rows.map(r => `第${r.no}题（${r.group}）：${r.answer || '—'}`).join('\n');
    // 桌面版里 file:// 下 navigator.clipboard 用不了，走主进程的系统剪贴板
    const bridge = window.yhNative;
    if (bridge && bridge.clipboardWrite) {
      try {
        await bridge.clipboardWrite(text);
        toast('已复制全部答案', 'ok');
        return;
      } catch (e) { /* 落到下面的兜底 */ }
    }
    try {
      await navigator.clipboard.writeText(text);
      toast('已复制全部答案', 'ok');
    } catch (e) {
      toast('复制失败，请手动选择', 'err');
    }
  };
}

/* ------------------------------------------------------------- 作答 / 导出 */
/** 作答方式：正常作答 / 压分作答（按分）/ 交白卷。返回 { mode, press_drop, press_target }，取消返回 false。 */
function solveModeDialog(paperName, fullScore) {
  const full = Number(fullScore) || 0;
  const html = `
    <div class="stack">
      <div class="small muted">${paperName ? '《' + esc(paperName) + '》' : ''}这次要怎么做？${full ? '（满分 ' + full + ' 分）' : ''}</div>
      <label class="switch"><input type="radio" name="yh-mode" value="normal" checked>
        正常作答：客观题填标准答案，口语题合成录音交给优题网评分</label>
      <label class="switch"><input type="radio" name="yh-mode" value="press">
        压分作答：按分数少拿一点，让成绩低一些</label>
      <div id="yh-press-box" class="small muted" style="display:none">
        <div style="margin:6px 0">
          少拿
          <input id="yh-press-drop" type="number" min="0" step="0.5" value="3" style="width:80px;padding:4px 8px">
          分
          ${full ? '<span class="faint" id="yh-press-est"></span>' : ''}
        </div>
        <div style="margin:6px 0">
          或者压到
          <input id="yh-press-target" type="number" min="0" step="0.5" placeholder="目标总分" style="width:80px;padding:4px 8px">
          分（填了优先按这个算）
        </div>
        <div class="faint">会挑分值加起来最接近的那几道题留空；口语题则是改成不录音（该题记 0 分）。</div>
      </div>
      <label class="switch"><input type="radio" name="yh-mode" value="blank">
        交白卷：所有题都提交空白内容，这份成绩记 0 分</label>
      <div class="faint small">提交过程中会显示进度条，完成后会回读服务端记录并显示成绩。</div>
    </div>`;
  const p = optionDialog('自动作答并提交', html, '开始', () => {
    const m = ($('input[name="yh-mode"]:checked') || {}).value || 'normal';
    const drop = parseFloat(($('#yh-press-drop') || {}).value || '0') || 0;
    const tgt = parseFloat(($('#yh-press-target') || {}).value || '0') || 0;
    return {
      mode: m,
      press_drop: m === 'press' ? Math.max(0, drop) : 0,
      press_target: m === 'press' ? Math.max(0, tgt) : 0,
    };
  });
  const sync = () => {
    const box = $('#yh-press-box');
    if (!box) return;
    const cur = ($('input[name="yh-mode"]:checked') || {}).value;
    box.style.display = cur === 'press' ? '' : 'none';
    estimate();
  };
  const estimate = () => {
    const tip = $('#yh-press-est');
    if (!tip || !full) return;
    const tgt = parseFloat(($('#yh-press-target') || {}).value || '0') || 0;
    const drop = parseFloat(($('#yh-press-drop') || {}).value || '0') || 0;
    const left = tgt > 0 ? tgt : Math.max(0, full - drop);
    tip.textContent = '预计最后拿 ' + left + ' 分左右';
  };
  $$('input[name="yh-mode"]').forEach(r => r.onchange = sync);
  const dropInput = $('#yh-press-drop');
  const tgtInput = $('#yh-press-target');
  if (dropInput) dropInput.oninput = estimate;
  if (tgtInput) tgtInput.oninput = estimate;
  sync();
  return p;
}

async function doSolve() {
  const c = state.current;
  if (!c) return;
  const mode = await solveModeDialog(c.paper ? c.paper.paper_name : '', c.paper ? c.paper.total_score : 0);
  if (!mode) return;
  runSolve({
    paper_id: c.paperId, homework_id: c.homeworkId,
    blank: mode.mode === 'blank', press_drop: mode.press_drop, press_target: mode.press_target,
  });
}

/* ------------------------------------------------------------- 提交进度 */
/* 后台跑完整条链路（合成语音 → 提交 → 回读 → 取分），界面只负责回显进度。
   整条链路要 1～3 分钟，没有进度条就会像「卡死」，所以进度必须来自服务端。 */
const PHASE_LABEL = {
  start: '准备中', prepare: '读取试卷', check: '校验作业',
  voice: '合成语音并评分', submit: '提交作答', verify: '核对服务端记录', report: '获取成绩',
};
let solveJobId = null;
const sleep = ms => new Promise(r => setTimeout(r, ms));

function openProgress(jobId) {
  solveJobId = jobId;
  $('#progress-title').textContent = '正在提交';
  $('#progress-fill').style.width = '0%';
  $('#progress-msg').textContent = '正在启动…';
  $('#progress-step').textContent = '';
  $('#progress').hidden = false;
}
function closeProgress() {
  $('#progress').hidden = true;
  solveJobId = null;
}
function updateProgress(s) {
  const pct = Math.max(0, Math.min(100, Math.round(s.percent || 0)));
  $('#progress-fill').style.width = pct + '%';
  $('#progress-msg').textContent = s.message || '';
  const label = PHASE_LABEL[s.phase] || '处理中';
  const cnt = s.total ? ' ' + s.cur + '/' + s.total : '';
  $('#progress-step').textContent = label + cnt + '　·　' + pct + '%　·　已用 ' + (s.elapsed || 0) + 's';
}

/* 起一个后台提交任务并盯着进度直到出结果 */
async function runSolve(opts) {
  if (state.busy) { toast('已有提交在进行，请稍候', 'err'); return; }
  state.busy = true;
  try {
    const j = await api('solve_start', {
      paper_id: opts.paper_id, homework_id: opts.homework_id, submit: true,
      use_voice: state.tts.useVoice,
      blank: !!opts.blank, press_drop: opts.press_drop || 0, press_target: opts.press_target || 0 });
    openProgress(j.job_id);
    await pollSolve(j.job_id);
  } catch (e) {
    closeProgress();
    showSolveError(e.message);
  } finally {
    state.busy = false;
  }
}

async function pollSolve(jobId) {
  const t0 = Date.now();
  for (;;) {
    await sleep(600);
    let s;
    try { s = await api('solve_status', { job_id: jobId }); }
    catch (e) { closeProgress(); showSolveError(e.message); return; }
    updateProgress(s);
    if (s.state === 'done') {
      closeProgress();
      showSubmitResult(s.result || {});
      if (state.current) loadScore(true);
      if (state.view === 'homework') viewHomework();
      return;
    }
    if (s.state === 'error') { closeProgress(); showSolveError(s.error || '提交失败'); return; }
    if (s.state === 'cancelled') { closeProgress(); toast('已取消本次提交', 'err'); return; }
    if (Date.now() - t0 > 20 * 60 * 1000) {
      closeProgress();
      toast('等待超时，请到「我的作业」查看成绩', 'err');
      return;
    }
  }
}

/* 提交失败必须在弹窗里说清楚，不能只弹一条一闪而过的提示 */
function showSolveError(msg) {
  $('#modal-title').textContent = '提交失败';
  const mt = $('#modal-text');
  mt.style.whiteSpace = 'normal';
  mt.innerHTML = '<div class="alert danger"><b>没能完成提交</b><br>' + esc(msg || '未知错误') + '</div>'
    + '<span class="faint small">提交接口没有返回失败回执时，作业可能仍是「未完成」，可以稍后再提交一次。</span>';
  $('#modal-ok').textContent = '知道了';
  $('#modal').classList.add('wide');
  $('#modal').classList.add('on');
  $('#scrim').classList.add('on');
  toast(msg || '提交失败', 'err');
}

/* 提交结果面板：得分 + 逐题组状态 + 口语题明细 + 回读复查 */
function showSubmitResult(r) {
  r = r || {};
  const rep = r.report || null;
  const ver = r.verified || {};
  const recs = r.records || [];
  const voice = r.voice || [];
  const okCount = recs.filter(x => x.ok).length;
  const total = recs.length;
  const pct = (rep && rep.full) ? Math.round((rep.total / rep.full) * 1000) / 10 : null;

  let html = '';

  if (rep) {
    const p1 = rep.total ?? '—';
    const p2 = rep.full ?? '—';
    const p3 = pct !== null ? ' · ' + pct + '%' : '';
    html += '<div class="stat-grid" style="margin-bottom:14px">'
      + '<div class="stat ok"><b>' + p1 + '</b><span>本次得分</span></div>'
      + '<div class="stat"><b>' + p2 + '</b><span>满分' + p3 + '</span></div></div>';
    if (rep.types && rep.types.length) {
      html += '<table class="sheet-table" style="margin-bottom:14px">'
        + '<thead><tr><th>题型</th><th>得分</th><th>满分</th></tr></thead><tbody>'
        + rep.types.map(t => '<tr><td>' + esc(t.name) + '</td><td class="k">' + t.total
          + '</td><td class="faint">/ ' + t.full + '</td></tr>').join('')
        + '</tbody></table>';
    }
    const meta = [];
    if (rep.score_id) meta.push('成绩单号 ' + rep.score_id);
    if (rep.time_start) meta.push('开始 ' + rep.time_start);
    if (rep.time_end) meta.push('交卷 ' + rep.time_end);
    if (meta.length) {
      html += '<div class="faint small mono" style="margin-bottom:14px">'
        + esc(meta.join('　')) + '</div>';
    }
  } else if (r.report_error) {
    html += '<div class="alert warn"><b>暂时取不到成绩</b><br>' + esc(r.report_error)
      + '<br><span class="faint small">提交没有收到失败回执，但请稍后点「查看成绩」再确认一次。</span></div>';
  }

  if (voice.length) {
    html += '<div class="voice-list">'
      + voice.map(v => '<div class="voice-row"><span class="v-type">' + esc(v.type || '口语题')
        + '</span><span class="v-text faint small">'
        + esc(String(v.text || '').slice(0, 36))
        + '</span><span class="v-score mono">' + (v.score ?? '—') + '</span></div>').join('')
      + '</div>';
  }

  const voiceBad = voice.filter(v => v.score === null || v.score === undefined || v.error);
  if (voiceBad.length) {
    html += '<div class="alert warn" style="margin-top:12px"><b>' + voiceBad.length + ' 道口语题没合成出语音</b><br>'
      + '这台设备上的语音合成没成功，这些题按 0 分记。换网络或换个时间再试一次就行。<br>'
      + '<span class="faint small">' + esc(voiceBad[0].error || '') + '</span></div>';
  }

  const sum = r.summary || {};
  if (sum && sum.pressed_items) {
    html += '<div class="alert warn" style="margin-bottom:12px"><b>这次是压分作答</b><br>'
      + '按要求少拿了约 ' + (sum.pressed_points ?? 0) + ' 分（目标约 ' + (sum.pressed_target ?? 0) + ' 分），'
      + '故意留空了 ' + (sum.pressed_items ?? 0) + ' 道题。</div>';
  }

  if (recs.length) {
    html += '<details open style="margin-top:6px"><summary>提交明细（成功 ' + okCount + '/' + total
      + ' 个题组）</summary><table class="sheet-table">'
      + '<thead><tr><th>题组</th><th>内容</th><th>状态</th></tr></thead><tbody>'
      + recs.map(x => {
        const name = (x.group && x.group !== x.type) ? x.group : (x.type || x.group || '');
        const what = x.items + ' 题' + (x.has_sound ? ' · 有录音' : x.answered ? ' · 有答案' : ' · 空白');
        return '<tr><td>' + esc(name) + '</td><td class="small faint">' + what
          + '</td><td class="' + (x.ok ? 'a' : '') + '">'
          + (x.ok ? '已提交' : esc(x.error || '失败')) + '</td></tr>';
      }).join('')
      + '</tbody></table></details>';
  }

  if (ver && ver.checked !== undefined) {
    const done = ver.done || 0;
    const tot = ver.total || 0;
    const ok = tot > 0 && done >= tot;
    const scored = !!(rep && (rep.total || 0) > 0);
    const cls = ver.checked ? (ok ? 'ok' : (done === 0 && scored ? '' : 'warn')) : '';
    const note = (done === 0 && scored)
      ? '优题网没有逐题返回作答标记，但成绩单已经生成，说明作答已被记录。'
      : (ver.note || '');
    html += '<div class="alert ' + cls + '" style="margin-top:12px"><b>'
      + (ver.checked ? '已和优题网核对过作答记录' : '暂时无法核对作答记录') + '</b><br>' + esc(note)
      + (ver.checked && done > 0 ? '<br><span class="mono">优题网记录为已作答：' + done + ' / ' + tot + ' 题</span>' : '')
      + '</div>';
  }

  if (r.homework_check && r.homework_check.checked && !r.homework_check.ok) {
    html += '<div class="alert danger" style="margin-top:12px"><b>作业归属不一致</b><br>'
      + esc(r.homework_check.message) + '</div>';
  }
  if (r.notes && r.notes.length) {
    html += '<div class="alert" style="margin-top:12px"><b>提示</b><br>'
      + r.notes.map(esc).join('<br>') + '</div>';
  }
  if (r.errors && r.errors.length) {
    html += '<div class="alert danger" style="margin-top:12px"><b>有 ' + r.errors.length + ' 处问题</b><br>'
      + r.errors.map(esc).join('<br>') + '</div>';
  }

  $('#modal-title').textContent = rep ? ('提交完成 · ' + rep.total + '/' + rep.full + ' 分') : '提交完成';
  $('#modal').classList.add('wide');
  const mt = $('#modal-text');
  mt.style.whiteSpace = 'normal';
  mt.innerHTML = html;
  $('#modal-ok').textContent = '知道了';
  $('#modal').classList.add('on');
  $('#scrim').classList.add('on');
  toast(rep ? ('已提交 ' + okCount + '/' + total + ' 个题组，成绩 ' + rep.total + '/' + rep.full)
            : ('已提交 ' + okCount + '/' + total + ' 个题组'), 'ok');
}

/* 取成绩（试卷页成绩卡 / 刷新成绩） */
async function loadScore(silent) {
  const c = state.current;
  if (!c) return null;
  try {
    const r = await api('report', { paper_id: c.paperId, homework_id: c.homeworkId });
    const el = $('#score-card');
    if (el && r.report) {
      const rep = r.report;
      el.hidden = false;
      el.innerHTML = `<div class="score-num">${rep.total ?? '—'}<span>/ ${rep.full ?? '—'}</span></div>
        <div class="score-meta">
          <div>${rep.types && rep.types.length
            ? rep.types.map(t => `${esc(t.name)} ${t.total}/${t.full}`).join('　')
            : '暂无分题型明细'}</div>
          ${rep.time_end ? `<div class="faint">最近交卷 ${esc(rep.time_end)}${rep.score_id ? '　单号 ' + esc(rep.score_id) : ''}</div>` : ''}
        </div>`;
    }
    return r.report || null;
  } catch (e) {
    if (!silent) toast(e.message, 'err');
    return null;
  }
}

async function doExport(fmt) {
  const c = state.current;
  if (!c) return;
  try {
    const r = await api('export', { paper_id: c.paperId, homework_id: c.homeworkId, format: fmt });
    download(r.content, `优题答案_${c.paperId}.${fmt === 'md' ? 'md' : fmt}`);
    toast('已导出', 'ok');
  } catch (e) { toast(e.message, 'err'); }
}

async function doExportAll() {
  if (!await confirmDialog('批量导出答案册',
      '会依次拉取你所有作业对应的试卷，合并导出成一本答案册。\n作业较多时需要等待一会儿。', '开始导出')) return;
  toast('正在汇总作业试卷，请稍候…');
  try {
    const r = await api('export_all', { format: 'html', cat: state.hwCat || 'homework' });
    download(r.content, '优题网作业答案册.html');
    let msg = `已导出 ${r.count} 份试卷`;
    if (r.skipped && r.skipped.length) msg += `（${r.skipped.length} 份跳过）`;
    toast(msg, 'ok');
  } catch (e) { toast(e.message, 'err'); }
}

function download(content, filename) {
  const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

/* ------------------------------------------------------------- 语音状态 */
/* 界面只说人话：引擎代号、安装命令、命令行参数一律不出现 */
async function loadTts() {
  try {
    const d = await api('doctor');
    state.tts.ready = !!d.ready;
  } catch (e) {
    state.tts.ready = false;
  }
  refreshTtsBadge();
}

function refreshTtsBadge() {
  const el = $('#tts-badge');
  if (!el) return;
  const on = state.tts.useVoice && state.tts.ready;
  el.hidden = false;
  el.className = 'chip';
  el.innerHTML = `<span class="dot ${on ? '' : 'off'}"></span>` +
    `<span>${on ? '语音评分已就绪' : (state.tts.ready ? '语音评分已关闭' : '语音评分不可用')}</span>`;
}

/* ------------------------------------------------------------- 设置 */
function viewSettings() {
  const p = state.profile || {};
  $('#view').innerHTML = `
    <div class="card">
      <h3>账号</h3>
      <div class="desc">登录信息只保存在这台电脑上，不会发给任何第三方。</div>
      <div class="stat-grid">
        <div class="stat"><b style="font-size:18px">${esc(p.name || '—')}</b><span>姓名</span></div>
        <div class="stat"><b style="font-size:18px">${esc(p.phone || '—')}</b><span>账号</span></div>
        <div class="stat"><b style="font-size:18px">${esc(p.school || '—')}</b><span>学校</span></div>
        <div class="stat"><b style="font-size:18px">${esc(p.classes || '—')}</b><span>班级</span></div>
      </div>
      <div class="btn-group" style="margin-top:16px">
        <button class="btn ghost" id="s-logout">${ICON.logout} 退出登录</button>
      </div>
    </div>

    <div class="card">
      <h3>语音评分</h3>
      <div class="desc">口语题（听后回答 / 听后转述 / 朗读短文）需要上传录音才能得分。
        工具会先把参考文本合成为标准音频，再交给优题网官方评分服务打分。</div>
      <label class="switch" style="margin-bottom:12px">
        <input type="checkbox" id="tts-on" ${state.tts.useVoice ? 'checked' : ''}>
        自动合成语音并提交（默认开启）
      </label>
      <div class="faint small" id="tts-state"></div>
      <div class="btn-group" style="margin-top:12px">
        <button class="btn ghost" id="tts-test">试一下能不能合成语音</button>
      </div>
      <div class="faint small" style="margin-top:8px">这一步不通过的话，口语题会按 0 分记。</div>
    </div>

    <div class="card">
      <h3>本机答案库</h3>
      <div class="desc">做过的题会把「题目 → 答案」记在这台电脑上；以后遇到题目完全一样的题（哪怕换了账号）直接复用记住的答案。</div>
      <div class="faint small" id="cache-state">正在读取…</div>
      <div class="btn-group" style="margin-top:12px">
        <button class="btn ghost" id="cache-clear">清空答案库</button>
      </div>
    </div>

    <div class="card">
      <h3>外观</h3>
      <div class="desc">界面主题会保存在浏览器本地。</div>
      <div class="btn-group">
        <button class="btn" data-theme-set="dark">深色</button>
        <button class="btn" data-theme-set="light">浅色</button>
      </div>
    </div>

    <div class="card">
      <h3>快捷键</h3>
      <div class="desc">在任意页面可用。</div>
      <div class="stack small">
        <div class="spread"><span>打开搜索框</span><span class="kbd">/</span></div>
        <div class="spread"><span>切换主题</span><span class="kbd">T</span></div>
        <div class="spread"><span>关闭弹层 / 抽屉</span><span class="kbd">Esc</span></div>
        <div class="spread"><span>刷新当前数据</span><span class="kbd">R</span></div>
      </div>
    </div>

    <div class="card">
      <h3>账号保存在哪里</h3>
      <div class="desc">你在这里登录的优题网账号，凭证只保存在这台设备的浏览器里；
        程序只在内存里记一个会话，关掉就失效，不会写成文件。</div>
      <div class="faint small" style="margin-top:8px">勾了「记住我」时，账号和密码会存在这台设备的浏览器本地存储里，只有这台设备能用。</div>
    </div>

    <div class="card">
      <h3>关于</h3>
      <div class="desc">优题助手 · 只通过优题网公开的学生端接口工作，不修改官方应用、不绕过任何权限控制。</div>
      <div class="small muted">你的账号数据始终留在本机，语音评分由优题网自己的服务完成。</div>
    </div>`;

  // 语音状态：只说能不能用，不暴露实现细节
  const st = $('#tts-state');
  if (st) {
    st.textContent = state.tts.ready
      ? '语音功能已经准备好了，不用另外安装任何东西。'
      : '语音功能暂时不可用，口语题可能无法得分。';
  }
  $('#tts-on').onchange = e => { state.tts.useVoice = e.target.checked; saveTtsPrefs({ useVoice: e.target.checked }); refreshTtsBadge(); };

  // 语音自测：真跑一次合成，通不通当场就知道（界面只说人话）
  const ttsTest = $('#tts-test');
  if (ttsTest) ttsTest.onclick = async () => {
    const label = ttsTest.textContent;
    ttsTest.disabled = true;
    ttsTest.textContent = '正在试…';
    try {
      const d = await api('voice_test', { text: 'Hello, this is a test.' });
      if (d && d.ok) {
        state.tts.ready = true;
        toast('语音合成正常，口语题可以自动评分', 'ok');
      } else {
        state.tts.ready = false;
        toast('语音合成没成功：' + ((d && d.error) || '未知原因'), 'err');
      }
    } catch (e) {
      state.tts.ready = false;
      toast('语音合成没成功：' + (e && e.message ? e.message : e), 'err');
    } finally {
      refreshTtsBadge();
      ttsTest.disabled = false;
      ttsTest.textContent = label;
    }
  };

  // 答案库统计与清理
  api('cache_stats').then(d => {
    const el = $('#cache-state');
    if (!el) return;
    el.textContent = '已记住 ' + (d.total || 0) + ' 道题（其中 ' + (d.with_answer || 0) + ' 道有客观题答案）';
  }).catch(() => {
    const el = $('#cache-state');
    if (el) el.textContent = '答案库读取失败';
  });
  const cacheClear = $('#cache-clear');
  if (cacheClear) cacheClear.onclick = async () => {
    if (!await confirmDialog('清空答案库', '会删掉这台电脑上记住的所有题目与答案；清空后要重新做过才会再记上。', '清空')) return;
    try { await api('cache_clear'); toast('答案库已清空', 'ok'); viewSettings(); }
    catch (e) { toast(e.message, 'err'); }
  };

  $$('[data-theme-set]').forEach(b => b.onclick = () => { applyTheme(b.dataset.themeSet); viewSettings(); });
  $('#s-logout').onclick = async () => {
    if (!await confirmDialog('退出登录', '将退出当前账号，并清除这台设备上保存的登录信息。', '退出')) return;
    try { await api('logout'); } catch (e) { /* 已经退出就算了 */ }
    clearSession(); toast('已退出登录', 'ok'); restoreSession();
  };

  // 直接从登录页或启动占位点进设置时，账号资料可能还没拉过，补拉一次
  if (!state.profile) {
    api('profile').then(r => {
      if (state.view === 'settings' && r && r.profile) { state.profile = r.profile; viewSettings(); }
    }).catch(() => { /* 没登录就不显示 */ });
  }
}

/* ------------------------------------------------------------- 快捷键 */
document.addEventListener('keydown', e => {
  const tag = (e.target.tagName || '').toLowerCase();
  const typing = tag === 'input' || tag === 'textarea';
  if (e.key === 'Escape') {
    if ($('#modal').classList.contains('on')) closeModal(false);
    else if ($('#drawer').classList.contains('open')) {
      $('#drawer').classList.remove('open'); $('#scrim').classList.remove('on');
    }
    return;
  }
  if (typing) return;
  if (e.key === '/') {
    const s = $('#hw-search, #lib-search');
    if (s) { e.preventDefault(); s.focus(); s.select(); }
  } else if (e.key === 't' || e.key === 'T') {
    applyTheme(document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
  } else if (e.key === 'r' || e.key === 'R') {
    setView(state.view);
  }
});

/* ------------------------------------------------------------- 启动 */
/** 读取本机会话状态：已登录就直接进首页，否则回登录页（并预填账号）。 */
async function restoreSession() {
  let s = null;
  try {
    s = await api('session');
  } catch (e) {
    // 服务要访问令牌但没带上：把引导卡亮出来，让人把令牌填进去
    if (/令牌/.test(e.message || '')) {
      showConnect(true, '这个服务需要访问令牌才能用。把令牌填在下面就能连上。', '需要访问令牌');
      return;
    }
  }
  state.owner = !!(s && s.owner);
  state.account = (s && s.account) || '';
  if (s && s.logged_in) { setView('home'); return; }
  if (state.loginTouched) return;   // 用户已经在填账号了，别覆盖他输入的东西
  const cred = loadCred();
  viewLogin((s && s.account) || (cred && cred.account) || '',
            !!(cred && cred.password));
}

const _prefs = ttsPrefs();
// 以前存过引擎名、音色、自定义命令，现在界面上都不用了，只留「要不要合成语音」这一项
state.tts.useVoice = _prefs.useVoice !== false;
try { localStorage.removeItem('yh-tts'); } catch (e) { /* 忽略 */ }
saveTtsPrefs({});
// 恢复登录状态要联网校验（手机上要一秒往上）。本机没有登录记录时先把登录页画出来，
// 别让屏幕白着；联网校验放到后台做，确认还有效再切到首页。
(async () => {
  let acct = '';
  let hasPwd = false;
  try {
    const c = await yh.cred.get();          // 本机加密保存的账号（桌面版）
    if (c && c.account) { acct = c.account; hasPwd = !!(c && c.password); }
  } catch (e) { /* 忽略 */ }
  const cred = loadCred();
  if (!acct && cred && cred.account) { acct = cred.account; hasPwd = hasPwd || !!(cred && cred.password); }
  let sid = '';
  try { sid = localStorage.getItem('yh-sid') || ''; } catch (e) { /* 忽略 */ }
  if (acct || sid) {
    // 本机有登录记录：先占位，联网确认后直接进首页
    if (state.view === 'login') {
      try { $('#view').innerHTML = '<div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div>'; } catch (e) { /* 忽略 */ }
    }
    return;
  }
  // 什么都没有：登录页立刻画出来，不等联网
  if (state.view === 'login') viewLogin(acct, hasPwd);
})();
loadTts();
if (yh.platform === 'android') {
  // 手机上界面和服务就在同一个程序里，不必去别处找（省掉几次无谓的联网探测）
  restoreSession();
} else {
  connectService().then(info => {
    if (info) restoreSession();
    else showConnect(true);
  });
}
