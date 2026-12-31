/**
 * Electron 主进程：窗口、开机自启、配置加密存储、在线语音代理。
 *
 * 界面本身跑在渲染进程里（和安卓版共用同一套核心代码），主进程只负责
 * 几件渲染进程做不了的事：改 UA、加密保存口令、跑语音合成、系统语音。
 */

import { app, BrowserWindow, clipboard, ipcMain, Menu, safeStorage, session, shell } from 'electron';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import fsp from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import WebSocket from 'ws';

import { APP_UA } from '../core/net';
import { DEFAULT_VOICE, EDGE_HEADERS, TtsSocket, buildEdgeUrl, buildSpeechConfig, buildSsmlRequest } from '../core/edgeTts';

const isDev = !app.isPackaged;
let mainWindow: BrowserWindow | null = null;

function configPath(): string {
  return path.join(app.getPath('userData'), 'config.json');
}

async function readConfig(): Promise<any> {
  let raw = '';
  try {
    raw = await fsp.readFile(configPath(), 'utf8');
  } catch (e) {
    return {};
  }
  let data: any = {};
  try {
    data = JSON.parse(raw);
  } catch (e) {
    return {};
  }
  for (const key of ['password', 'authorization']) {
    const enc = data[key + '_enc'];
    if (enc) {
      try {
        // 注意：异步解密返回的是 { shouldReEncrypt, result }，不是字符串本身。
        const out: any = await safeStorage.decryptStringAsync(Buffer.from(enc, 'base64'));
        const text = typeof out === 'string' ? out : out && typeof out.result === 'string' ? out.result : '';
        data[key] = text;
        delete data[key + '_enc'];
      } catch (e) {
        data[key] = '';
      }
    }
  }
  return data;
}

async function writeConfig(patch: any): Promise<void> {
  const cur = await readConfig();
  const next = Object.assign({}, cur, patch || {});
  const out: any = Object.assign({}, next);
  for (const key of ['password', 'authorization']) {
    const val = next[key];
    if (!val) {
      delete out[key];
      delete out[key + '_enc'];
      continue;
    }
    if (await safeStorage.isAsyncEncryptionAvailable()) {
      out[key + '_enc'] = (await safeStorage.encryptStringAsync(val)).toString('base64');
      out[key] = '';
    }
  }
  await fsp.mkdir(path.dirname(configPath()), { recursive: true });
  await fsp.writeFile(configPath(), JSON.stringify(out, null, 2), 'utf8');
}

/** 本机答案库：题与答案的对应关系，存明文 JSON 即可（只是题目内容，不是账号信息）。 */
function cachePath(): string {
  return path.join(app.getPath('userData'), 'answer-cache.json');
}

async function readCache(): Promise<any[]> {
  try {
    const raw = await fsp.readFile(cachePath(), 'utf8');
    const arr = JSON.parse(raw);
    return Array.isArray(arr) ? arr : [];
  } catch (e) {
    return [];
  }
}

async function writeCache(entries: any[]): Promise<void> {
  await fsp.mkdir(path.dirname(cachePath()), { recursive: true });
  await fsp.writeFile(cachePath(), JSON.stringify(Array.isArray(entries) ? entries : []), 'utf8');
}

async function clearCache(): Promise<void> {
  try {
    await fsp.unlink(cachePath());
  } catch (e) {
    /* 忽略 */
  }
}

async function clearConfig(): Promise<void> {
  try {
    await fsp.unlink(configPath());
  } catch (e) {
    /* 忽略 */
  }
}

/** 在线语音：主进程用 ws 连微软的语音服务（能自定义请求头）。 */
function edgeSynthesize(text: string, voice: string): Promise<Buffer> {
  return new Promise<Buffer>((resolve, reject) => {
    const chunks: Buffer[] = [];
    let settled = false;
    const ws = new WebSocket(buildEdgeUrl(), { headers: EDGE_HEADERS, perMessageDeflate: true });
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      try { ws.close(); } catch (e) { /* 忽略 */ }
      reject(new Error('在线语音合成超时（网络不通）'));
    }, 45000);
    const finish = (err: Error | null) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      try { ws.close(); } catch (e) { /* 忽略 */ }
      if (err) {
        reject(err);
        return;
      }
      resolve(Buffer.concat(chunks));
    };
    ws.on('open', () => {
      ws.send(buildSpeechConfig());
      ws.send(buildSsmlRequest(text, voice || DEFAULT_VOICE));
    });
    ws.on('message', (data: any, isBinary: boolean) => {
      if (settled) return;
      const buf = Buffer.isBuffer(data) ? data : Buffer.from(data);
      if (isBinary) {
        if (buf.length < 2) return;
        const headerLength = (buf[0] << 8) | buf[1];
        if (headerLength > buf.length) return;
        const header = buf.subarray(0, headerLength).toString('utf8');
        if (!/path:\s*audio/i.test(header)) {
          finish(new Error('语音服务端返回了非音频帧'));
          return;
        }
        const body = buf.subarray(headerLength + 2);
        if (body.length) chunks.push(Buffer.from(body));
        return;
      }
      const text2 = buf.toString('utf8');
      if (/path:\s*turn\.end/i.test(text2)) finish(null);
    });
    ws.on('error', (e: any) => finish(new Error('无法连接语音服务：' + (e && e.message ? e.message : e))));
    ws.on('close', () => {
      if (!settled) finish(new Error('语音服务连接意外断开'));
    });
  });
}

/** 系统语音：Windows 自带的 SAPI，零安装、离线可用。 */
function systemTts(text: string): Promise<Buffer> {
  if (process.platform !== 'win32') {
    return Promise.reject(new Error('当前系统没有可用的系统语音'));
  }
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'youthelper-tts-'));
  const outFile = path.join(tmpDir, 'tts.wav');
  const b64 = Buffer.from(text, 'utf8').toString('base64');
  const ps = [
    "$ErrorActionPreference='Stop';",
    'Add-Type -AssemblyName System.Speech;',
    '$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;',
    "$s.SetOutputToWaveFile('" + outFile.replace(/'/g, "''") + "');",
    '$s.Speak([System.Text.Encoding]::UTF8.GetString([System.Convert]::FromBase64String(\'' + b64 + '\')));',
    '$s.Dispose()',
  ].join('');
  return new Promise<Buffer>((resolve, reject) => {
    const child = spawn('powershell', ['-NoProfile', '-NonInteractive', '-Command', ps], {
      windowsHide: true,
    });
    let err = '';
    child.stderr.on('data', (d) => {
      err += String(d);
    });
    child.on('error', (e) => reject(new Error('系统语音失败：' + e.message)));
    child.on('close', () => {
      try {
        const buf = fs.readFileSync(outFile);
        try { fs.rmSync(tmpDir, { recursive: true, force: true }); } catch (e) { /* 忽略 */ }
        if (buf.length < 1024) {
          reject(new Error('系统语音没有产出音频'));
          return;
        }
        resolve(buf);
      } catch (e2: any) {
        reject(new Error('系统语音失败：' + (err.trim().slice(0, 160) || e2.message)));
      }
    });
  });
}

/** 打包后是图形程序，stdout 接不到控制台，自检结果写进文件。 */
function writeSelfTestFile(line: string): void {
  const out = process.env.YH_SELFTEST_OUT;
  if (!out) return;
  try {
    fs.writeFileSync(out, line + '\n', 'utf8');
  } catch (e) {
    /* 忽略 */
  }
}

/** 打包后自检：把整条链路（登录 → 取卷 → 合成 → 评分）跑一遍并打印结果。 */
async function runSelfTest(win: BrowserWindow): Promise<void> {
  try {
    const account = JSON.stringify(process.env.YH_TEST_ACCOUNT || '');
    const password = JSON.stringify(process.env.YH_TEST_PASSWORD || '');
    const out = await win.webContents.executeJavaScript(
      'window.__yhSelftest(' + account + ',' + password + ')'
    );
    const line = 'SELFTEST ' + JSON.stringify(out);
    console.log(line);
    writeSelfTestFile(line);
  } catch (e: any) {
    const line = 'SELFTEST_ERROR ' + (e && e.message ? e.message : String(e));
    console.log(line);
    writeSelfTestFile(line);
  }
  setTimeout(() => app.quit(), 300);
}

/** 测试/自动化用：不把窗口弹到桌面上，只在后台渲染。 */
const HEADLESS = process.env.YH_TEST_HEADLESS === '1';

function isSelfTestArg(): boolean {
  return process.argv.indexOf('--selftest') >= 0;
}

/** 开机自启用 --hidden：后台跑着，不弹窗口（再点一次图标就能把它叫出来）。 */
function isHiddenArg(): boolean {
  return process.argv.indexOf('--hidden') >= 0;
}

function createWindow(): void {
  mainWindow = new BrowserWindow({
    width: 1180,
    height: 840,
    minWidth: 920,
    minHeight: 620,
    title: '优题助手',
    backgroundColor: '#f2f7f8',   // 与浅色主题底色一致，避免启动/缩放时闪一下深色
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
      webSecurity: false,
    },
  });
  mainWindow.once('ready-to-show', () => {
    if (!mainWindow) return;
    // 测试/自检不弹窗；--hidden 是开机自启的后台启动，也不弹窗。
    if (HEADLESS || isSelfTestArg() || isHiddenArg()) return;
    mainWindow.show();
  });
  mainWindow.on('closed', () => {
    mainWindow = null;
  });
  const url = 'file://' + path.join(__dirname, 'renderer', 'index.html');
  void mainWindow.loadURL(url);
  if (process.argv.indexOf('--selftest') >= 0) {
    const win = mainWindow;
    if (win) {
      win.webContents.once('did-finish-load', () => {
        void runSelfTest(win);
      });
    }
  }
}

function setupSession(): void {
  const ses = session.defaultSession;
  // 优题网要 App 的 UA 才能放行登录，这里只对接口域名改写。
  ses.webRequest.onBeforeSendHeaders((details, callback) => {
    const headers = Object.assign({}, details.requestHeaders);
    if ((details.url || '').indexOf('youti99.com') >= 0) {
      headers['User-Agent'] = APP_UA;
    }
    callback({ requestHeaders: headers });
  });
  ses.setPermissionRequestHandler((_wc, _perm, cb) => cb(false));
}

function setupIpc(): void {
  ipcMain.handle('yh:config:read', () => readConfig());
  ipcMain.handle('yh:config:write', (_e, patch: any) => writeConfig(patch));
  ipcMain.handle('yh:config:clear', () => clearConfig());
  ipcMain.handle('yh:cache:read', () => readCache());
  ipcMain.handle('yh:cache:write', (_e, entries: any[]) => writeCache(entries));
  ipcMain.handle('yh:cache:clear', () => clearCache());
  ipcMain.handle('yh:tts', async (_e, text: string, voice: string) => {
    const buf = await edgeSynthesize(String(text || ''), String(voice || DEFAULT_VOICE));
    return Array.from(buf);
  });
  ipcMain.handle('yh:system-tts', async (_e, text: string) => {
    const buf = await systemTts(String(text || ''));
    return Array.from(buf);
  });
  ipcMain.handle('yh:autostart', (_e, enable: boolean) => {
    app.setLoginItemSettings({ openAtLogin: !!enable, args: ['--hidden'] });
    return app.getLoginItemSettings().openAtLogin;
  });
  ipcMain.handle('yh:autostart:get', () => app.getLoginItemSettings().openAtLogin);
  ipcMain.handle('yh:quit', () => {
    app.quit();
  });
  ipcMain.handle('yh:clipboard:write', (_e, text: string) => {
    // file:// 下 navigator.clipboard 不可用，复制统一走主进程
    clipboard.writeText(String(text || ''));
    return { ok: true };
  });
  ipcMain.handle('yh:open-external', (_e, url: string) => {
    if (/^https?:\/\//i.test(url)) void shell.openExternal(url);
  });
}

const isSelfTest = process.argv.indexOf('--selftest') >= 0;
const isQuitSignal = process.argv.indexOf('--quit') >= 0;
// 自检/无窗口测试时不抢单实例锁，免得被已经开着的窗口挤掉；
// 但「--quit」（安装器用来请程序自己退出）和 YH_TEST_LOCK=1 时照常持锁——
// 退出请求要靠单实例锁转给正在运行的实例。
const wantLock = isQuitSignal || process.env.YH_TEST_LOCK === '1' || !(isSelfTest || HEADLESS);
const gotLock = wantLock ? app.requestSingleInstanceLock() : true;
if (!gotLock) {
  // 已经有实例在跑：它会收到 second-instance；带 --quit 时由它自己把窗口关掉。
  app.exit(0);
} else if (isQuitSignal) {
  // 没有别的实例在跑，没什么要关的，直接退出。
  app.exit(0);
} else {
  app.on('second-instance', (_e, argv) => {
    // 安装器执行「优题助手.exe --quit」，请正在运行的实例自己干净地退出。
    if (Array.isArray(argv) && argv.indexOf('--quit') >= 0) {
      app.quit();
      return;
    }
    if (!mainWindow) return;
    if (!mainWindow.isVisible()) mainWindow.show();   // 后台自启的实例第一次被叫出来
    if (mainWindow.isMinimized()) mainWindow.restore();
    mainWindow.focus();
  });

  app.whenReady().then(() => {
    // 不显示默认菜单条：那是开发工具的界面，不是给人用的。
    Menu.setApplicationMenu(null);
    setupSession();
    setupIpc();
    createWindow();
    app.on('activate', () => {
      if (BrowserWindow.getAllWindows().length === 0) createWindow();
    });
  });

  app.on('window-all-closed', () => {
    if (process.platform !== 'darwin') app.quit();
  });
}
