/** 试卷数据结构与解析（对应 Python 端 youthelper/models.py）。 */

export const TYPE_NAMES: Record<number, string> = {
  1: '听后选择',
  2: '听判断',
  3: '听选信息',
  4: '听后回答',
  5: '听后转述',
  6: '朗读短文',
  7: '模仿朗读',
  8: '句子朗读',
  9: '单词朗读',
  10: '短文朗读',
};

export const OBJECTIVE_TYPES = [1, 2, 3];
export const ORAL_TYPES = [4, 5, 6, 7, 8, 9, 10];

export interface Answer {
  answer_id: number;
  content: string;
  is_right: boolean;
  sort: number;
  type: number;
}

export interface Item {
  item_id: number;
  sort: number;
  content: string;
  score: number;
  answers: Answer[];
  had_do: boolean;
  answered: string;
  from_cache?: boolean;   // 答案来自本机答案库
}

export interface Info {
  info_id: number;
  sort: number;
  type: number;
  content: string;
  tapescripts: string;
  ref_text: string;
  sound_source: string;
  content_source_sound: string;
  items: Item[];
  score: number;
  sound_parm: Record<string, any>;
  from_cache?: boolean;   // 参考文本来自本机答案库
}

export interface Question {
  qs_id: number;
  sort: number;
  content: string;
  title: string;
  sound_source: string;
  infos: Info[];
}

export interface Paper {
  paper_id: number;
  paper_name: string;
  cat: string;
  source: string;
  questions: Question[];
}

const SECTION_RE = /^\s*[（(]?[一二三四五六七八九十]+\s*[、,.．]\s*([^（(，,]{2,20})/;
const LEADING_NUM_RE = /^\s*\d+\s*[.、．)]/;

export function textOf(v: any): string {
  if (v === null || v === undefined) return '';
  if (typeof v === 'string') return v.replace(/\u200b/g, '').trim();
  return String(v);
}

export function answerLetter(a: Answer): string {
  const c = (a.content || '').trim();
  if (!c) return '';
  const first = c[0];
  return /[a-zA-Z]/.test(first) ? first.toUpperCase() : '';
}

export function answerText(a: Answer): string {
  return (a.content || '').replace(/^[A-Za-z][\.、．)）]\s*/, '').trim();
}

export function rightAnswers(it: Item): Answer[] {
  return (it.answers || []).filter((a) => a.is_right);
}

export function rightLetters(it: Item): string[] {
  return rightAnswers(it).map(answerLetter).filter((s) => !!s);
}

export function isObjective(it: Item): boolean {
  const r = rightAnswers(it);
  return r.length > 0 && r.every((a) => !!answerLetter(a));
}

export function references(it: Item): string[] {
  return (it.answers || []).filter((a) => !!a.content).map((a) => a.content);
}

export function typeName(t: number): string {
  return TYPE_NAMES[t] || ('题型' + t);
}

export function infoTypeName(i: Info): string {
  return typeName(i.type);
}

export function infoAudio(i: Info): string {
  return i.content_source_sound || i.sound_source || '';
}

export function coreType(i: Info): string {
  return (i.sound_parm && i.sound_parm.coreType) || '';
}

export function speakText(i: Info): string {
  if (i.ref_text) return i.ref_text;
  for (const it of i.items || []) {
    const refs = references(it);
    if (refs.length) {
      return refs.reduce((best, cur) => (cur.length > best.length ? cur : best), refs[0]);
    }
  }
  return i.tapescripts || '';
}

export function stemOf(it: Item): string {
  const content = (it.content || '').trim();
  if (!content) return it.sort + '.';
  if (LEADING_NUM_RE.test(content)) return content;
  return it.sort + '. ' + content;
}

export function paperItems(p: Paper): Item[] {
  const out: Item[] = [];
  for (const q of p.questions || []) for (const i of q.infos || []) out.push(...i.items);
  return out;
}

export function paperInfos(p: Paper): Info[] {
  const out: Info[] = [];
  for (const q of p.questions || []) out.push(...q.infos || []);
  return out;
}

export function totalScore(p: Paper): number {
  return paperItems(p).reduce((s, it) => s + (it.score || 0), 0);
}

function parseAnswers(raw: any): Answer[] {
  const out: Answer[] = [];
  if (!Array.isArray(raw)) return out;
  for (const a of raw) {
    if (!a || typeof a !== 'object') continue;
    out.push({
      answer_id: a.answer_id || 0,
      content: textOf(a.content),
      is_right: !!a.is_right,
      sort: a.sort || 0,
      type: a.type || 0,
    });
  }
  return out;
}

export function parsePaper(data: any, paperId?: number, source = ''): Paper {
  if (!data || typeof data !== 'object') {
    return { paper_id: paperId || 0, paper_name: '', cat: '', source, questions: [] };
  }
  let inner: any = data;
  if (inner.data && typeof inner.data === 'object') inner = inner.data;
  if (!inner.questions && inner.data && typeof inner.data === 'object') inner = inner.data;

  const paper: Paper = {
    paper_id: inner.paper_id || data.paper_id || paperId || 0,
    paper_name: textOf(inner.paper_name || data.paper_name),
    cat: textOf(inner.cat),
    source,
    questions: [],
  };

  const questions = Array.isArray(inner.questions) ? inner.questions : [];
  for (const q of questions) {
    if (!q || typeof q !== 'object') continue;
    const content = textOf(q.content);
    const m = SECTION_RE.exec(content);
    const question: Question = {
      qs_id: q.qs_id || 0,
      sort: q.sort || 0,
      content,
      title: m ? m[1].trim() : '',
      sound_source: q.sound_source || '',
      infos: [],
    };
    const infos = Array.isArray(q.infos) ? q.infos : [];
    for (const info of infos) {
      if (!info || typeof info !== 'object') continue;
      const sp = info.sound_parm && typeof info.sound_parm === 'object' ? info.sound_parm : {};
      const i: Info = {
        info_id: info.info_id || 0,
        sort: info.sort || 0,
        type: info.type || 0,
        content: textOf(info.content),
        tapescripts: textOf(info.tapescripts),
        ref_text: textOf(sp.refText),
        sound_source: info.sound_source || '',
        content_source_sound: info.content_source_sound || '',
        items: [],
        score: 0,
        sound_parm: sp,
      };
      const items = Array.isArray(info.items) ? info.items : [];
      for (const it of items) {
        if (!it || typeof it !== 'object') continue;
        i.items.push({
          item_id: it.item_id || 0,
          sort: it.sort || 0,
          content: textOf(it.content),
          score: it.score || 0,
          answers: parseAnswers(it.answers),
          had_do: !!it.had_do,
          answered: it.answered || '',
        });
      }
      question.infos.push(i);
    }
    paper.questions.push(question);
  }
  return paper;
}
