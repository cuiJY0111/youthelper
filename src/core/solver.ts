/**
 * 自动作答：把标准答案翻译成优题网的提交载荷（对应 Python 端 youthelper/solver.py）。
 */

import { Answer, Info, Item, ORAL_TYPES, Paper, Question, answerText, rightAnswers, typeName } from './models';

export const MODE_RADIO = 'radio';
export const MODE_FILL = 'fill';
export const MODE_RECORD = 'record';
export const MODE_NONE = 'none';

/** 题型编码 → 作答方式。 */
export function modeOf(infoType: number): string {
  if (infoType === 3) return MODE_FILL;
  if (infoType === 1 || infoType === 2) return MODE_RADIO;
  if (ORAL_TYPES.indexOf(infoType) >= 0) return MODE_RECORD;
  return MODE_NONE;
}

export interface SolveItem {
  sort: number;
  item_id: number;
  sound: any;
  answers: any;
}

export interface SolveRecord {
  paper_id: number;
  info_id: number;
  sort_info: number;
  sort_question: number;
  status: number;
  homework_id?: any;
  items: SolveItem[];
}

/** 作答方式：正常作答 / 交白卷（全部留空）/ 压分（按分数压）。 */
export interface SolveOptions {
  blank?: boolean;
  pressDrop?: number;    // 少拿多少分
  pressTarget?: number;  // 或者：目标总分
}

export interface RecordMeta {
  info_id: number;
  mode: string;
  type: number;
  type_name: string;
  group: string;
  sort_info: number;
  sort_question: number;
  items: number;
}

function blankItem(item: Item): SolveItem {
  return { sort: item.sort, item_id: item.item_id, sound: {}, answers: '' };
}

function answeredItem(item: Item, mode: string): SolveItem {
  const out: SolveItem = { sort: item.sort, item_id: item.item_id, sound: {}, answers: [] };
  if (mode === MODE_RADIO) {
    const right = rightAnswers(item);
    if (right.length) {
      out.answers = right.map((a: Answer) => ({ answer_id: a.answer_id, content: a.content }));
    }
  } else if (mode === MODE_FILL) {
    const fills: any[] = [];
    for (const a of item.answers || []) {
      const text = answerText(a) || a.content;
      fills.push({ answer_id: a.answer_id, sort: a.sort, answer: text, content: text });
    }
    out.answers = fills;
  }
  return out;
}

export class SolvePlan {
  paper: Paper;
  homeworkId: any;
  options: SolveOptions;
  records: SolveRecord[] = [];
  recordMeta: RecordMeta[] = [];
  manual: Array<[Question, Info]> = [];
  skipped: Array<[Question, Info]> = [];
  sounds: Record<string, any> = {};
  blankMode = false;                 // 白卷：所有题都留空
  pressedItems = 0;                  // 压分：故意少答对的题数
  pressedPoints = 0;                 // 压分：实际压掉了多少分
  pressedTarget = 0;                 // 压分：目标总分
  suppressVoice: Set<number> = new Set();   // 压分时不给录音的口语题组
  private pressCandidates: Array<{ rec: SolveRecord; item: Item }> = [];

  constructor(paper: Paper, homeworkId?: any, options?: SolveOptions) {
    this.paper = paper;
    this.homeworkId = homeworkId;
    this.options = Object.assign({ blank: false, pressDrop: 0, pressTarget: 0 }, options || {});
    this.blankMode = !!this.options.blank;
    this.build();
  }

  metaOf(infoId: number): RecordMeta | null {
    for (const m of this.recordMeta) if (m.info_id === infoId) return m;
    return null;
  }

  attachSound(infoId: number, sound: any): boolean {
    this.sounds[String(infoId)] = sound;
    for (const rec of this.records) {
      if (rec.info_id === infoId) {
        for (const it of rec.items) {
          if (!it.sound || (typeof it.sound === 'object' && Object.keys(it.sound).length === 0)) {
            it.sound = sound;
          }
        }
        return true;
      }
    }
    return false;
  }

  private build(): void {
    const qsList = this.paper.questions || [];
    const lastQ = qsList.length - 1;
    for (let qi = 0; qi < qsList.length; qi++) {
      const q = qsList[qi];
      const infos = q.infos || [];
      const lastI = infos.length - 1;
      for (let ii = 0; ii < infos.length; ii++) {
        const info = infos[ii];
        const mode = modeOf(info.type);
        const isLast = qi === lastQ && ii === lastI;
        const rec: SolveRecord = {
          paper_id: this.paper.paper_id,
          info_id: info.info_id,
          sort_info: info.sort,
          sort_question: q.sort,
          status: isLast ? 2 : 1,
          items: [],
        };
        if (this.homeworkId) rec.homework_id = this.homeworkId;
        const meta: RecordMeta = {
          info_id: info.info_id,
          mode,
          type: info.type,
          type_name: typeName(info.type),
          group: q.title || '',
          sort_info: info.sort,
          sort_question: q.sort,
          items: (info.items || []).length,
        };

        if (mode === MODE_RECORD) {
          this.manual.push([q, info]);
          rec.items = (info.items || []).map(blankItem);
          this.records.push(rec);
          this.recordMeta.push(meta);
          continue;
        }

        if (mode === MODE_NONE) {
          if ((info.items || []).length && !(info.items || []).some((it) => (it.answers || []).length)) {
            this.skipped.push([q, info]);
          }
          rec.items = (info.items || []).map(blankItem);
          this.records.push(rec);
          this.recordMeta.push(meta);
          continue;
        }

        if (this.blankMode) {
          rec.items = (info.items || []).map(blankItem);
          this.records.push(rec);
          this.recordMeta.push(meta);
          continue;
        }

        rec.items = (info.items || []).map((it) => {
          const sol = answeredItem(it, mode);
          // 只有真的答上了的题才配当「压分」的对象
          if (Array.isArray(sol.answers) && sol.answers.length) {
            this.pressCandidates.push({ rec, item: it });
          }
          return sol;
        });
        this.records.push(rec);
        this.recordMeta.push(meta);
      }
    }
    this.applyPress();
  }

  /** 这份卷子的满分（所有题目的分值加起来）。 */
  get fullScore(): number {
    let n = 0;
    for (const q of this.paper.questions || []) {
      for (const i of q.infos || []) {
        for (const it of i.items || []) n += it.score || 0;
      }
    }
    return n;
  }

  /**
   * 压分：按「分」压。
   * pressDrop   = 少拿多少分（比如少拿 4 分）
   * pressTarget = 或者直接给目标总分（比如满分 40、想要 36 分）
   * 从所有能扣分的题里挑一组，分数加起来刚好够扣到目标，把它们留空
   * （口语题则是不录音），最后成绩就落在目标附近。
   */
  private applyPress(): void {
    if (this.blankMode) return;
    const full = this.fullScore;
    const drop = Number(this.options.pressDrop) || 0;
    const target = Number(this.options.pressTarget) || 0;
    if (!isFinite(drop) && !isFinite(target)) return;
    if (drop <= 0 && target <= 0) return;
    const need = target > 0 ? full - target : drop;   // 至少要扣掉多少分
    if (need <= 0) return;                             // 目标不低于满分，不用压
    this.pressedTarget = target > 0 ? target : Math.max(0, full - drop);

    // 候选：能扣分的客观题 + 整组能扣分的口语题
    const cands: Array<{ score: number; apply: () => void }> = [];
    for (const c of this.pressCandidates) {
      const score = c.item.score || 0;
      if (score <= 0) continue;
      cands.push({
        score,
        apply: () => {
          const idx = c.rec.items.findIndex((x) => x.item_id === c.item.item_id);
          if (idx < 0) return;
          c.rec.items[idx] = blankItem(c.item);
          this.pressedItems += 1;
        },
      });
    }
    for (const [, info] of this.manual) {
      const score = (info.items || []).reduce((s: number, it: any) => s + (it.score || 0), 0);
      if (score <= 0) continue;
      cands.push({
        score,
        apply: () => {
          this.suppressVoice.add(info.info_id);
          this.pressedItems += 1;
        },
      });
    }
    if (!cands.length) return;

    // 0/1 背包：分数放大 10 倍取整，算出所有能凑出来的组合
    const SCALE = 10;
    const total = Math.round(full * SCALE) + 10 * SCALE;
    const reach = new Array(cands.length + 1).fill(null).map(() => new Set<number>());
    reach[0].add(0);
    for (let i = 0; i < cands.length; i++) {
      const w = Math.round(cands[i].score * SCALE);
      for (const s of reach[i]) {
        reach[i + 1].add(s);
        if (s + w <= total) reach[i + 1].add(s + w);
      }
    }
    const needS = Math.round(need * SCALE);
    // 先找「刚好够扣到目标」的最小组合；目标扣不动就退到能扣的最大的组合
    let sum = 0;
    for (const s of reach[cands.length]) if (s >= needS && (sum === 0 || s < sum)) sum = s;
    if (sum === 0) {
      for (const s of reach[cands.length]) if (s > sum) sum = s;
    }
    if (sum === 0) {
      // 一分都扣不动：压掉分值最小的那一项，至少让分数降一点
      let mi = 0;
      for (let i = 1; i < cands.length; i++) if (cands[i].score < cands[mi].score) mi = i;
      cands[mi].apply();
      this.pressedPoints += cands[mi].score;
      return;
    }
    // 回溯出选了哪些
    const picked = new Set<number>();
    let cur = sum;
    for (let i = cands.length - 1; i >= 0; i--) {
      if (reach[i].has(cur)) continue;
      picked.add(i);
      cur -= Math.round(cands[i].score * SCALE);
    }
    for (const i of picked) {
      cands[i].apply();
      this.pressedPoints += cands[i].score;
    }
  }

  get autoCount(): number {
    let n = 0;
    for (const r of this.records) {
      for (const it of r.items) {
        if (Array.isArray(it.answers) && it.answers.length) n++;
      }
    }
    return n;
  }

  get manualCount(): number {
    let n = 0;
    for (const [, info] of this.manual) n += (info.items || []).length;
    return n;
  }

  get voiceCount(): number {
    return Object.keys(this.sounds).filter((k) => this.sounds[k]).length;
  }

  summary(): any {
    return {
      paper_id: this.paper.paper_id,
      paper_name: this.paper.paper_name,
      total_items: this.paperItemsCount(),
      auto_items: this.autoCount,
      manual_items: this.manualCount,
      voice_items: this.voiceCount,
      records: this.records.length,
      blank: this.blankMode,
      pressed_items: this.pressedItems,
      pressed_points: this.pressedPoints,
      pressed_target: this.pressedTarget,
      suppressed_voice: this.suppressVoice.size,
    };
  }

  private paperItemsCount(): number {
    let n = 0;
    for (const q of this.paper.questions || []) {
      for (const i of q.infos || []) n += (i.items || []).length;
    }
    return n;
  }
}
