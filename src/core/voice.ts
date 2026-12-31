/**
 * 语音合成：参考文本 → 录音 → 16kHz 单声道 WAV（对应 Python 端 youthelper/voice.py）。
 *
 * 引擎按可用性自动兜底：先在线（微软 Edge 语音，需联网），失败再换系统语音（离线）。
 * 这样口语题不会因为某个引擎临时抽风就整份交不了。
 */

import { DecodedAudio, bytesToBase64, encodeWav, resample, toMono, TARGET_RATE } from './audio';
import { DEFAULT_VOICE, TtsSocketFactory, edgeSynthesize } from './edgeTts';

export interface VoicePlatform {
  /** 直接给音频字节的在线语音（桌面端走主进程）。 */
  edgeSynth?: (text: string, voice: string) => Promise<Uint8Array>;
  /** 在线语音用的 socket 工厂（安卓端注入浏览器 WebSocket）。 */
  edgeSocket?: TtsSocketFactory;
  /** 系统语音：返回 wav 字节（Windows SAPI）。 */
  systemTts?: (text: string) => Promise<Uint8Array>;
  /** 音频解码（Web Audio）。 */
  decode?: (data: Uint8Array) => Promise<DecodedAudio>;
  /** 音色。 */
  voice?: string;
}

export interface VoiceEngineInfo {
  name: string;
  label: string;
  available: boolean;
  detail: string;
}

export function detectVoiceEngines(p: VoicePlatform): VoiceEngineInfo[] {
  return [
    {
      name: 'edge',
      label: '在线语音',
      available: !!(p.edgeSynth || p.edgeSocket),
      detail: p.edgeSynth || p.edgeSocket ? '已就绪（需联网）' : '不可用',
    },
    {
      name: 'system',
      label: '系统语音',
      available: !!p.systemTts,
      detail: p.systemTts ? '系统自带，离线可用' : '不可用',
    },
  ];
}

/** 把任意音频转成评测用的 16k 单声道 WAV。 */
export async function toWav16k(raw: Uint8Array, p: VoicePlatform): Promise<Uint8Array> {
  if (!p.decode) throw new Error('缺少音频解码能力');
  const decoded = await p.decode(raw);
  const mono = toMono(decoded);
  if (!mono.length) throw new Error('合成出的音频是空的');
  return encodeWav(resample(mono, decoded.sampleRate, TARGET_RATE), TARGET_RATE);
}

/** 合成语音，返回 16k WAV 与实际用到的引擎名。 */
export async function synthesize(
  text: string,
  p: VoicePlatform,
): Promise<{ wav: Uint8Array; engine: string }> {
  const clean = (text || '').trim();
  if (!clean) throw new Error('待合成文本为空');
  const errors: string[] = [];
  if (p.edgeSynth) {
    try {
      const raw = await p.edgeSynth(clean, p.voice || DEFAULT_VOICE);
      const wav = await toWav16k(raw, p);
      return { wav, engine: 'edge' };
    } catch (e: any) {
      errors.push('在线语音：' + (e && e.message ? e.message : e));
    }
  }
  if (p.edgeSocket) {
    try {
      const mp3 = await edgeSynthesize(clean, p.voice || DEFAULT_VOICE, p.edgeSocket);
      const wav = await toWav16k(mp3, p);
      return { wav, engine: 'edge' };
    } catch (e: any) {
      errors.push('在线语音：' + (e && e.message ? e.message : e));
    }
  }
  if (p.systemTts) {
    try {
      const raw = await p.systemTts(clean);
      const wav = await toWav16k(raw, p);
      return { wav, engine: 'system' };
    } catch (e: any) {
      errors.push('系统语音：' + (e && e.message ? e.message : e));
    }
  }
  throw new Error(errors.length ? errors.join('；') : '当前环境没有可用的语音合成引擎');
}

export function wavToBase64(wav: Uint8Array): string {
  return bytesToBase64(wav);
}
