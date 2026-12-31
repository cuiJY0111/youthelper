/**
 * 渲染层入口：把核心能力接到界面上。
 *
 * 桌面版与安卓版共用同一份核心代码，区别只在三处：
 *   · HTTP 传输（桌面 fetch / 安卓原生 HTTP）；
 *   · 在线语音（桌面走主进程 ws / 安卓走浏览器 WebSocket）；
 *   · 配置存储（桌面系统钥匙串 / 安卓本地存储）。
 */

import { Dispatcher, Platform } from '../core/dispatch';
import { HttpRequest, HttpResponse, HttpTransport } from '../core/net';
import { browserSocket } from '../core/socketBrowser';
import { nativeEdgeSynthesize } from '../core/edgeTtsNative';
import { AnswerCache, localCache } from '../core/answerCache';
import { ConfigStore, localStore } from '../core/store';
import { decodeAudio } from './audioDecode';

interface NativeBridge {
  platform: 'electron' | 'android';
  tts?: (text: string, voice: string) => Promise<number[]>;
  systemTts?: (text: string) => Promise<number[]>;
  config?: {
    read: () => Promise<any>;
    write: (data: any) => Promise<void>;
    clear: () => Promise<void>;
  };
}

function native(): NativeBridge | null {
  return (globalThis as any).yhNative || null;
}

/** 桌面端：走浏览器 fetch；跨域由主进程放开，UA 也由主进程改写。 */
function fetchTransport(): HttpTransport {
  return async (req: HttpRequest): Promise<HttpResponse> => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), req.timeoutMs || 30000);
    try {
      const res = await fetch(req.url, {
        method: req.method,
        headers: req.headers,
        body: req.body === null || req.body === undefined ? undefined : req.body,
        credentials: 'include',
        signal: controller.signal,
      });
      const body = await res.text();
      const headers: Record<string, string> = {};
      res.headers.forEach((v, k) => {
        headers[k.toLowerCase()] = v;
      });
      return { status: res.status, headers, body };
    } finally {
      clearTimeout(timer);
    }
  };
}

/** 安卓端：走原生 HTTP，绕开跨域限制。 */
function capacitorTransport(): HttpTransport {
  return async (req: HttpRequest): Promise<HttpResponse> => {
    const mod: any = await import('@capacitor/core');
    const res = await mod.CapacitorHttp.request({
      url: req.url,
      method: req.method,
      headers: req.headers,
      data: req.body === null || req.body === undefined ? undefined : req.body,
      responseType: 'text',
      connectTimeout: req.timeoutMs || 30000,
      readTimeout: req.timeoutMs || 30000,
    });
    const headers: Record<string, string> = {};
    const raw = res.headers || {};
    for (const k of Object.keys(raw)) {
      const v = raw[k];
      headers[k.toLowerCase()] = Array.isArray(v) ? v.join('; ') : String(v);
    }
    const body = typeof res.data === 'string' ? res.data : JSON.stringify(res.data);
    return { status: res.status, headers, body };
  };
}

function bytesToArray(b: Uint8Array): number[] {
  const out: number[] = [];
  for (let i = 0; i < b.length; i++) out.push(b[i]);
  return out;
}

/**
 * 安卓壳会把原生桥脚本注入页面，window.Capacitor 就位后才知道走哪条通道。
 * 平台判定发生在注册插件那一刻，早一步就会被当成普通网页（跨域会被拦）。
 */
async function waitForNativeBridge(timeoutMs = 10000): Promise<boolean> {
  const g: any = globalThis;
  if (g.Capacitor && g.Capacitor.androidBridge) return true;
  // 桌面版是本地文件打开的，不可能是安卓壳
  if (typeof location !== 'undefined' && location.protocol === 'file:') return false;
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    await new Promise((resolve) => setTimeout(resolve, 100));
    if (g.Capacitor && g.Capacitor.androidBridge) return true;
  }
  return !!g.Capacitor;
}

async function buildPlatform(): Promise<Platform> {
  const bridge = native();
  const isElectron = !!bridge && bridge.platform === 'electron';
  const isAndroid = !isElectron && (await waitForNativeBridge());
  const http = isAndroid ? capacitorTransport() : fetchTransport();

  const voice: any = { decode: decodeAudio };
  if (isElectron && bridge) {
    if (bridge.tts) {
      voice.edgeSynth = async (text: string, v: string) => {
        const arr = await bridge.tts!(text, v);
        return new Uint8Array(arr);
      };
    }
    if (bridge.systemTts) {
      voice.systemTts = async (text: string) => {
        const arr = await bridge.systemTts!(text);
        return new Uint8Array(arr);
      };
    }
  } else {
    // 手机端只能用原生通道：浏览器那条 WebSocket 微软不认（缺自定义请求头），
    // 留着只会白白多等一次失败，把每道口语题都拖慢。
    voice.edgeSynth = nativeEdgeSynthesize;
    if (!isAndroid) voice.edgeSocket = browserSocket;
  }

  let config: ConfigStore = localStore();
  if (isElectron && bridge && bridge.config) {
    config = {
      read: async () => {
        const raw = await bridge.config!.read();
        return Object.assign({
          base_url: 'https://youti99.com',
          account: '',
          password: '',
          authorization: '',
          student_id: null,
          name: '',
          remember_password: false,
          last_login: 0,
        }, raw || {});
      },
      write: async (patch: any) => {
        const cur = await config.read();
        await bridge.config!.write(Object.assign({}, cur, patch || {}));
      },
      clear: async () => {
        await bridge.config!.clear();
      },
    };
  }

  // 本机答案库：桌面版放用户数据目录里的文件，安卓版放本机存储。都不分账号。
  let cache: AnswerCache = localCache();
  if (isElectron && bridge && (bridge as any).cache) {
    const bc = (bridge as any).cache;
    cache = {
      read: async () => {
        const raw = await bc.read();
        return Array.isArray(raw) ? raw : [];
      },
      write: async (entries: any[]) => {
        await bc.write(entries || []);
      },
      clear: async () => {
        await bc.clear();
      },
    };
  }

  return {
    name: isElectron ? 'electron' : 'android',
    version: '1.9.0',
    http,
    voice,
    config,
    cache,
    canShutdown: isElectron,
    shutdown: isElectron ? () => {
      const b = native();
      if (b && (b as any).shutdown) (b as any).shutdown();
    } : undefined,
  };
}

/* --------------------------------------------------------------- 挂出接口 */
/* 界面脚本（app.js）紧跟着本文件同步执行，一上来就会调 yh.call('session' / 'doctor')。
   所以 window.yh 必须立刻可用，内部等核心初始化完成后再真正干活。 */
let dispatcherRef: Dispatcher | null = null;
let readyResolve: () => void = () => {
  /* 占位，等下面赋真值 */
};
const ready = new Promise<void>((resolve) => {
  readyResolve = resolve;
});

const shellBridge = native();
const isElectronShell = !!shellBridge && shellBridge.platform === 'electron';

const yh: any = {
  platform: isElectronShell ? 'electron' : 'android',
  version: '1.9.0',
  call: async (action: string, payload: any) => {
    await ready;
    try {
      return await dispatcherRef!.call(action, payload || {});
    } catch (e: any) {
      return { ok: false, error: e && e.message ? e.message : String(e) };
    }
  },
  cred: {
    get: async (): Promise<any> => {
      if (shellBridge && shellBridge.config) {
        const raw = await shellBridge.config.read();
        if (raw && raw.account) {
          // 没勾「记住我」时只有账号、没有口令：也要把账号带出去，
          // 否则重启后登录页的账号框是空的，用户得再手输一遍。
          return { account: raw.account, password: raw.password || '' };
        }
      }
      try {
        const raw = localStorage.getItem('yh-cred');
        return raw ? JSON.parse(raw) : null;
      } catch (e) {
        return null;
      }
    },
    set: async (c: any) => {
      if (shellBridge && shellBridge.config) {
        const raw = (await shellBridge.config.read()) || {};
        const patch: any = { remember_password: !!(c && c.account && c.password) };
        if (c && c.account && c.password) {
          patch.account = c.account;
          patch.password = c.password;
        } else {
          // 没勾「记住我」：只清掉口令，账号留着方便下次预填
          patch.password = '';
          if (!raw.account) patch.account = '';
        }
        await shellBridge.config.write(Object.assign({}, raw, patch));
      }
      try {
        if (c && c.account && c.password) localStorage.setItem('yh-cred', JSON.stringify(c));
        else localStorage.removeItem('yh-cred');
      } catch (e) {
        /* 忽略 */
      }
    },
    clear: async () => {
      try {
        localStorage.removeItem('yh-cred');
      } catch (e) {
        /* 忽略 */
      }
    },
  },
};
(globalThis as any).yh = yh;

/* 自检入口也同步挂出，内部同样等就绪。 */
(globalThis as any).__yhSelftest = async (account: string, password: string) => {
    const steps: any[] = [];
    try {
      const login = await yh.call('login', { account, password, remember: false });
      steps.push({ step: 'login', ok: !!login.ok, name: login.name || '' });
      const home = await yh.call('homework', { cat: 'homework' });
      const buckets = home.buckets || {};
      const all: any[] = ([] as any[]).concat(buckets.todo || [], buckets.done || []);
      steps.push({ step: 'homework', ok: !!home.ok, count: all.length });
      let paperId = 0;
      let homeworkId: any = null;
      let soundParm: any = {};
      let refText = '';
      let bestItems = 0;
      // 优先挑题最多的卷子：题少的话白卷/压分根本测不出来。
      // 但不能把几十份卷子全翻一遍（太慢），所以限制份数 + 限时。
      const scanStart = Date.now();
      let scanned = 0;
      for (const row of all) {
        if (scanned >= 20) break;
        if (Date.now() - scanStart > 90000) break;
        if (!row.paper_id) continue;
        scanned += 1;
        const p = await yh.call('paper', { paper_id: row.paper_id, homework_id: row.homework_id || null });
        if (!p.ok || !p.paper) continue;
        let items = 0;
        let speak = '';
        let parm: any = {};
        for (const g of p.paper.groups || []) {
          for (const info of g.infos || []) {
            items += (info.items || []).length;
            if (!speak && info.speak_text) {
              speak = info.speak_text;
              parm = info.sound_parm || {};
            }
          }
        }
        if (!items) continue;
        if (items > bestItems) {
          bestItems = items;
          paperId = row.paper_id;
          homeworkId = row.homework_id || null;
          refText = speak;
          soundParm = parm;
        }
        if (bestItems >= 12) break;   // 够测了，不用再翻
      }
      steps.push({ step: 'paper', ok: !!paperId, paper_id: paperId });
      const voice = await yh.call('voice_test', { text: refText || 'Hello, this is a test.', sound_parm: soundParm });
      steps.push({ step: 'voice', ok: !!voice.ok, engine: voice.engine, score: voice.score, error: voice.error || '' });
      const solve = await yh.call('solve', {
        paper_id: paperId,
        homework_id: homeworkId || null,
        submit: false,
        use_voice: true,
      });
      steps.push({
        step: 'solve',
        ok: !!solve.ok,
        summary: solve.summary || {},
        voice: (solve.voice || []).length,
        errors: (solve.errors || []).slice(0, 3),
      });
      const cache = await yh.call('cache_stats', {});
      steps.push({ step: 'cache', ok: !!cache.ok, total: cache.total, with_answer: cache.with_answer });
      const blank = await yh.call('solve', {
        paper_id: paperId, homework_id: homeworkId || null, submit: false, use_voice: false, blank: true,
      });
      steps.push({ step: 'blank', ok: !!blank.ok, summary: blank.summary || {} });
      const press = await yh.call('solve', {
        paper_id: paperId, homework_id: homeworkId || null, submit: false, use_voice: false, press_drop: 3,
      });
      steps.push({ step: 'press', ok: !!press.ok, summary: press.summary || {} });
      return { ok: true, steps };
    } catch (e: any) {
      steps.push({ step: 'error', ok: false, error: e && e.message ? e.message : String(e) });
      return { ok: false, steps };
    }
  };

(async () => {
  const platform = await buildPlatform();
  const dispatcher = new Dispatcher(platform);
  await dispatcher.init();
  dispatcherRef = dispatcher;
  readyResolve();
  try {
    (globalThis as any).dispatchEvent(new CustomEvent('yh-ready'));
  } catch (e) {
    /* 忽略 */
  }
})();
