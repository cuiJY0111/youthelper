/** 用 Web Audio 解码音频（mp3 / wav 都能解），供语音评分使用。 */

import { DecodedAudio } from '../core/audio';

let ctx: any = null;

function audioContext(): any {
  if (!ctx) {
    const Ctor = (globalThis as any).AudioContext || (globalThis as any).webkitAudioContext;
    if (!Ctor) throw new Error('当前环境不支持 Web Audio');
    ctx = new Ctor();
  }
  return ctx;
}

export async function decodeAudio(data: Uint8Array): Promise<DecodedAudio> {
  const copy = new Uint8Array(data.length);
  copy.set(data);
  const ac = audioContext();
  const buffer = await ac.decodeAudioData(copy.buffer as ArrayBuffer);
  const channels: Float32Array[] = [];
  for (let i = 0; i < buffer.numberOfChannels; i++) {
    channels.push(buffer.getChannelData(i).slice());
  }
  return { channels, sampleRate: buffer.sampleRate };
}
