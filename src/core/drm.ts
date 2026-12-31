/**
 * edge-tts 的 Sec-MS-GEC v2 令牌（对应 Python 端 edge_tts/drm.py）。
 *
 * edge-tts 把 SHA-256 改过，不是标准算法：
 *   · 初始状态用 7 字节盐 + 一套改过的消息调度表算出来；
 *   · 调度表展开用的 σ0/σ1 是「组合旋转」版本，而且不加轮常数；
 *   · 压缩轮本身是标准 SHA-256（常数表第 14 轮被替换过）。
 * 所以不能拿标准 SHA-256 替代，必须逐位复刻，否则微软那边认不出令牌。
 *
 * 常数由 research/gen_drm_constants.py 从 Python 源码自动生成，别手改。
 */

import {
  CS64_ADJUSTMENT0,
  CS64_ADJUSTMENT1,
  CS64_COEFFICIENTS,
  CS64_FACTOR,
  SHA256_ADJUSTMENT,
  SHA256_BLOCK_CONSTANTS,
  SHA256_INITIAL,
  SHA256_ROUND_CONSTANTS,
  SHA256_SCHEDULE,
  SHA256_SIGMA0_ADJUSTMENT,
  SHA256_SIGMA1_ADJUSTMENT,
  SHA256_STATE,
  TRUSTED_CLIENT_TOKEN,
  WIN_EPOCH,
} from './drmConstants';

const M32 = 0xffffffffn;

function rotr(x: number, n: number): number {
  return ((x >>> n) | (x << (32 - n))) >>> 0;
}

/** edge-tts 的 σ0：组合旋转版本，不是标准 SHA-256 的 σ0。 */
function sigma0(value: number): number {
  return (
    ((value >>> 7) ^ (value << 25) ^ (value >>> 18) ^ (value << 14) ^ (value >>> 3)) >>> 0
  );
}

/** edge-tts 的 σ1：组合旋转版本，不是标准 SHA-256 的 σ1。 */
function sigma1(value: number): number {
  return (
    ((value >>> 17) ^ (value << 15) ^ (value >>> 19) ^ (value << 13) ^ (value >>> 10)) >>> 0
  );
}

function rol16(value: number): number {
  return (((value << 16) | (value >>> 16)) >>> 0);
}

/** 压缩轮：标准 SHA-256 的轮函数，从 firstRound 接着往下跑。 */
export function sha256Rounds(
  state: number[],
  w: number[],
  firstRound: number,
  constants: number[],
): number[] {
  let a = BigInt(state[0] >>> 0);
  let b = BigInt(state[1] >>> 0);
  let c = BigInt(state[2] >>> 0);
  let d = BigInt(state[3] >>> 0);
  let e = BigInt(state[4] >>> 0);
  let f = BigInt(state[5] >>> 0);
  let g = BigInt(state[6] >>> 0);
  let h = BigInt(state[7] >>> 0);
  for (let i = firstRound; i < 64; i++) {
    const rotE = e * 0x100000001n;
    const rotA = a * 0x100000001n;
    const t1 =
      (h +
        ((rotE >> 6n) ^ (rotE >> 11n) ^ (rotE >> 25n)) +
        (g ^ (e & (f ^ g))) +
        BigInt(constants[i]) +
        BigInt(w[i])) &
      M32;
    const t2 =
      (((rotA >> 2n) ^ (rotA >> 13n) ^ (rotA >> 22n)) + ((a & b) | (c & (a | b)))) & M32;
    const na = (t1 + t2) & M32;
    const ne = (d + t1) & M32;
    const nb = a;
    const nc = b;
    const nd = c;
    const nf = e;
    const ng = f;
    const nh = g;
    a = na; b = nb; c = nc; d = nd; e = ne; f = nf; g = ng; h = nh;
  }
  return [Number(a), Number(b), Number(c), Number(d), Number(e), Number(f), Number(g), Number(h)];
}

/** 消息调度表展开（edge-tts 版本：组合旋转 σ，且不加轮常数）。 */
export function expandSchedule(words: number[], firstWord: number): void {
  for (let index = firstWord; index < 64; index++) {
    const x = words[index - 2];
    const y = words[index - 15];
    const s1 = sigma1(x);
    const s0 = sigma0(y);
    words[index] = (s1 + words[index - 7] + s0 + words[index - 16]) >>> 0;
  }
}

/** 由 7 字节盐算出初始状态。 */
export function initWords(salt: Uint8Array): number[] {
  const words: number[] = new Array(64).fill(0);
  words[14] = ((salt[0] << 16) | (salt[1] << 8) | salt[2]) >>> 0;
  words[15] = (((salt[3] << 24) | (salt[4] << 16) | (salt[5] << 8) | salt[6]) >>> 0);
  for (let index = 16; index < 30; index++) {
    let value = SHA256_SCHEDULE[index - 16];
    if (index - 2 >= 14) {
      value +=
        index === 16
          ? (sigma1(words[index - 2]) ^ SHA256_SIGMA1_ADJUSTMENT) >>> 0
          : sigma1(words[index - 2]);
    }
    if (index - 7 >= 14) {
      value += words[index - 7];
    }
    if (index - 15 >= 14) {
      value +=
        index === 29
          ? (sigma0(words[index - 15]) ^ SHA256_SIGMA0_ADJUSTMENT) >>> 0
          : sigma0(words[index - 15]);
    }
    words[index] = value >>> 0;
  }
  words[30] =
    (sigma1(words[28]) +
      words[23] +
      sigma0(words[15]) +
      words[14] +
      SHA256_ADJUSTMENT -
      SHA256_ROUND_CONSTANTS[14]) >>> 0;
  expandSchedule(words, 31);
  return words;
}

export function sha256Init(salt: Uint8Array): number[] {
  const words = initWords(salt);
  const working = sha256Rounds(SHA256_STATE, words, 14, SHA256_BLOCK_CONSTANTS);
  const out: number[] = [];
  for (let i = 0; i < 8; i++) out.push((SHA256_INITIAL[i] + working[i]) >>> 0);
  return out;
}

export function sha256Digest(data: Uint8Array): Uint8Array {
  const total = 57 + data.length;
  const zeros = (((55 - total) % 64) + 64) % 64;
  const msgLen = data.length - 7;
  const padded = new Uint8Array(msgLen + 1 + zeros + 8);
  padded.set(data.subarray(7));
  padded[msgLen] = 0x80;
  const dv = new DataView(padded.buffer);
  const bits = BigInt(total) * 8n;
  dv.setUint32(padded.length - 8, Number((bits >> 32n) & 0xffffffffn), false);
  dv.setUint32(padded.length - 4, Number(bits & 0xffffffffn), false);

  const state = sha256Init(data.subarray(0, 7));
  for (let off = 0; off < padded.length; off += 64) {
    const words: number[] = new Array(64).fill(0);
    // 注意：消息块按大端读取（Python 端是 struct.unpack(">16I", ...)）。
    for (let i = 0; i < 16; i++) words[i] = dv.getUint32(off + i * 4, false);
    expandSchedule(words, 16);
    const working = sha256Rounds(state, words, 0, SHA256_ROUND_CONSTANTS);
    for (let i = 0; i < 8; i++) state[i] = (state[i] + working[i]) >>> 0;
  }
  const out = new Uint8Array(32);
  const odv = new DataView(out.buffer);
  for (let i = 0; i < 8; i++) odv.setUint32(i * 4, state[i], false);
  return out;
}

/** 把字节数组拆成小端 32 位字，长度为奇数时补一个 0。 */
function wordsLe4Even(data: Uint8Array): number[] {
  const padLen = (4 - (data.length % 4)) % 4;
  const padded = new Uint8Array(data.length + padLen);
  padded.set(data);
  const dv = new DataView(padded.buffer);
  const n = padded.length / 4;
  const words: number[] = [];
  for (let i = 0; i < n; i++) words.push(dv.getUint32(i * 4, true));
  if (words.length % 2) words.push(0);
  return words;
}

export function cs64Parts(data: Uint8Array, digest: Uint8Array): any {
  const dv = new DataView(digest.buffer, digest.byteOffset, digest.byteLength);
  const keyA = (dv.getUint32(0, true) | 1) >>> 0;
  const keyB = (dv.getUint32(4, true) | 1) >>> 0;
  const factors = [Math.imul(keyA, CS64_FACTOR) >>> 0, Math.imul(keyB, CS64_FACTOR) >>> 0];
  const terms: number[] = [];
  const offsets: number[] = [];
  CS64_COEFFICIENTS.forEach((co, index) => {
    terms.push(Math.imul(co[0], factors[index % 2]) >>> 0);
    offsets.push(co[1] >>> 0);
  });
  const withLead = new Uint8Array(data.length + 1);
  withLead.set(data, 1);
  const words = wordsLe4Even(withLead);
  words.forEach((word, index) => {
    const even = index % 2 === 0;
    let term = Math.imul(word, even ? keyA : keyB);
    let offset = Math.imul(rol16(word), even ? 0xef0569fb : 0xc31713db);
    if (index === 0) {
      term = (term + Math.imul(CS64_ADJUSTMENT0, factors[0])) >>> 0;
      offset = (offset + CS64_ADJUSTMENT1) >>> 0;
    }
    terms.push(term >>> 0);
    offsets.push(offset >>> 0);
  });
  return { keyA, keyB, factors, terms, offsets, words };
}

export function cs64Digest(data: Uint8Array, digest: Uint8Array): [number, number] {
  const dv = new DataView(digest.buffer, digest.byteOffset, digest.byteLength);
  const keyA = (dv.getUint32(0, true) | 1) >>> 0;
  const keyB = (dv.getUint32(4, true) | 1) >>> 0;
  const factors = [Math.imul(keyA, CS64_FACTOR) >>> 0, Math.imul(keyB, CS64_FACTOR) >>> 0];

  const terms: number[] = [];
  const offsets: number[] = [];
  CS64_COEFFICIENTS.forEach((co, index) => {
    terms.push(Math.imul(co[0], factors[index % 2]) >>> 0);
    offsets.push(co[1] >>> 0);
  });

  const withLead = new Uint8Array(data.length + 1);
  withLead.set(data, 1);
  wordsLe4Even(withLead).forEach((word, index) => {
    const even = index % 2 === 0;
    let term = Math.imul(word, even ? keyA : keyB);
    let offset = Math.imul(rol16(word), even ? 0xef0569fb : 0xc31713db);
    if (index === 0) {
      term = (term + Math.imul(CS64_ADJUSTMENT0, factors[0])) >>> 0;
      offset = (offset + CS64_ADJUSTMENT1) >>> 0;
    }
    terms.push(term >>> 0);
    offsets.push(offset >>> 0);
  });

  let swapAcc = 0;
  let swapLast = 0;
  let st = 0;
  let acc = 0;
  for (let index = 0; index < terms.length; index += 2) {
    const x = terms[index];
    const y = terms[index + 1];
    let t = rol16((offsets[index] + x) >>> 0);
    let q = Math.imul(t, 0x76f50f34) >>> 0;
    swapAcc = (swapAcc + ((Math.imul(rol16(q), 0xc3efea97) + q) >>> 0)) >>> 0;
    t = rol16((offsets[index + 1] + y) >>> 0);
    q = Math.imul(t, 0x1881ce3c) >>> 0;
    swapLast = (Math.imul(rol16(q), 0x35bd1ec9) + q) >>> 0;
    swapAcc = (swapAcc + swapLast) >>> 0;

    st = (Math.imul(st, keyA) + x) >>> 0;
    st = Math.imul(rol16(st), 0xcf98b111) >>> 0;
    st = Math.imul(rol16(st), 0x87085b9f) >>> 0;
    st = Math.imul(rol16(st), 0x12ceb96d) >>> 0;
    st = Math.imul(rol16(st), 0x257e1d83) >>> 0;
    acc = (acc + st) >>> 0;
    let t2 = (Math.imul(st, keyB) + y) >>> 0;
    t2 = Math.imul(rol16(t2), 0xa27416f5) >>> 0;
    t2 = Math.imul(rol16(t2), 0xd38396ff) >>> 0;
    const inner = Math.imul(rol16(t2), 0x7c932b89) >>> 0;
    st = Math.imul(rol16(inner), 0xbfa49f69) >>> 0;
    acc = (acc + st) >>> 0;
  }
  return [(swapLast ^ st) >>> 0, (swapAcc ^ acc) >>> 0];
}

function hexUpper(bytes: Uint8Array): string {
  let s = '';
  for (let i = 0; i < bytes.length; i++) s += bytes[i].toString(16).padStart(2, '0');
  return s.toUpperCase();
}

export function tokenHash(data: Uint8Array): [string, string] {
  const digest = sha256Digest(data);
  const parts = cs64Digest(data, digest);
  const cs = new Uint8Array(8);
  const cdv = new DataView(cs.buffer);
  cdv.setUint32(0, parts[0], true);
  cdv.setUint32(4, parts[1], true);
  return [hexUpper(cs), hexUpper(digest)];
}

/** 生成 Sec-MS-GEC v2 令牌，形如 <16 位十六进制>-<64 位十六进制>。 */
export function generateSecMsGecV2(unixTimestamp?: number): string {
  let ticks = unixTimestamp === undefined ? Date.now() / 1000 : unixTimestamp;
  ticks += WIN_EPOCH;
  ticks -= ticks % 300;
  ticks *= 1e7;
  const strToHash = ticks.toFixed(0) + TRUSTED_CLIENT_TOKEN;
  const data = new TextEncoder().encode(strToHash);
  const parts = tokenHash(data);
  return parts[0] + '-' + parts[1];
}
