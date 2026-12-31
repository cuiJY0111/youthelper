/**
 * 本机答案库：把「题目完全相同」的题目的答案存下来，下次遇到一样的题直接复用。
 *
 * - 指纹 = 题型 + 题干（去掉空格、标点、大小写后取 md5），所以选项顺序换了也能认出来；
 * - 存的是选项的文字而不是字母，换了顺序也不会答错；
 * - 不分账号：谁在这台电脑上答过，后面谁遇到同样的题都能用。
 */

import { Info, Item, ORAL_TYPES, Paper, rightAnswers, speakText } from './models';
import { md5Hex } from './md5';

export interface CacheEntry {
  key: string;        // 指纹
  type: number;       // 题型
  stem: string;       // 题干（规范化后的）
  options: string[];  // 全部选项文字（规范化）
  right: string[];    // 正确选项文字（规范化）
  ref: string;        // 口语题的参考文本
  updated: number;
}

export interface AnswerCache {
  read(): Promise<CacheEntry[]>;
  write(entries: CacheEntry[]): Promise<void>;
  clear(): Promise<void>;
}

export const MAX_ENTRIES = 5000;

/** 去掉空白、标点、大小写差异，让「同一道题」在不同卷子里能对上。 */
export function normalizeText(s: any): string {
  return String(s === null || s === undefined ? '' : s)
    .replace(/[\u200b-\u200f\ufeff]/g, '')
    .replace(/[\s\u00a0]+/g, '')
    .replace(/[，。、；：？！…·,.;:?!"'“”‘’()（）《》〈〉<>【】\[\]{}｛｝—\-_~`]/g, '')
    .toLowerCase();
}

/** 题干前面的题号（"1." "2、" "3)"）：同一道题在不同卷子里题号常常不同，指纹要去掉它。 */
export const LEAD_NUM_RE = /^\s*\d+\s*[.、．)）]\s*/;

export function stripLeadNum(s: any): string {
  return String(s === null || s === undefined ? '' : s).replace(LEAD_NUM_RE, '');
}

/**
 * 题干优先；口语题常常没有题干，就用题目说明 + 听力原文片段做指纹。
 *
 * 注意：**光看题干不够**。优题网同一句英文题干会配不同的录音（例如
 * "What is David looking for?" 在两套卷子里对应两段不同的对话，选项集合也不同），
 * 光按题干复用会把答案套到另一段录音上。所以凡是带录音的题，指纹里都带上
 * 题组里的录音地址和听力原文，确保「同一段录音 + 同一道题」才算同一题。
 */
export function keyOf(it: Item, info: Info): string {
  const type = info.type;
  const stem = normalizeText(stripLeadNum(it.content));
  const audio = audioId(info);
  if (stem) {
    if (audio) return md5Hex(type + '|A|' + stem + '|' + audio);
    return md5Hex(type + '|S|' + stem);
  }
  const ctx = normalizeText(info.content);
  const hint = normalizeText(info.ref_text || info.tapescripts || '').slice(0, 200);
  return md5Hex(type + '|V|' + ctx + '|' + hint + '|' + audio);
}

/**
 * 题组录音的身份。
 * 优先用**听力原文**：同一段录音在不同卷子里音频文件名会变
 * （"2-4_eK1C2Tm_v2.mp3" vs "2-4_ZIvr65e_tHtl20a_v2_0Fgtqgl.mp3"），
 * 但听力原文不变，所以原文才是跨卷稳定的身份；没有原文时才退回音频地址。
 */
export function audioId(info: Info): string {
  // 听力原文要用完整内容：只取开头一段的话，两段开头相同的长对话会误判成同一段录音
  const script = normalizeText(info.tapescripts || '');
  if (script) return script;
  const src = String(info.content_source_sound || info.sound_source || '');
  if (!src) return '';
  const tail = (src.split('/').pop() || src).split('?')[0];
  return tail ? normalizeText(tail) : '';
}

/**
 * 选项文字要抹掉前面的字母（"B. A photographer" → "a photographer"），
 * 否则同一道题只要选项顺序变了就再也匹配不上。
 */
export function optionText(a: any): string {
  const raw = String(a && a.content !== undefined ? a.content : a === null || a === undefined ? '' : a);
  return normalizeText(raw.replace(/^[A-Za-z]\s*[.、．)）:：]\s*/, ''));
}

/**
 * 口语题真正能朗读的「参考答案」。
 * 特别注意：**不能**拿听力原文（tapescripts）顶替 —— 那是听力材料，不是答案，
 * 拿它去朗读会被判成跑题、分数反而更低。
 * 这里和引擎 speakText() 的取法保持一致（引擎朗读什么，答案库就存什么），
 * 只有当 speakText() 退化成听力原文时才判定为「没有参考答案」。
 */
export function oralRefText(info: Info): string {
  const text = (speakText(info) || '').trim();
  if (!text) return '';
  const script = (info.tapescripts || '').trim();
  if (script && text === script) return '';   // 只是听力原文，不能当答案
  return text;
}

/** 从一份试卷里把「有答案的题」抽出来存进答案库。 */
export function collectEntries(paper: Paper): CacheEntry[] {
  const out: CacheEntry[] = [];
  const now = Date.now();
  for (const q of paper.questions || []) {
    for (const info of q.infos || []) {
      const oral = ORAL_TYPES.indexOf(info.type) >= 0;
      for (const it of info.items || []) {
        const key = keyOf(it, info);
        if (!key) continue;
        const rights = rightAnswers(it);
        if (rights.length) {
          out.push({
            key,
            type: info.type,
            stem: normalizeText(it.content),
            options: (it.answers || []).map((a: any) => optionText(a)),
            right: rights.map((a: any) => optionText(a)),
            ref: '',
            updated: now,
          });
          continue;
        }
        if (oral) {
          const text = oralRefText(info);
          if (!text) continue;
          out.push({
            key,
            type: info.type,
            stem: normalizeText(it.content),
            options: [],
            right: [],
            ref: text,
            updated: now,
          });
        }
      }
    }
  }
  return out;
}

/** 把答案库里记住的答案填回试卷里（只填试卷自己没给答案的题）。返回命中题数。 */
export function applyEntries(paper: Paper, entries: CacheEntry[]): number {
  const map = new Map<string, CacheEntry>();
  for (const e of entries || []) if (e && e.key) map.set(e.key, e);
  let hits = 0;
  for (const q of paper.questions || []) {
    for (const info of q.infos || []) {
      const oral = ORAL_TYPES.indexOf(info.type) >= 0;
      for (const it of info.items || []) {
        const e = map.get(keyOf(it, info));
        if (!e) continue;
        if (oral) {
          // 只有现成的参考答案才能回填；宁可没有，也别拿听力原文去朗读
          if (!info.ref_text && e.ref) {
            info.ref_text = e.ref;
            info.from_cache = true;
            it.from_cache = true;
            hits += 1;
          }
          continue;
        }
        if (rightAnswers(it).length) continue;   // 试卷自带答案，不用缓存
        if (!e.right || !e.right.length) continue;
        let n = 0;
        for (const a of it.answers || []) {
          if (e.right.indexOf(optionText(a)) >= 0) {
            a.is_right = true;
            n += 1;
          }
        }
        if (n) {
          it.from_cache = true;
          hits += 1;
        }
      }
    }
  }
  return hits;
}

/** 合并新旧条目：已有答案的条目不要被空答案覆盖。 */
export function mergeEntries(oldEntries: CacheEntry[], fresh: CacheEntry[]): CacheEntry[] {
  const map = new Map<string, CacheEntry>();
  for (const e of oldEntries || []) if (e && e.key) map.set(e.key, e);
  for (const e of fresh || []) {
    if (!e || !e.key) continue;
    const prev = map.get(e.key);
    if (prev && prev.right && prev.right.length && !(e.right && e.right.length)) continue;
    map.set(e.key, e);
  }
  const list = Array.from(map.values());
  list.sort((a: any, b: any) => (b.updated || 0) - (a.updated || 0));
  return list.slice(0, MAX_ENTRIES);
}

export function memoryCache(initial: CacheEntry[] = []): AnswerCache {
  let data: CacheEntry[] = initial.slice();
  return {
    async read() { return data.slice(); },
    async write(entries: CacheEntry[]) { data = (entries || []).slice(); },
    async clear() { data = []; },
  };
}

/** 浏览器 / 安卓版：放 localStorage。 */
export function localCache(key = 'yh-answer-cache'): AnswerCache {
  return {
    async read() {
      try {
        const raw = localStorage.getItem(key) || '';
        const arr = raw ? JSON.parse(raw) : [];
        return Array.isArray(arr) ? arr : [];
      } catch (e) { return []; }
    },
    async write(entries: CacheEntry[]) {
      try { localStorage.setItem(key, JSON.stringify(entries || [])); } catch (e) { /* 忽略 */ }
    },
    async clear() {
      try { localStorage.removeItem(key); } catch (e) { /* 忽略 */ }
    },
  };
}
