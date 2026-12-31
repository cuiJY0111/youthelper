/**
 * edge-tts 客户端：微软 Edge 在线语音合成（WebSocket 协议）。
 *
 * 协议与 Python 端 edge-tts 7.4.1 一致：
 *   · 握手 wss://speech.platform.bing.com/.../edge/v1，带 Sec-MS-GEC 令牌；
 *   · 先发 speech.config，再发 ssml；
 *   · 服务端回二进制 audio 帧（48kbps 单声道 mp3）与 turn.end 文本帧。
 *
 * 令牌算法见 drm.ts。socket 由调用方注入：桌面端走 Node 的 ws（能自定义请求头），
 * 安卓端走浏览器自带的 WebSocket。
 */

import { generateSecMsGecV2 } from './drm';
import { CHROMIUM_MAJOR_VERSION, SEC_MS_GEC_VERSION, TRUSTED_CLIENT_TOKEN } from './drmConstants';

export const EDGE_BASE = 'speech.platform.bing.com/consumer/speech/synthesize/readaloud';
export const EDGE_WSS_URL = 'wss://' + EDGE_BASE + '/edge/v1';
export const EDGE_VOICE_LIST = 'https://' + EDGE_BASE + '/voices/list?trustedclienttoken=' + TRUSTED_CLIENT_TOKEN;

export const DEFAULT_VOICE = 'en-US-BrianNeural';

export interface TtsSocket {
  sendText(text: string): void;
  close(): void;
  onOpen(cb: () => void): void;
  onMessage(cb: (data: Uint8Array, binary: boolean) => void): void;
  onClose(cb: () => void): void;
  onError(cb: (err: Error) => void): void;
}

export type TtsSocketFactory = (url: string, headers: Record<string, string>) => TtsSocket;

export const EDGE_HEADERS: Record<string, string> = {
  Pragma: 'no-cache',
  'Cache-Control': 'no-cache',
  Origin: 'chrome-extension://jdiccldimpdaibmpdkjnbmckianbfold',
  'Sec-WebSocket-Version': '13',
  'User-Agent':
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 ' +
    '(KHTML, like Gecko) Chrome/' +
    CHROMIUM_MAJOR_VERSION +
    '.0.0.0 Safari/537.36 Edg/' +
    CHROMIUM_MAJOR_VERSION +
    '.0.0.0',
  'Accept-Language': 'en-US,en;q=0.9',
};

function pad2(n: number): string {
  return n < 10 ? '0' + n : String(n);
}

/** 微软要的时间戳格式（等价于 Python 端 edge_tts.protocol.date_to_string）。 */
export function edgeDateString(d: Date = new Date()): string {
  const days = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return (
    days[d.getUTCDay()] +
    ' ' +
    months[d.getUTCMonth()] +
    ' ' +
    pad2(d.getUTCDate()) +
    ' ' +
    d.getUTCFullYear() +
    ' ' +
    pad2(d.getUTCHours()) +
    ':' +
    pad2(d.getUTCMinutes()) +
    ':' +
    pad2(d.getUTCSeconds()) +
    ' GMT+0000 (Coordinated Universal Time)'
  );
}

function connectId(): string {
  const c: any = globalThis.crypto;
  if (c && typeof c.randomUUID === 'function') return c.randomUUID().replace(/-/g, '');
  let s = '';
  for (let i = 0; i < 32; i++) s += Math.floor(Math.random() * 16).toString(16);
  return s;
}

function escapeXml(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&apos;');
}

/** 服务端不支持的字符（控制字符）换成空格，否则请求会被拒。 */
export function cleanText(s: string): string {
  let out = '';
  for (const ch of s) {
    const code = ch.codePointAt(0) || 0;
    if (code <= 8 || (code >= 11 && code <= 12) || (code >= 14 && code <= 31)) out += ' ';
    else out += ch;
  }
  return out;
}

/** 文本太长时按句子切开（服务端单次请求有长度限制）。 */
export function splitText(text: string, limit = 1800): string[] {
  const clean = cleanText(text).trim();
  if (clean.length <= limit) return [clean];
  const parts: string[] = [];
  let rest = clean;
  while (rest.length > limit) {
    let cut = rest.lastIndexOf('. ', limit);
    if (cut < limit * 0.4) cut = rest.lastIndexOf(' ', limit);
    if (cut < 1) cut = limit;
    parts.push(rest.slice(0, cut + 1).trim());
    rest = rest.slice(cut + 1).trim();
  }
  if (rest) parts.push(rest);
  return parts.filter((p) => !!p);
}

export function buildSsml(text: string, voice: string): string {
  return (
    "<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang='en-US'>" +
    "<voice name='" +
    voice +
    "'>" +
    "<prosody pitch='+0Hz' rate='+0%' volume='+0%'>" +
    escapeXml(text) +
    '</prosody></voice></speak>'
  );
}

export function buildSpeechConfig(): string {
  return (
    'X-Timestamp:' +
    edgeDateString() +
    '\r\n' +
    'Content-Type:application/json; charset=utf-8\r\n' +
    'Path:speech.config\r\n\r\n' +
    '{"context":{"synthesis":{"audio":{"metadataoptions":{' +
    '"sentenceBoundaryEnabled":"false","wordBoundaryEnabled":"true"' +
    '},"outputFormat":"audio-24khz-48kbitrate-mono-mp3"}}}}\r\n'
  );
}

export function buildSsmlRequest(text: string, voice: string): string {
  return (
    'X-RequestId:' +
    connectId() +
    '\r\n' +
    'Content-Type:application/ssml+xml\r\n' +
    'X-Timestamp:' +
    edgeDateString() +
    'Z\r\n' +
    'Path:ssml\r\n\r\n' +
    buildSsml(text, voice)
  );
}

export function buildEdgeUrl(): string {
  return (
    EDGE_WSS_URL +
    '?TrustedClientToken=' +
    TRUSTED_CLIENT_TOKEN +
    '&ConnectionId=' +
    connectId() +
    '&Sec-MS-GEC=' +
    generateSecMsGecV2() +
    '&Sec-MS-GEC-Version=' +
    SEC_MS_GEC_VERSION
  );
}

/** 从二进制帧里拆出头部与音频数据。 */
export function parseBinaryFrame(data: Uint8Array): { path: string; body: Uint8Array } {
  if (data.length < 2) throw new Error('语音服务端返回了不完整的音频帧');
  const headerLength = (data[0] << 8) | data[1];
  if (headerLength > data.length) throw new Error('语音服务端返回的音频帧长度异常');
  const headerText = new TextDecoder().decode(data.subarray(0, headerLength));
  let path = '';
  for (const line of headerText.split('\r\n')) {
    const idx = line.indexOf(':');
    if (idx > 0 && line.slice(0, idx).toLowerCase() === 'path') path = line.slice(idx + 1).trim();
  }
  return { path, body: data.subarray(headerLength + 2) };
}

export function parseTextFrame(text: string): string {
  const idx = text.indexOf('\r\n\r\n');
  if (idx < 0) return '';
  const headerText = text.slice(0, idx);
  for (const line of headerText.split('\r\n')) {
    const i = line.indexOf(':');
    if (i > 0 && line.slice(0, i).toLowerCase() === 'path') return line.slice(i + 1).trim();
  }
  return '';
}

/** 用 edge-tts 合成一段语音，返回 mp3 字节。 */
export function edgeSynthesize(
  text: string,
  voice: string,
  factory: TtsSocketFactory,
  timeoutMs = 40000,
): Promise<Uint8Array> {
  return new Promise<Uint8Array>((resolve, reject) => {
    const chunks: Uint8Array[] = [];
    let settled = false;
    let socket: TtsSocket;
    const timer = setTimeout(() => {
      if (settled) return;
      settled = true;
      try { socket.close(); } catch (e) { /* 忽略 */ }
      reject(new Error('在线语音合成超时（网络不通）'));
    }, timeoutMs);

    const finish = (err: Error | null) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      try { socket.close(); } catch (e) { /* 忽略 */ }
      if (err) {
        reject(err);
        return;
      }
      let total = 0;
      for (const c of chunks) total += c.length;
      if (!total) {
        reject(new Error('语音服务没有返回音频'));
        return;
      }
      const out = new Uint8Array(total);
      let off = 0;
      for (const c of chunks) {
        out.set(c, off);
        off += c.length;
      }
      resolve(out);
    };

    try {
      socket = factory(buildEdgeUrl(), EDGE_HEADERS);
    } catch (e: any) {
      settled = true;
      clearTimeout(timer);
      reject(new Error('无法连接语音服务：' + (e && e.message ? e.message : e)));
      return;
    }

    socket.onMessage((data, binary) => {
      if (settled) return;
      try {
        if (binary) {
          const frame = parseBinaryFrame(data);
          if (frame.path !== 'audio') {
            finish(new Error('语音服务端返回了非音频帧：' + frame.path));
            return;
          }
          if (frame.body.length) chunks.push(frame.body);
          return;
        }
        const path = parseTextFrame(new TextDecoder().decode(data));
        if (path === 'turn.end') finish(null);
        else if (path && path !== 'response' && path !== 'turn.start' && path !== 'audio.metadata') {
          finish(new Error('语音服务端返回了未知消息：' + path));
        }
      } catch (e: any) {
        finish(e);
      }
    });
    socket.onError((err) => finish(err instanceof Error ? err : new Error(String(err))));
    socket.onClose(() => {
      if (!settled) finish(new Error('语音服务连接意外断开'));
    });

    // 连接建好之前不能发东西，攒着等 open 事件。
    const pending: string[] = [buildSpeechConfig(), buildSsmlRequest(text, voice)];
    socket.onOpen(() => {
      while (pending.length && !settled) {
        try {
          socket.sendText(pending.shift() as string);
        } catch (e: any) {
          finish(new Error('发送语音请求失败：' + (e && e.message ? e.message : e)));
          return;
        }
      }
    });
  });
}
