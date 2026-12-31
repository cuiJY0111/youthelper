/**
 * 动作分发：把界面的一次调用变成具体业务（对应 Python 端 youthelper/webapp.py 的 _dispatch）。
 *
 * 桌面版与安卓版共用这一层，只有传输层（HTTP / 语音 / 配置存储）不同。
 */

import { APIError, YouTiAPI, homeworkRows, loadPaper } from './api';
import { AnswerCache, applyEntries, collectEntries, mergeEntries } from './answerCache';
import { answerSheet, exportPaper, papersHtml } from './exporter';
import {
  VoiceTask,
  collectTasks,
  newSolveResult,
  resultSummary,
  runTask,
  solvePaper,
  taskOk,
  taskSummary,
} from './engine';
import { HttpTransport } from './net';
import { Info, isObjective, references, rightLetters, speakText, stemOf, typeName } from './models';
import { SolvePlan, modeOf } from './solver';
import { ConfigData, ConfigStore } from './store';
import { VoicePlatform, detectVoiceEngines, synthesize } from './voice';
import { bytesToBase64 } from './audio';

export interface Platform {
  name: 'electron' | 'android';
  version: string;
  http: HttpTransport;
  voice: VoicePlatform;
  config: ConfigStore;
  cache: AnswerCache;      // 本机答案库（不分账号）
  canShutdown: boolean;
  shutdown?: () => void;
}

interface Job {
  id: string;
  state: 'running' | 'done' | 'error' | 'cancelled';
  phase: string;
  cur: number;
  total: number;
  percent: number;
  message: string;
  result: any;
  error: string;
  cancel: boolean;
  started: number;
  finished: number;
}

const PHASE_RANGE: Record<string, [number, number]> = {
  prepare: [0, 6],
  check: [6, 10],
  voice: [10, 68],
  submit: [68, 86],
  verify: [86, 94],
  report: [94, 100],
};

function phasePercent(phase: string, cur: number, total: number): number {
  const range = PHASE_RANGE[phase] || [0, 100];
  if (!total) return range[0];
  const ratio = Math.max(0, Math.min(1, cur / total));
  return Math.round(range[0] + (range[1] - range[0]) * ratio);
}

export function numArg(v: any): any {
  if (v === null || v === undefined || v === '' || v === 0 || v === '0') return null;
  const n = Number(v);
  return isNaN(n) ? v : Math.trunc(n);
}

export class Dispatcher {
  platform: Platform;
  api: YouTiAPI;
  cfg: ConfigData;
  jobs: Record<string, Job> = {};
  private jobSeq = 0;

  constructor(platform: Platform) {
    this.platform = platform;
    this.cfg = Object.assign({}, DEFAULT_CFG);
    this.api = new YouTiAPI(this.cfg.base_url, platform.http);
  }

  async init(): Promise<void> {
    try {
      this.cfg = await this.platform.config.read();
    } catch (e) {
      this.cfg = Object.assign({}, DEFAULT_CFG);
    }
    this.api = new YouTiAPI(this.cfg.base_url || DEFAULT_CFG.base_url, this.platform.http);
  }

  async call(action: string, payload: any): Promise<any> {
    const p = payload || {};
    switch (action) {
      case 'ping':
        return this.ping();
      case 'info':
        return { ok: true, version: this.platform.version, platform: this.platform.name };
      case 'session':
        return this.session();
      case 'login':
        return this.login(p);
      case 'logout':
        return this.logout();
      case 'profile':
        return { ok: true, profile: await this.requireApi().profile() };
      case 'homework':
        return this.homework(p.cat || 'homework');
      case 'library':
        return this.library(p.versionset);
      case 'paper':
        return this.paper(p.paper_id, p.source || 'auto', p.homework_id || null);
      case 'solve':
        return this.solveSync(p);
      case 'solve_start':
        return this.solveStart(p);
      case 'solve_status':
        return this.solveStatus(p.job_id);
      case 'solve_cancel':
        return this.solveCancel(p.job_id);
      case 'report':
        return this.report(p.paper_id, p.homework_id || null);
      case 'export':
        return this.exportOne(p.paper_id, p.format || 'html', p.homework_id || null);
      case 'export_all':
        return this.exportAll(p.format || 'html', p.cat || 'homework');
      case 'doctor':
        return this.doctor();
      case 'cache_stats':
        return this.cacheStats();
      case 'cache_clear':
        return this.cacheClear();
      case 'voice_test':
        return this.voiceTest(p);
      case 'shutdown':
        if (!this.platform.canShutdown || !this.platform.shutdown) {
          return { ok: false, error: '当前环境不支持关闭' };
        }
        this.platform.shutdown();
        return { ok: true };
      default:
        return { ok: false, error: '未知操作：' + action };
    }
  }

  private ping(): any {
    return {
      ok: true,
      app: 'youthelper',
      version: this.platform.version,
      platform: this.platform.name,
      can_shutdown: this.platform.canShutdown,
    };
  }

  private requireApi(): YouTiAPI {
    if (!this.cfg.authorization && !(this.cfg.account && this.cfg.password)) {
      throw new APIError('尚未登录');
    }
    return this.api;
  }

  /** 恢复登录状态：有令牌直接用，令牌失效就用记住的口令重登。 */
  private async restore(): Promise<boolean> {
    if (this.cfg.authorization) {
      this.api.loginByToken(this.cfg.authorization);
      this.api.setCredentials(this.cfg.account, this.cfg.password);
      try {
        await this.api.profile();
        return true;
      } catch (e: any) {
        /* 令牌可能已失效，继续尝试口令登录 */
        console.warn('[yh] 令牌校验失败：' + (e && e.message ? e.message : e));
      }
    }
    if (this.cfg.account && this.cfg.password) {
      try {
        const data = await this.api.login(this.cfg.account, this.cfg.password);
        await this.saveSession(data, this.cfg.account, this.cfg.password, true);
        return true;
      } catch (e: any) {
        console.warn('[yh] 口令重登失败：' + (e && e.message ? e.message : e));
        return false;
      }
    }
    console.warn('[yh] 没有可用的登录信息 account=' + !!this.cfg.account + ' password=' + !!this.cfg.password + ' auth=' + !!this.cfg.authorization);
    return false;
  }

  private async saveSession(data: any, account: string, password: string, remember: boolean): Promise<void> {
    const patch: Partial<ConfigData> = {
      account,
      authorization: (data && data.authorization) || '',
      name: (data && data.name) || '',
      student_id: data ? data.student_id : null,
      remember_password: remember && !!password,
      last_login: Date.now(),
    };
    if (remember && password) patch.password = password;
    this.cfg = Object.assign({}, this.cfg, patch);
    await this.platform.config.write(patch);
  }

  private async session(): Promise<any> {
    const logged = await this.restore();
    return {
      ok: true,
      logged_in: logged,
      account: logged ? this.cfg.account : '',
      name: logged ? this.cfg.name : '',
      remember: !!this.cfg.remember_password,
      mode: logged ? 'session' : 'none',
      local: true,
      owner: true,
    };
  }

  private async login(p: any): Promise<any> {
    const account = String(p.account || '');
    const password = String(p.password || '');
    const remember = !!p.remember;
    let data: any;
    if (p.authorization) {
      this.api.loginByToken(String(p.authorization));
      const prof = await this.api.profile();
      data = { authorization: String(p.authorization), name: prof.name, student_id: prof.student_id };
    } else {
      if (!account || !password) throw new APIError('请填写账号和密码');
      data = await this.api.login(account, password);
    }
    this.api.setCredentials(account, password);
    await this.saveSession(data, account, password, remember);
    return {
      ok: true,
      name: (data && data.name) || '',
      student_id: data ? data.student_id : null,
      account,
      mode: p.authorization ? 'token' : 'password',
      local: true,
      persisted: true,
    };
  }

  private async logout(): Promise<any> {
    // 退出登录：清掉令牌和口令，但**保留账号**——
    // 下次打开登录页还能把账号预填出来，不用重新手输一遍。
    const account = this.cfg.account || '';
    this.cfg = Object.assign({}, DEFAULT_CFG, { account });
    await this.platform.config.write({
      account,
      password: '',
      authorization: '',
      student_id: null,
      name: '',
      remember_password: false,
    });
    return { ok: true };
  }

  private async homework(cat: string): Promise<any> {
    const api = this.requireApi();
    const out: any = {};
    const errors: any = {};
    for (const [type, key] of [[1, 'todo'], [2, 'done'], [3, 'expired']] as Array<[number, string]>) {
      try {
        out[key] = homeworkRows(await api.homeworkList(type, cat));
      } catch (e: any) {
        out[key] = [];
        errors[key] = e && e.message ? e.message : String(e);
      }
    }
    out.makeup = (out.todo || []).filter((r: any) => r.make_up);
    out.cat = cat;
    if (Object.keys(errors).length) out.errors = errors;
    return { ok: true, buckets: out };
  }

  private async library(versionset?: any): Promise<any> {
    const api = this.requireApi();
    const vsets = await api.libraryVersionsets();
    let papers: any[] = [];
    const id = versionset || (vsets && vsets.length ? vsets[0].id : null);
    if (id) papers = await api.libraryPapers(id);
    return {
      ok: true,
      versionsets: (vsets || []).map((v: any) => ({ id: v.id, name: v.name, level: v.level })),
      papers: (papers || []).map((p: any) => ({ id: p.id, name: p.name, grade: p.grade, cat: p.cat })),
    };
  }

  private async paper(paperId: any, source: string, homeworkId: any): Promise<any> {
    const api = this.requireApi();
    const paper = await loadPaper(api, numArg(paperId), source, homeworkId);
    const cache = await this.applyAnswerCache(paper);
    return { ok: true, paper: paperPayload(paper, homeworkId), cache };
  }

  /**
   * 用本机答案库补齐试卷里没有答案的题，并把这次学到的答案存回去。
   * 取卷、导出、作答都要走这一步，否则「看得到答案、导不出来」。
   */
  private async applyAnswerCache(paper: any): Promise<{ hits: number; saved: number; total: number }> {
    const out = { hits: 0, saved: 0, total: 0 };
    try {
      const entries = await this.platform.cache.read();
      out.total = entries.length;
      out.hits = applyEntries(paper, entries);
      const fresh = collectEntries(paper);
      if (fresh.length) {
        await this.platform.cache.write(mergeEntries(entries, fresh));
        out.saved = fresh.length;
      }
    } catch (e) {
      /* 答案库出问题不影响主流程 */
    }
    return out;
  }

  private async cacheStats(): Promise<any> {
    const entries = await this.platform.cache.read();
    return {
      ok: true,
      total: entries.length,
      with_answer: entries.filter((e: any) => e && e.right && e.right.length).length,
      with_ref: entries.filter((e: any) => e && e.ref).length,
    };
  }

  private async cacheClear(): Promise<any> {
    await this.platform.cache.clear();
    return { ok: true, total: 0 };
  }

  private async report(paperId: any, homeworkId: any): Promise<any> {
    const api = this.requireApi();
    try {
      const [rep] = await api.paperReportBest(numArg(paperId), homeworkId);
      return {
        ok: true,
        report: {
          total: rep.total,
          full: rep.full,
          types: rep.type_list || [],
          score_id: rep.score_id,
          time_start: rep.time_start,
          time_end: rep.time_end,
        },
      };
    } catch (e: any) {
      return { ok: false, error: e && e.message ? e.message : String(e) };
    }
  }

  private async exportOne(paperId: any, format: string, homeworkId: any): Promise<any> {
    const api = this.requireApi();
    const paper = await loadPaper(api, numArg(paperId), 'auto', homeworkId);
    await this.applyAnswerCache(paper);   // 导出也要能用答案库补齐答案
    const plan = new SolvePlan(paper, homeworkId);
    return { ok: true, content: exportPaper(paper, format, plan), format };
  }

  private async exportAll(format: string, cat: string): Promise<any> {
    const api = this.requireApi();
    const rows: any[] = [];
    for (const type of [1, 2, 3]) {
      try {
        rows.push(...homeworkRows(await api.homeworkList(type, cat)));
      } catch (e) {
        continue;
      }
    }
    const papers: any[] = [];
    const plans: Record<string, SolvePlan> = {};
    const skipped: any[] = [];
    for (const h of rows) {
      const pid = h.paper_id;
      const hid = h.homework_id;
      if (!pid) {
        skipped.push({ name: h.name || '(未命名)', reason: '无关联试卷' });
        continue;
      }
      try {
        const paper = await loadPaper(api, pid, 'auto', hid);
        await this.applyAnswerCache(paper);
        papers.push(paper);
        plans[String(paper.paper_id)] = new SolvePlan(paper, hid);
      } catch (e: any) {
        skipped.push({ name: h.name || String(pid), reason: e && e.message ? e.message : String(e) });
      }
    }
    if (!papers.length) return { ok: false, error: '没有可导出的作业试卷', skipped };
    let content = '';
    if (format === 'md') content = papers.map((p) => exportPaper(p, 'md')).join('\n\n\n');
    else if (format === 'json') content = '[' + papers.map((p) => exportPaper(p, 'json')).join(',') + ']';
    else content = papersHtml(papers, plans, '优题网作业答案册');
    return { ok: true, content, format, count: papers.length, skipped };
  }

  /** 内部自检：合成一段语音并送去官方评分（界面不展示）。 */
  private async voiceTest(p: any): Promise<any> {
    const text = String(p.text || 'Hello, this is a test.');
    const res = await synthesize(text, this.platform.voice);
    const api = this.requireApi();
    const scored = await api.soundScore(bytesToBase64(res.wav), p.sound_parm || {});
    return {
      ok: true,
      engine: res.engine,
      bytes: res.wav.length,
      score: scored ? scored.score : null,
      sound_id: scored ? scored.sound_id : '',
    };
  }

  private doctor(): any {
    const engines = detectVoiceEngines(this.platform.voice);
    return {
      ok: true,
      ready: engines.some((e) => e.available),
      engines: engines.map((e) => ({ name: e.name, label: e.label, available: e.available, detail: e.detail })),
    };
  }

  private async solveSync(p: any): Promise<any> {
    const res = await solvePaper(
      this.requireApi(),
      numArg(p.paper_id),
      'auto',
      p.homework_id || null,
      !!p.submit,
      p.use_voice === undefined ? true : !!p.use_voice,
      this.platform.voice,
      undefined,
      undefined,
      this.solveOptions(p)
    );
    return solvePayload(res);
  }

  /** 界面传来的作答方式：白卷 / 压分（按分：少拿几分或目标总分）。 */
  private solveOptions(p: any): any {
    const num = (v: any) => {
      if (v === undefined || v === null || v === '') return 0;
      const n = Number(v);
      return isNaN(n) ? 0 : Math.max(0, n);
    };
    return {
      blank: !!(p && p.blank),
      pressDrop: num(p && p.press_drop),
      pressTarget: num(p && p.press_target),
      cache: this.platform.cache,
    };
  }

  private solveStart(p: any): any {
    const id = 'job' + Date.now().toString(36) + (this.jobSeq++).toString(36);
    const job: Job = {
      id,
      state: 'running',
      phase: 'start',
      cur: 0,
      total: 0,
      percent: 0,
      message: '正在启动…',
      result: null,
      error: '',
      cancel: false,
      started: Date.now(),
      finished: 0,
    };
    this.jobs[id] = job;
    const keys = Object.keys(this.jobs);
    if (keys.length > 20) {
      for (const k of keys.slice(0, keys.length - 20)) {
        if (this.jobs[k].state !== 'running') delete this.jobs[k];
      }
    }
    void this.runJob(job, p);
    return { ok: true, job_id: id };
  }

  private async runJob(job: Job, p: any): Promise<void> {
    try {
      const res = await solvePaper(
        this.requireApi(),
        numArg(p.paper_id),
        'auto',
        p.homework_id || null,
        p.submit === undefined ? true : !!p.submit,
        p.use_voice === undefined ? true : !!p.use_voice,
        this.platform.voice,
        (m: string) => {
          job.message = m;
        },
        (phase: string, cur: number, total: number, m: string) => {
          job.phase = phase;
          job.cur = cur;
          job.total = total;
          job.message = m;
          job.percent = phasePercent(phase, cur, total);
        },
        this.solveOptions(p)
      );
      if (job.cancel) {
        job.state = 'cancelled';
      } else {
        job.result = solvePayload(res);
        job.state = 'done';
        job.percent = 100;
      }
    } catch (e: any) {
      job.state = 'error';
      job.error = (e && e.name ? e.name + ': ' : '') + (e && e.message ? e.message : String(e));
    }
    job.finished = Date.now();
  }

  private solveStatus(jobId: string): any {
    const job = this.jobs[jobId];
    if (!job) return { ok: false, error: '任务不存在或已过期' };
    return {
      ok: true,
      job_id: job.id,
      state: job.state,
      phase: job.phase,
      cur: job.cur,
      total: job.total,
      percent: job.percent,
      message: job.message,
      error: job.error,
      elapsed: Math.round(((job.finished || Date.now()) - job.started) / 1000),
      result: job.state === 'done' ? job.result : null,
    };
  }

  private solveCancel(jobId: string): any {
    const job = this.jobs[jobId];
    if (!job) return { ok: false, error: '任务不存在' };
    if (job.state !== 'running') return { ok: true, accepted: false, state: job.state };
    if (['submit', 'verify', 'report'].indexOf(job.phase) >= 0) {
      return { ok: true, accepted: false, state: job.state, error: '已进入提交阶段，无法取消' };
    }
    job.cancel = true;
    return { ok: true, accepted: true, state: job.state };
  }
}

const DEFAULT_CFG: ConfigData = {
  base_url: 'https://youti99.com',
  account: '',
  password: '',
  authorization: '',
  student_id: null,
  name: '',
  remember_password: false,
  last_login: 0,
};

/** 试卷 → 界面要的形状。 */
export function paperPayload(paper: any, homeworkId: any): any {
  const plan = new SolvePlan(paper, homeworkId);
  const groups: any[] = [];
  for (const q of paper.questions || []) {
    const infos: any[] = [];
    for (const info of q.infos || []) {
      const items: any[] = [];
      for (const it of info.items || []) {
        items.push({
          sort: it.sort,
          content: it.content,
          score: it.score,
          answers: (it.answers || []).map((a: any) => ({
            content: a.content,
            is_right: a.is_right,
            letter: (a.content || '').trim() ? (a.content.trim()[0] || '').toUpperCase() : '',
          })),
          standard: rightLetters(it).join('、'),
          reference: references(it)[0] || '',
          from_cache: !!it.from_cache,
        });
      }
      infos.push({
        info_id: info.info_id,
        sort: info.sort,
        type: info.type,
        type_name: typeName(info.type),
        content: info.content,
        tapescripts: info.tapescripts,
        ref_text: info.ref_text,
        audio: info.content_source_sound || info.sound_source,
        items,
        speak_text: [4, 5, 6, 7, 8, 9, 10].indexOf(info.type) >= 0 ? speakText(info) : '',
        core_type: (info.sound_parm && info.sound_parm.coreType) || '',
        sound_parm: info.sound_parm || {},
        from_cache: !!info.from_cache,
      });
    }
    // 接口有时把题组标题返回成空串，界面上会显示成「题组」这种没信息量的名字；
    // 用该组第一道题的题型名兜底，重名的加「（续）」区分。
    let gtitle = String(q.title || '').trim();
    if (!gtitle) gtitle = (infos[0] && infos[0].type_name) || '题组';
    if (groups.some((g: any) => g.title === gtitle)) gtitle += '（续）';
    groups.push({
      qs_id: q.qs_id,
      sort: q.sort,
      title: gtitle,
      content: q.content,
      infos,
    });
  }
  const outline: any[] = [];
  let n = 0;
  for (const g of groups) {
    n += 1;
    outline.push({
      id: 'g' + n,
      title: g.title || '题组',
      items: g.infos.reduce((s: number, i: any) => s + i.items.length, 0),
      auto: g.infos.reduce((s: number, i: any) => s + i.items.filter((it: any) => it.standard).length, 0),
    });
  }
  return {
    paper_id: paper.paper_id,
    paper_name: paper.paper_name,
    cat: paper.cat,
    source: paper.source,
    total_score: (paper.questions || []).reduce(
      (s: number, q: any) =>
        s + q.infos.reduce((t: number, i: any) => t + i.items.reduce((u: number, it: any) => u + (it.score || 0), 0), 0),
      0
    ),
    groups,
    outline,
    sheet: answerSheet(paper),
    plan: plan.summary(),
  };
}

export function solvePayload(res: any): any {
  const out: any = {
    ok: true,
    summary: resultSummary(res),
    submitted: res.submitted,
    errors: res.errors,
    notes: res.notes,
    voice: (res.voiceTasks || []).map(taskSummary),
    records: res.recordsDetail,
    verified: res.verified,
    homework_check: res.homeworkCheck,
    report_error: res.reportError,
    cache_hits: res.cacheHits || 0,
    cache_saved: res.cacheSaved || 0,
  };
  if (res.report) {
    out.report = {
      total: res.report.total,
      full: res.report.full,
      types: res.report.types || [],
      score_id: res.report.score_id,
      time_start: res.report.time_start,
      time_end: res.report.time_end,
    };
  }
  return out;
}
