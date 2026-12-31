/**
 * HTTP 底层：Cookie 罐 / 重试 / JSON 助手（对应 Python 端 youthelper/http.py）。
 *
 * 传输层是插拔的：Electron 用 fetch（主进程里改 UA），Android 用原生 HTTP 插件。
 * 接口地址、请求头、Cookie 行为都保持与 Python 版一致。
 */

import { md5Hex } from './md5';

export const BROWSER_UA =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ' +
  '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36';

/** 优题网原生 App 的 UA：服务端据此判定客户端版本，用浏览器 UA 会被拒。 */
export const APP_UA = 'okhttp/3.12.0';

// 接口域名用 youti99.com 根域：api.youti99.com 的证书只签了根域，
// 浏览器与 Node 都会因为「主机名对不上」直接拒掉连接（旧版为此关掉了证书校验）。
export const DEFAULT_BASE = 'https://youti99.com';

export interface HttpRequest {
  method: string;
  url: string;
  headers: Record<string, string>;
  body?: string | null;
  timeoutMs?: number;
}

export interface HttpResponse {
  status: number;
  headers: Record<string, string>;
  body: string;
}

export type HttpTransport = (req: HttpRequest) => Promise<HttpResponse>;

export class HttpError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'HttpError';
  }
}

export function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export class Http {
  base: string;
  ua: string;
  timeout: number;
  transport: HttpTransport;
  headers: Record<string, string>;
  cookies: Record<string, string> = {};

  constructor(base: string, ua: string, transport: HttpTransport, timeout = 30000) {
    this.base = base.replace(/\/+$/, '');
    this.ua = ua;
    this.transport = transport;
    this.timeout = timeout;
    this.headers = {
      'User-Agent': ua,
      Accept: 'application/json, text/plain, */*',
      'Accept-Language': 'zh-CN,zh;q=0.9',
    };
  }

  private absorb(res: HttpResponse): void {
    const raw = res.headers['set-cookie'];
    if (!raw) return;
    const list = Array.isArray(raw) ? raw : [raw];
    for (const c of list) {
      const kv = String(c).split(';')[0];
      const idx = kv.indexOf('=');
      if (idx > 0) this.cookies[kv.slice(0, idx).trim()] = kv.slice(idx + 1).trim();
    }
  }

  cookieHeader(): string {
    return Object.keys(this.cookies)
      .map((k) => k + '=' + this.cookies[k])
      .join('; ');
  }

  async request(
    method: string,
    path: string,
    opts: {
      params?: Record<string, any>;
      data?: Record<string, any>;
      jsonBody?: any;
      headers?: Record<string, string>;
      retries?: number;
    } = {},
  ): Promise<string> {
    let url = path.indexOf('http') === 0 ? path : this.base + path;
    const params = opts.params || {};
    const keys = Object.keys(params);
    if (keys.length) {
      const qs = keys
        .map((k) => encodeURIComponent(k) + '=' + encodeURIComponent(String(params[k])))
        .join('&');
      url += (url.indexOf('?') >= 0 ? '&' : '?') + qs;
    }

    let body: string | null = null;
    const headers: Record<string, string> = Object.assign({}, this.headers);
    if (opts.jsonBody !== undefined && opts.jsonBody !== null) {
      body = JSON.stringify(opts.jsonBody);
      headers['Content-Type'] = 'application/json;charset=UTF-8';
    } else if (opts.data !== undefined && opts.data !== null) {
      body = Object.keys(opts.data)
        .map((k) => encodeURIComponent(k) + '=' + encodeURIComponent(String(opts.data![k])))
        .join('&');
      headers['Content-Type'] = 'application/x-www-form-urlencoded';
    }
    if (opts.headers) Object.assign(headers, opts.headers);

    const retries = opts.retries === undefined ? 3 : opts.retries;
    let last: any = null;
    for (let attempt = 0; attempt < retries; attempt++) {
      try {
        const res = await this.transport({
          method,
          url,
          headers,
          body,
          timeoutMs: this.timeout,
        });
        this.absorb(res);
        return res.body;
      } catch (e: any) {
        last = e;
        await sleep(1000 * (attempt + 1));
      }
    }
    throw new HttpError('请求失败 ' + method + ' ' + url + ': ' + (last && last.message ? last.message : last));
  }

  get(path: string, opts?: any): Promise<string> {
    return this.request('GET', path, opts);
  }

  post(path: string, opts?: any): Promise<string> {
    return this.request('POST', path, opts);
  }

  async jget(path: string, opts?: any): Promise<any> {
    try {
      return JSON.parse(await this.get(path, opts));
    } catch (e) {
      return { code: -1, errors: '返回非 JSON' };
    }
  }

  async jpost(path: string, opts?: any): Promise<any> {
    try {
      return JSON.parse(await this.post(path, opts));
    } catch (e) {
      return { code: -1, errors: '返回非 JSON' };
    }
  }

  setAuth(token: string): void {
    if (token) this.headers['Authorization'] = token;
    else delete this.headers['Authorization'];
  }
}

/** 优题网 Authorization 头 = base64(身份:账号:密码:登录方式:时间戳)。 */
export function makeToken(
  identity: string,
  account: string,
  passwd: string,
  mode = 'phone',
  ts?: number,
): string {
  const stamp = ts === undefined ? Math.floor(Date.now() / 1000) : Math.floor(ts);
  const raw = identity + ':' + account + ':' + passwd + ':' + mode + ':' + stamp;
  return base64EncodeUtf8(raw);
}

export function base64EncodeUtf8(s: string): string {
  const bytes = new TextEncoder().encode(s);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  if (typeof btoa === 'function') return btoa(bin);
  return Buffer.from(bytes).toString('base64');
}

export function base64DecodeUtf8(s: string): string {
  if (typeof atob === 'function') {
    const bin = atob(s);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  }
  return Buffer.from(s, 'base64').toString('utf8');
}

/** 解析登录令牌：base64(身份:账号:口令:方式:时间戳)。 */
export function parseToken(token: string): Record<string, string> {
  const out: Record<string, string> = {};
  if (!token) return out;
  try {
    const raw = base64DecodeUtf8(token);
    const parts = raw.split(':');
    if (parts.length < 4) return out;
    out.identity = parts[0];
    out.account = parts[1];
    out.passwd = parts[2];
    out.mode = parts[3];
    out.ts = parts.length > 4 ? parts[4] : '';
  } catch (e) {
    return {};
  }
  return out;
}

/** 公开试卷预览签名：message = md5('youti' + identity + 时间戳毫秒)。 */
export function showSignature(paperId: any, identity = 'show', ts?: number): Record<string, any> {
  const stamp = ts === undefined ? Date.now() : Math.floor(ts);
  return {
    identity,
    time: stamp,
    message: md5Hex('youti' + identity + stamp),
    paper_id: paperId,
  };
}
