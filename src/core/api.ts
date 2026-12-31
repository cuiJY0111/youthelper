/**
 * 优题网 API 客户端（对应 Python 端 youthelper/api.py）。
 */

import { APP_UA, DEFAULT_BASE, Http, HttpTransport, makeToken, showSignature } from './net';
import { Paper, parsePaper } from './models';

export class APIError extends Error {
  code: any;
  payload: any;
  constructor(message: string, code?: any, payload?: any) {
    super(message);
    this.name = 'APIError';
    this.code = code;
    this.payload = payload;
  }
}

export class YouTiAPI {
  http: Http;
  base: string;
  account = '';
  studentId: any = null;
  name = '';
  private passwd = '';

  constructor(base = DEFAULT_BASE, transport: HttpTransport, ua = APP_UA) {
    this.http = new Http(base, ua, transport);
    this.base = base;
  }

  private canRelogin(): boolean {
    return !!(this.account && this.passwd);
  }

  private async relogin(): Promise<any> {
    if (!this.canRelogin()) throw new APIError('登录状态已失效，请重新登录', 600);
    return this.login(this.account, this.passwd);
  }

  /** 遇到 600（令牌失效）自动重登重试一次。 */
  private async call<T>(fn: () => Promise<T>, retries = 2): Promise<T> {
    let last: any = null;
    for (let i = 0; i <= retries; i++) {
      try {
        return await fn();
      } catch (e: any) {
        last = e;
        if (e instanceof APIError && e.code === 600 && this.canRelogin()) {
          try {
            await this.relogin();
            continue;
          } catch (e2) {
            throw last;
          }
        }
        throw e;
      }
    }
    throw last;
  }

  static unwrap(resp: any, what: string): any {
    if (!resp || typeof resp !== 'object') throw new APIError(what + '：返回格式异常');
    const code = resp.code;
    if (code === 200) return resp.data;
    if (code === 600) throw new APIError('登录状态已失效，请重新登录', 600, resp);
    const err = resp.errors || JSON.stringify(resp);
    throw new APIError(what + ' 失败：' + err, code, resp);
  }

  async login(account: string, passwd: string, entrance = 1): Promise<any> {
    const resp = await this.http.jpost('/api/edu/v1/student/login', {
      jsonBody: { account, phone: account, passwd, entrance },
    });
    const data = YouTiAPI.unwrap(resp, '登录');
    this.http.setAuth(data && data.authorization);
    this.account = account;
    this.passwd = passwd;
    this.studentId = data ? data.student_id : null;
    this.name = (data && data.name) || '';
    return data;
  }

  loginByToken(token: string): string {
    this.http.setAuth(token);
    this.account = '';
    return token;
  }

  setCredentials(account: string, passwd: string): this {
    if (account) this.account = account;
    if (passwd) this.passwd = passwd;
    return this;
  }

  async profile(): Promise<any> {
    return YouTiAPI.unwrap(await this.http.jget('/api/edu/v1/student/message/detail'), '获取学生信息');
  }

  async classes(): Promise<any> {
    return YouTiAPI.unwrap(
      await this.http.jpost('/api/edu/v1/student/teacher/class/list', { jsonBody: { data: {} } }),
      '获取班级列表'
    );
  }

  async homeworkList(type = 1, cat = '', page?: any): Promise<any> {
    const params: Record<string, any> = { cat };
    if (page) params.page = page;
    return this.call(async () =>
      YouTiAPI.unwrap(
        await this.http.jget('/api/homework/v1/student/homework/list/' + type, { params }),
        '获取作业列表'
      )
    );
  }

  async paperDo(paperId: any, choice = 1, homeworkId?: any): Promise<any> {
    return this.call(async () => {
      const body: Record<string, any> = { paper_id: paperId, choice };
      if (homeworkId) body.homework_id = homeworkId;
      return YouTiAPI.unwrap(
        await this.http.jpost('/api/homework/v1/student/paper/do', { jsonBody: body }),
        '加载试卷'
      );
    });
  }

  async paperRecord(payload: any): Promise<any> {
    return this.call(async () =>
      YouTiAPI.unwrap(
        await this.http.jpost('/api/homework/v1/student/paper/record', { jsonBody: payload }),
        '提交作答'
      )
    );
  }

  async paperReport(paperId: any, homeworkId?: any): Promise<any> {
    return this.call(async () => {
      const body: Record<string, any> = { paper_id: paperId };
      if (homeworkId) body.homework_id = homeworkId;
      return YouTiAPI.unwrap(
        await this.http.jpost('/api/homework/v1/student/paper/report', { jsonBody: body }),
        '获取成绩'
      );
    });
  }

  /** 依次尝试多种载荷取成绩，返回 [report, usedBody, error]。 */
  async paperReportBest(paperId: any, homeworkId?: any): Promise<[any, any, string]> {
    const variants: any[] = [];
    if (homeworkId !== undefined && homeworkId !== null && homeworkId !== '' && homeworkId !== 0 && homeworkId !== '0') {
      variants.push({ paper_id: paperId, homework_id: homeworkId });
      variants.push({ paper_id: paperId, homework_id: String(homeworkId) });
    }
    variants.push({ paper_id: paperId });
    variants.push({ paper_id: paperId, homework_id: 0 });

    let last: any = null;
    for (const body of variants) {
      try {
        const data = YouTiAPI.unwrap(
          await this.http.jpost('/api/homework/v1/student/paper/report', { jsonBody: body }),
          '获取成绩'
        );
        if (data && typeof data === 'object' && data.full !== undefined && data.full !== null) {
          return [data, body, ''];
        }
        last = new APIError('成绩接口返回为空');
      } catch (e: any) {
        last = e;
      }
    }
    throw last || new APIError('获取成绩失败');
  }

  async soundScore(audioB64: string, soundParm: any, retries = 2): Promise<any> {
    let last: any = null;
    for (let i = 0; i <= retries; i++) {
      try {
        return await this.call(async () =>
          YouTiAPI.unwrap(
            await this.http.jpost('/api/homework/v1/sound/score', {
              jsonBody: { audio: audioB64, sound_parm: soundParm },
            }),
            '语音评分'
          )
        );
      } catch (e: any) {
        last = e;
        if (String(e && e.message).indexOf('返回非 JSON') >= 0 && i < retries) {
          await new Promise((res) => setTimeout(res, 1500 * (i + 1)));
          continue;
        }
        throw e;
      }
    }
    throw last;
  }

  async libraryVersionsets(): Promise<any> {
    return YouTiAPI.unwrap(await this.http.jget('/api/app/v1/show/versionsets'), '获取版本集');
  }

  async libraryPapers(versionsetId: any): Promise<any> {
    return YouTiAPI.unwrap(
      await this.http.jget('/api/app/v1/show/papers', { params: { versionset_id: versionsetId } }),
      '获取试卷列表'
    );
  }

  async libraryPaper(paperId: any): Promise<any> {
    const resp = await this.http.jget('/api/app/v1/show/preview', { params: showSignature(paperId) });
    return YouTiAPI.unwrap(resp, '获取试卷');
  }

  async paperList(type: any, level: any): Promise<any> {
    const resp = await this.http.jget('/api/paper/v1/paper/list/' + type + '/' + level);
    return YouTiAPI.unwrap(resp, '获取题库列表');
  }

  async homeworkInfo(homeworkId: any): Promise<any> {
    return YouTiAPI.unwrap(
      await this.http.jget('/api/homework/v1/homework/info/' + homeworkId),
      '获取作业详情'
    );
  }

  async scoreDetail(scoreId: any): Promise<any> {
    return YouTiAPI.unwrap(await this.http.jget('/api/homework/v1/score/detail/' + scoreId), '获取成绩详情');
  }

  async scoreStudents(homeworkId: any): Promise<any> {
    const resp = await this.http.jget('/api/homework/v1/score/student/v2_list/' + homeworkId);
    return YouTiAPI.unwrap(resp, '获取作业完成情况');
  }

  buildToken(identity: string, account: string, passwd: string, mode = 'phone'): string {
    return makeToken(identity, account, passwd, mode);
  }
}

const FALSEY_TEXT = ['', '0', 'no', 'false', '否', '不可补交', '不允许', 'n'];

/** 把接口里五花八门的真假表示统一成布尔。 */
export function truthy(v: any): boolean {
  if (v === null || v === undefined) return false;
  if (typeof v === 'boolean') return v;
  if (typeof v === 'number') return v !== 0;
  if (typeof v === 'string') return FALSEY_TEXT.indexOf(v.trim().toLowerCase()) < 0;
  return !!v;
}

export interface HomeworkRow {
  group: string;
  homework_id: any;
  paper_id: any;
  name: string;
  status: string;
  status_code: number | null;
  make_up: boolean;
  copy_time: string;
  start_time: string;
  end_time: string;
  seconds: any;
}

/** 把作业列表接口返回整理成扁平行列表。 */
export function homeworkRows(data: any): HomeworkRow[] {
  const rows: HomeworkRow[] = [];
  const groups = Array.isArray(data) ? data : [];
  for (const g of groups) {
    if (!g || typeof g !== 'object') continue;
    let head = g.name || g.title || '';
    let items = g.homework;
    if (!Array.isArray(items)) {
      items = [g];
      head = '';
    }
    for (const h of items) {
      if (!h || typeof h !== 'object') continue;
      rows.push({
        group: head,
        homework_id: h.homework_id || h.id || '',
        paper_id: h.paper_id || '',
        name: h.paper_name || h.name || h.homework_name || '(未命名)',
        status: h.status_name || h.homework_status || h.status || '',
        status_code: typeof h.status === 'number' ? h.status : null,
        make_up: truthy(h.make_up),
        copy_time: h.copy_time || h.end_time || '',
        start_time: h.start_time || '',
        end_time: h.end_time || '',
        seconds: h.seconds || 0,
      });
    }
  }
  return rows;
}

/** 按来源取试卷并解析成 Paper 对象。 */
export async function loadPaper(
  api: YouTiAPI,
  paperId: any,
  source = 'auto',
  homeworkId?: any,
  warn?: (m: string) => void,
): Promise<Paper> {
  const attempts: Array<[string, any]> = [];
  if (source === 'auto' || source === 'homework') {
    if (homeworkId) attempts.push(['homework', homeworkId]);
    attempts.push(['homework', null]);
  }
  if (source === 'auto' || source === 'public' || attempts.length === 0) {
    attempts.push(['public', null]);
  }

  let last: any = null;
  for (const [kind, hw] of attempts) {
    try {
      if (kind === 'homework') {
        const raw = await api.paperDo(paperId, 1, hw);
        return parsePaper(raw, paperId, 'homework');
      }
      const raw = await api.libraryPaper(paperId);
      return parsePaper(raw, paperId, 'public');
    } catch (e: any) {
      last = e;
      if (warn) warn(kind + ' 接口不可用（' + e + '）');
    }
  }
  throw last || new APIError('无法获取试卷');
}
