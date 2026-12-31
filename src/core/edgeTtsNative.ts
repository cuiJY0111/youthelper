/**
 * 手机端的在线语音：走原生 OkHttp WebSocket。
 *
 * 浏览器自带的 WebSocket 不能自定义请求头，微软那边会直接拒掉，
 * 所以手机端由原生插件负责握手，协议内容仍由这里的 TS 核心生成。
 *
 * 另外加一道看门狗：原生那边要是没回话（插件抛异常、网络被拦、服务没响应），
 * 这里自己判失败。否则前端那个 await 永远不返回，
 * 界面会一直停在「正在合成语音」，进度条卡在 10% 看起来像死机。
 */

import { base64ToBytes } from './audio';
import { EDGE_HEADERS, buildEdgeUrl, buildSpeechConfig, buildSsmlRequest } from './edgeTts';

/** 读一个正整数（毫秒），拿不到就用默认值。测试时可用全局变量调小。 */
function numSetting(name: string, fallback: number): number {
  const n = Number((globalThis as any)[name]);
  return isFinite(n) && n > 0 ? n : fallback;
}

/** 交给原生插件的等待上限（毫秒）。 */
function pluginTimeoutMs(): number {
  return numSetting('YH_TTS_PLUGIN_TIMEOUT_MS', 30000);
}
/** 看门狗：原生一直没回话就自己放弃，比无限等待强。 */
function watchdogMs(): number {
  return numSetting('YH_TTS_WATCHDOG_MS', 40000);
}

let plugin: any = null;

async function getPlugin(): Promise<any> {
  if (plugin) return plugin;
  const mod: any = await import('@capacitor/core');
  plugin = mod.registerPlugin('EdgeTts');
  return plugin;
}

/** 给任意 promise 加一道超时，保证一定会 settle。 */
export function withTimeout<T>(p: Promise<T>, ms: number, message: string): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    let done = false;
    const timer = setTimeout(() => {
      if (done) return;
      done = true;
      reject(new Error(message));
    }, ms);
    p.then(
      (v) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        resolve(v);
      },
      (e) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        reject(e);
      },
    );
  });
}

export async function nativeEdgeSynthesize(text: string, voice: string): Promise<Uint8Array> {
  const p = await getPlugin();
  let res: any;
  try {
    res = await withTimeout(
      p.synthesize({
        url: buildEdgeUrl(),
        headers: EDGE_HEADERS,
        config: buildSpeechConfig(),
        ssml: buildSsmlRequest(text, voice),
        timeoutMs: pluginTimeoutMs(),
      }),
      watchdogMs(),
      '语音合成通道一直没回应（网络被拦或服务没响应）',
    );
  } catch (e: any) {
    const msg = e && e.message ? e.message : String(e);
    throw new Error('手机上的语音合成没成功：' + msg);
  }
  const b64 = String((res && res.audio) || '');
  if (!b64) throw new Error('手机上的语音合成没返回音频');
  return base64ToBytes(b64);
}
