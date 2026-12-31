/** 浏览器自带的 WebSocket 封装成 edge-tts 需要的 socket 接口（安卓端用）。 */

import { TtsSocket } from './edgeTts';

export function browserSocket(url: string, _headers: Record<string, string>): TtsSocket {
  const ws = new WebSocket(url);
  ws.binaryType = 'arraybuffer';
  const openCbs: Array<() => void> = [];
  const msgCbs: Array<(data: Uint8Array, binary: boolean) => void> = [];
  const closeCbs: Array<() => void> = [];
  const errCbs: Array<(err: Error) => void> = [];
  ws.onopen = () => {
    for (const cb of openCbs) cb();
  };
  ws.onmessage = (ev: any) => {
    const data = ev.data;
    if (typeof data === 'string') {
      const bytes = new TextEncoder().encode(data);
      for (const cb of msgCbs) cb(bytes, false);
    } else {
      const bytes = new Uint8Array(data);
      for (const cb of msgCbs) cb(bytes, true);
    }
  };
  ws.onclose = () => {
    for (const cb of closeCbs) cb();
  };
  ws.onerror = () => {
    const err = new Error('语音服务连接失败');
    for (const cb of errCbs) cb(err);
  };
  return {
    sendText(text: string) {
      ws.send(text);
    },
    close() {
      try {
        ws.close();
      } catch (e) {
        /* 忽略 */
      }
    },
    onOpen(cb: () => void) {
      openCbs.push(cb);
    },
    onMessage(cb: (data: Uint8Array, binary: boolean) => void) {
      msgCbs.push(cb);
    },
    onClose(cb: () => void) {
      closeCbs.push(cb);
    },
    onError(cb: (err: Error) => void) {
      errCbs.push(cb);
    },
  };
}
