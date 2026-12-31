/**
 * 口语题自动作答 + 高层求解流程（对应 Python 端 youthelper/voice_solver.py 与 engine.py）。
 *
 * 流程：参考文本 → 语音合成 → 官方语音评分 → 塞进提交载荷的 sound 字段。
 */

import { APIError, YouTiAPI, loadPaper } from './api';
import { AnswerCache, applyEntries, collectEntries, mergeEntries } from './answerCache';
import { Info, Paper, Question, infoTypeName, parsePaper, paperItems, references, speakText } from './models';
import { SolveOptions, SolvePlan } from './solver';
import { VoicePlatform, synthesize } from './voice';

export interface VoiceTask {
  question: Question;
  info: Info;
  text: string;
  variants: string[];
  score: number | null;
  soundId: string;
  soundUrl: string;
  engine: string;
  error: string;
}

export function newVoiceTask(question: Question, info: Info, text: string, variants: string[]): VoiceTask {
  return {
    question,
    info,
    text,
    variants,
    score: null,
    soundId: '',
    soundUrl: '',
    engine: '',
    error: '',
  };
}

export function taskOk(task: VoiceTask): boolean {
  return task.score !== null && task.score !== undefined;
}

/** 语音评分结果 → 提交载荷里的 sound 对象。 */
export function taskToSound(task: VoiceTask): any {
  if (!taskOk(task)) return {};
  return { score: task.score, sound_id: task.soundId, sound_url: task.soundUrl };
}

export function taskSummary(task: VoiceTask): any {
  return {
    info_id: task.info.info_id,
    type: infoTypeName(task.info),
    core_type: (task.info.sound_parm && task.info.sound_parm.coreType) || '',
    text: task.text,
    score: task.score,
    sound_id: task.soundId,
    engine: task.engine,
    error: task.error,
  };
}

/** 从试卷里挑出所有需要录音的题组，并准备要读的文本。 */
export function collectTasks(paper: Paper): VoiceTask[] {
  const tasks: VoiceTask[] = [];
  for (const q of paper.questions || []) {
    for (const info of q.infos || []) {
      if ([4, 5, 6, 7, 8, 9, 10].indexOf(info.type) < 0) continue;
      const text = (speakText(info) || '').trim();
      if (!text) continue;
      const variants = [text];
      if (info.type === 4 || info.type === 5) {
        const refs: string[] = [];
        for (const it of info.items || []) refs.push(...references(it));
        const seen = new Set<string>([text]);
        const sorted = refs.slice().sort((a, b) => b.length - a.length);
        for (const r of sorted) {
          const v = (r || '').trim();
          if (v && !seen.has(v)) {
            seen.add(v);
            variants.push(v);
          }
        }
      }
      tasks.push(newVoiceTask(q, info, text, variants.slice(0, 3)));
    }
  }
  return tasks;
}

function bytesToB64(bytes: Uint8Array): string {
  let bin = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode.apply(null, Array.from(bytes.subarray(i, i + chunk)) as any);
  }
  if (typeof btoa === 'function') return btoa(bin);
  return Buffer.from(bytes).toString('base64');
}

/** 合成 → 评分 → 回填 task。 */
export async function runTask(
  api: YouTiAPI,
  task: VoiceTask,
  platform: VoicePlatform,
  onProgress?: (task: VoiceTask, message: string) => void,
): Promise<VoiceTask> {
  let best: any = null;
  for (let idx = 0; idx < task.variants.length; idx++) {
    const variant = task.variants[idx];
    let wav: Uint8Array;
    try {
      const res = await synthesize(variant, platform);
      wav = res.wav;
      task.engine = res.engine;
    } catch (e: any) {
      task.error = e && e.message ? e.message : String(e);
      break;
    }
    if (onProgress) onProgress(task, '合成第 ' + (idx + 1) + '/' + task.variants.length + ' 段语音…');
    let scored: any;
    try {
      scored = await api.soundScore(bytesToB64(wav), task.info.sound_parm);
    } catch (e: any) {
      task.error = '语音评分失败：' + (e && e.message ? e.message : e);
      break;
    }
    const score = scored && scored.score;
    if (score === null || score === undefined) {
      task.error = '语音评分接口未返回分数';
      break;
    }
    if (!best || (score || 0) > (best.score || 0)) {
      best = {
        score,
        sound_id: scored.sound_id || '',
        sound_url: scored.sound_url || '',
      };
    }
  }
  if (best) {
    task.score = best.score;
    task.soundId = best.sound_id;
    task.soundUrl = best.sound_url;
    task.error = '';
  }
  return task;
}

export interface SolveResult {
  paper: Paper | null;
  plan: SolvePlan | null;
  voiceTasks: VoiceTask[];
  cacheHits: number;
  cacheSaved: number;
  submitted: number;
  report: any;
  errors: string[];
  engine: string;
  notes: string[];
  recordsDetail: any[];
  verified: { checked: boolean; done: number; total: number; note: string };
  reportError: string;
  reportBody: any;
  homeworkCheck: { ok: boolean; checked: boolean; message: string };
}

export function newSolveResult(): SolveResult {
  return {
    paper: null,
    plan: null,
    voiceTasks: [],
    cacheHits: 0,
    cacheSaved: 0,
    submitted: 0,
    report: null,
    errors: [],
    engine: '',
    notes: [],
    recordsDetail: [],
    verified: { checked: false, done: 0, total: 0, note: '' },
    reportError: '',
    reportBody: {},
    homeworkCheck: { ok: true, checked: false, message: '' },
  };
}

export function resultSummary(res: SolveResult): any {
  const s = res.plan ? res.plan.summary() : {};
  return Object.assign({}, s, {
    submitted: res.submitted,
    voice_done: res.voiceTasks.filter((t) => taskOk(t)).length,
    voice_total: res.voiceTasks.length,
    engine: res.engine,
  });
}

/** 校验「作业关联的试卷」与「当前提交的试卷」是否一致。 */
export async function checkHomework(api: YouTiAPI, homeworkId: any, paperId: any): Promise<any> {
  const out = { ok: true, checked: false, message: '' };
  let info: any;
  try {
    info = await api.homeworkInfo(homeworkId);
  } catch (e: any) {
    out.message = '未能校验作业归属（' + (e && e.message ? e.message : e) + '）';
    return out;
  }
  out.checked = true;
  const hp = info.paper_id || (info.paper || {}).paper_id;
  if (!hp) return out;
  if (String(hp) !== String(paperId)) {
    out.ok = false;
    out.message =
      '作业 homework_id=' +
      homeworkId +
      ' 关联的是试卷 paper_id=' +
      hp +
      '，当前打开的是 paper_id=' +
      paperId +
      '，提交不会计到这份作业上。';
  }
  return out;
}

/** 提交后回读试卷，核对服务端是否真的记录了作答。 */
export async function verifySubmission(api: YouTiAPI, paperId: any, homeworkId?: any): Promise<any> {
  const out: any = { checked: false, done: 0, total: 0, note: '' };
  for (const choice of [0, 1]) {
    let raw: any;
    try {
      raw = await api.paperDo(paperId, choice, homeworkId);
    } catch (e) {
      continue;
    }
    let items: any[] = [];
    try {
      items = paperItems(parsePaper(raw, paperId));
    } catch (e) {
      items = [];
    }
    if (!items.length) continue;
    out.checked = true;
    out.done = items.filter((it: any) => it.had_do).length;
    out.total = items.length;
    out.note = '已回读服务端作答记录：' + out.done + '/' + out.total + ' 题标记为已作答';
    return out;
  }
  out.note = '服务端未开放试卷回读（公开试卷或无做题权限），无法自动复查';
  return out;
}

export type ProgressFn = (message: string) => void;
export type StepFn = (phase: string, cur: number, total: number, message: string) => void;

/** 完整跑一遍：解析试卷 → 作答方案 → 语音评分 → 提交 → 复查 → 取分。 */
export async function solvePaper(
  api: YouTiAPI,
  paperId: any,
  source: string,
  homeworkId: any,
  submit: boolean,
  useVoice: boolean,
  platform: VoicePlatform,
  onProgress?: ProgressFn,
  onStep?: StepFn,
  opts?: SolveOptions & { cache?: AnswerCache },
): Promise<SolveResult> {
  const res = newSolveResult();
  const say = (m: string) => {
    if (onProgress) onProgress(m);
  };
  const step = (phase: string, cur: number, total: number, m: string) => {
    if (onStep) onStep(phase, cur, total, m);
  };

  say('正在读取试卷…');
  step('prepare', 0, 0, '正在读取试卷…');
  const paper = await loadPaper(api, paperId, source, homeworkId, (m) => {
    res.notes.push(m);
    say(m);
  });
  res.paper = paper;

  // 本机答案库：先查有没有以前答过的同样的题，再把这次学到的答案存进去
  const cache = opts && opts.cache;
  if (cache) {
    try {
      const entries = await cache.read();
      res.cacheHits = applyEntries(paper, entries);
      if (res.cacheHits) say('本机答案库命中 ' + res.cacheHits + ' 道题，直接复用已有答案。');
      const fresh = collectEntries(paper);
      if (fresh.length) {
        await cache.write(mergeEntries(entries, fresh));
        res.cacheSaved = fresh.length;
      }
    } catch (e: any) {
      say('答案库读取失败（不影响作答）：' + (e && e.message ? e.message : String(e)));
    }
  }

  res.plan = new SolvePlan(paper, homeworkId, {
    blank: !!(opts && opts.blank),
    pressDrop: opts && opts.pressDrop !== undefined ? Number(opts.pressDrop) : 0,
    pressTarget: opts && opts.pressTarget !== undefined ? Number(opts.pressTarget) : 0,
  });

  if (homeworkId) {
    step('check', 0, 0, '正在核对作业与试卷的对应关系…');
    res.homeworkCheck = await checkHomework(api, homeworkId, paper.paper_id);
    if (!res.homeworkCheck.ok) {
      res.errors.push(res.homeworkCheck.message);
      say(res.homeworkCheck.message);
      step('check', 0, 0, res.homeworkCheck.message);
      return res;
    }
  }

  if (useVoice && !res.plan.blankMode) {
    const tasks = collectTasks(paper);
    if (tasks.length) {
      say('共 ' + tasks.length + ' 道口语题需要录音，正在准备语音引擎…');
      step('voice', 0, tasks.length, '共 ' + tasks.length + ' 道口语题需要录音，正在准备语音引擎…');
      for (let i = 0; i < tasks.length; i++) {
        const t = tasks[i];
        if (res.plan.suppressVoice.has(t.info.info_id)) {
          say(infoTypeName(t.info) + '：按压分设置，这道题不录音（记 0 分）');
          step('voice', i + 1, tasks.length, '按压分设置跳过 ' + infoTypeName(t.info));
          continue;
        }
        say(infoTypeName(t.info) + '：正在合成语音并评分…');
        step('voice', i, tasks.length, '第 ' + (i + 1) + '/' + tasks.length + ' 题 · ' + infoTypeName(t.info) + '：正在合成语音并评分（网络慢时要多等一会儿）');
        try {
          await runTask(api, t, platform, (tk, m) =>
            step('voice', i, tasks.length, '第 ' + (i + 1) + '/' + tasks.length + ' 题 · ' + infoTypeName(tk.info) + '：' + m)
          );
        } catch (e: any) {
          t.error = e && e.message ? e.message : String(e);
        }
        step('voice', i + 1, tasks.length, '第 ' + (i + 1) + '/' + tasks.length + ' 题完成');
        if (taskOk(t)) {
          res.plan.attachSound(t.info.info_id, taskToSound(t));
        } else {
          res.errors.push(infoTypeName(t.info) + '（info_id=' + t.info.info_id + '）：' + t.error);
        }
      }
      res.voiceTasks = tasks;
      if (tasks.length && tasks[0].engine) res.engine = tasks[0].engine;
    }
  }

  if (!submit) return res;

  say('正在提交作答…');
  step('submit', 0, res.plan.records.length, '正在提交作答…');
  const plan = res.plan;
  for (let n = 0; n < plan.records.length; n++) {
    const rec = plan.records[n];
    const meta = plan.metaOf(rec.info_id) || ({} as any);
    const item: any = {
      info_id: rec.info_id,
      type: meta.type_name || '',
      group: meta.group || '',
      sort_info: rec.sort_info,
      items: (rec.items || []).length,
      has_sound: (rec.items || []).some((it: any) => it.sound && Object.keys(it.sound).length > 0),
      answered: (rec.items || []).some((it: any) => it.answers && it.answers.length),
      status: rec.status,
      ok: false,
      error: '',
    };
    try {
      await api.paperRecord(rec);
      res.submitted += 1;
      item.ok = true;
    } catch (e: any) {
      item.error = e && e.message ? e.message : String(e);
      res.errors.push('提交失败（info_id=' + rec.info_id + ' ' + (meta.type_name || '') + '）：' + item.error);
    }
    res.recordsDetail.push(item);
    step('submit', n + 1, plan.records.length, '已提交 ' + (n + 1) + '/' + plan.records.length + ' 个题组');
  }

  say('正在核对服务端记录…');
  step('verify', 0, 0, '正在核对服务端记录…');
  res.verified = await verifySubmission(api, paper.paper_id, homeworkId);

  say('正在获取成绩…');
  step('report', 0, 0, '正在获取成绩…');
  try {
    const [rep, body] = await api.paperReportBest(paper.paper_id, homeworkId);
    res.report = {
      total: rep.total,
      full: rep.full,
      types: rep.type_list || [],
      score_id: rep.score_id,
      time_start: rep.time_start,
      time_end: rep.time_end,
    };
    res.reportBody = body;
  } catch (e: any) {
    res.reportError = e && e.message ? e.message : String(e);
    res.errors.push('获取成绩失败：' + res.reportError);
  }
  return res;
}
