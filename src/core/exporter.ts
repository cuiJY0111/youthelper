/** 导出答案册：HTML / Markdown / JSON / CSV（对应 Python 端 youthelper/exporter.py）。 */

import { Info, Item, Paper, isObjective, references, rightLetters, stemOf, typeName } from './models';
import { SolvePlan, modeOf } from './solver';

export function escapeHtml(s: any): string {
  return String(s === null || s === undefined ? '' : s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#x27;');
}

export function scriptLabel(info: Info): string {
  return info.type === 6 ? '朗读文本' : '听力原文';
}

export interface SheetRow {
  group: string;
  type: string;
  no: number;
  origin_no: number;
  stem: string;
  answer: string;
}

/** 紧凑答案表：全局连续题号 → 标准答案/参考答案。 */
export function answerSheet(paper: Paper): SheetRow[] {
  const rows: SheetRow[] = [];
  let n = 0;
  for (const q of paper.questions || []) {
    for (const info of q.infos || []) {
      for (const it of info.items || []) {
        n++;
        let ans = '';
        if (isObjective(it)) ans = rightLetters(it).join('、');
        else {
          const refs = references(it);
          if (refs.length) ans = refs[0];
        }
        rows.push({
          group: q.title || typeName(info.type),
          type: typeName(info.type),
          no: n,
          origin_no: it.sort,
          stem: stemOf(it),
          answer: ans,
        });
      }
    }
  }
  return rows;
}

const HTML_CSS = [
':root{--bg:#0f1420;--panel:#171d2b;--line:#26304a;--fg:#e8ecf6;--dim:#8b97b4;',
'--ok:#31d0aa;--warn:#ffb454;--accent:#4da3ff;--pink:#ff6b9d}',
'*{box-sizing:border-box}',
'body{margin:0;background:var(--bg);color:var(--fg);',
'font:15px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}',
'.wrap{max-width:1080px;margin:0 auto;padding:28px 20px 80px}',
'header{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin-bottom:6px}',
'h1{font-size:22px;margin:0}',
'h2{font-size:18px;margin:26px 0 10px;padding-left:11px;border-left:3px solid var(--accent)}',
'h3{font-size:15px;margin:16px 0 8px;color:var(--dim);font-weight:600}',
'.meta{color:var(--dim);font-size:13px}',
'.pill{padding:3px 11px;border-radius:99px;font-size:12px;border:1px solid var(--line);',
'background:var(--panel);color:var(--dim)}',
'.pill.ok{color:var(--ok);border-color:#1d5c4e}',
'.pill.warn{color:var(--warn);border-color:#5c4a20}',
'.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;',
'padding:16px 18px;margin:12px 0}',
'.qtext{white-space:pre-wrap;background:#121828;border:1px solid var(--line);',
'border-radius:8px;padding:10px 12px;font-size:13px;color:var(--dim);margin:8px 0}',
'.script{white-space:pre-wrap;background:#101827;border-left:3px solid #2f6f5e;',
'padding:10px 14px;border-radius:0 8px 8px 0;margin:8px 0;font-size:14px}',
'.item{border:1px solid var(--line);border-radius:9px;padding:11px 14px;margin:9px 0;background:#141a29}',
'.item .stem{font-weight:600}',
'.opt{font-size:14px;color:var(--dim);margin:3px 0 3px 14px}',
'.opt.right{color:var(--ok);font-weight:600}',
'.ans{color:var(--ok);font-weight:700;margin-left:10px;font-size:14px}',
'audio{height:32px;vertical-align:middle;max-width:320px}',
'a{color:var(--accent)}',
'code{background:#121828;padding:1px 6px;border-radius:4px;font-size:13px}',
'.ref{color:var(--pink);font-size:13.5px;white-space:pre-wrap}',
'.tag{font-size:11px;padding:1px 7px;border-radius:4px;background:#22304a;color:var(--dim);',
'margin-left:8px;vertical-align:2px}',
'footer{margin-top:40px;color:var(--dim);font-size:12px;border-top:1px solid var(--line);',
'padding-top:14px}',
].join('\n');

function paperBodyHtml(paper: Paper): string {
  const e = escapeHtml;
  let out = '';
  for (const q of paper.questions || []) {
    const title = q.title || ((q.content || '').split('\n')[0].slice(0, 30));
    out += '<h3>' + e(title) + '</h3>';
    if (q.content) out += '<div class=qtext>' + e(q.content) + '</div>';
    for (const info of q.infos || []) {
      const mode = modeOf(info.type);
      out += '<div class=card>';
      const head = info.content || typeName(info.type);
      out += '<h4>' + e(head) + ' <span class=tag>' + e(typeName(info.type)) + '</span>';
      if (mode === 'record') out += '<span class=tag>需真人录音</span>';
      out += '</h4>';
      const audio = info.content_source_sound || info.sound_source;
      if (audio) {
        out += '<div>[音频] <audio controls preload=none src="' + e(audio) + '"></audio></div>';
      }
      if (info.tapescripts) {
        out += '<details open><summary><b>' + scriptLabel(info) + '</b></summary>';
        out += '<div class=script>' + e(info.tapescripts) + '</div></details>';
      }
      if (info.ref_text && info.ref_text !== info.tapescripts) {
        out += '<details><summary><b>参考文本</b></summary>';
        out += '<div class=ref>' + e(info.ref_text) + '</div></details>';
      }
      for (const it of info.items || []) {
        out += '<div class=item>';
        out += '<div class=stem>' + e(stemOf(it)) + '</div>';
        if (isObjective(it)) {
          out += '<div class=ans>标准答案：' + e(rightLetters(it).join('、')) + '</div>';
          for (const a of it.answers || []) {
            const cls = a.is_right ? 'opt right' : 'opt';
            const mark = a.is_right ? '* ' : '  ';
            out += '<div class=' + cls + '>' + mark + e(a.content) + '</div>';
          }
        } else {
          const refs = references(it);
          if (refs.length) out += '<div class=ref>参考答案：' + e(refs[0]) + '</div>';
        }
        out += '</div>';
      }
      out += '</div>';
    }
  }
  return out;
}

export function paperHtml(paper: Paper, plan?: SolvePlan | null): string {
  const e = escapeHtml;
  let out = '<!DOCTYPE html><html lang=zh-CN><head><meta charset=utf-8>';
  out += '<title>' + e(paper.paper_name) + ' · 优题答案册</title>';
  out += '<style>' + HTML_CSS + '</style></head><body><div class=wrap>';
  out += '<header><h1>' + e(paper.paper_name) + '</h1>';
  out += '<span class=pill>paper_id ' + paper.paper_id + '</span>';
  if (paper.cat) out += '<span class=pill>' + e(paper.cat) + '</span>';
  let total = 0;
  for (const q of paper.questions || []) {
    for (const i of q.infos || []) total += (i.items || []).length;
  }
  out += '<span class=pill>题目 ' + total + ' 道</span>';
  out += '<span class=pill>满分 ' + totalScoreOf(paper) + '</span>';
  if (plan) {
    out += '<span class=pill ok>可自动作答 ' + plan.autoCount + '</span>';
    out += '<span class=pill warn>需录音 ' + plan.manualCount + '</span>';
  }
  out += '</header>';
  out += paperBodyHtml(paper);
  out += '<footer>由「优题助手」生成 · 数据来源于优题网官方接口</footer>';
  out += '</div></body></html>';
  return out;
}

function totalScoreOf(paper: Paper): number {
  let n = 0;
  for (const q of paper.questions || []) {
    for (const i of q.infos || []) {
      for (const it of i.items || []) n += it.score || 0;
    }
  }
  return n;
}

/** 把多份试卷合并成一本带目录的答案册。 */
export function papersHtml(papers: Paper[], plans?: Record<string, SolvePlan>, title = '优题网作业答案册'): string {
  const e = escapeHtml;
  const map = plans || {};
  let out = '<!DOCTYPE html><html lang=zh-CN><head><meta charset=utf-8>';
  out += '<title>' + e(title) + '</title><style>' + HTML_CSS;
  out += '.toc{background:#121826;border:1px solid #26304a;border-radius:12px;padding:16px 18px;margin:14px 0}',
  out += '.toc a{display:block;color:#8b97b4;text-decoration:none;padding:5px 0;font-size:14px;',
  out += 'border-bottom:1px dashed #26304a}',
  out += '.toc a:hover{color:#4da3ff}',
  out += '.toc a:last-child{border-bottom:none}',
  out += '</style></head><body><div class=wrap>';
  out += '<header><h1>' + e(title) + '</h1>';
  out += '<span class=pill>共 ' + papers.length + ' 份试卷</span>';
  let total = 0;
  for (const p of papers) {
    for (const q of p.questions || []) {
      for (const i of q.infos || []) total += (i.items || []).length;
    }
  }
  out += '<span class=pill>题目 ' + total + ' 道</span></header>';
  out += '<div class=toc><b>目录</b>';
  for (const p of papers) out += '<a href="#p' + p.paper_id + '">' + e(p.paper_name) + '</a>';
  out += '</div>';
  for (const p of papers) {
    const plan = map[String(p.paper_id)];
    out += '<h2 id="p' + p.paper_id + '">' + e(p.paper_name) + '</h2>';
    out += '<div class=qtext>paper_id ' + p.paper_id;
    if (p.cat) out += ' ｜ 分类 ' + e(p.cat);
    out += ' ｜ 满分 ' + totalScoreOf(p);
    if (plan) out += ' ｜ 可自动作答 ' + plan.autoCount + ' ｜ 需录音 ' + plan.manualCount;
    out += '</div>';
    out += paperBodyHtml(p);
  }
  out += '<footer>由「优题助手」生成 · 数据来源于优题网官方接口</footer>';
  out += '</div></body></html>';
  return out;
}

export function paperMarkdown(paper: Paper): string {
  const out: string[] = [];
  out.push('# ' + paper.paper_name, '');
  if (paper.cat) out.push('> 分类 ' + paper.cat + ' ｜ 满分 ' + totalScoreOf(paper), '');
  for (const q of paper.questions || []) {
    const title = q.title || ((q.content || '').split('\n')[0].slice(0, 30)) || '题组';
    out.push('## ' + title);
    if (q.content) out.push('', '```', q.content, '```');
    for (const info of q.infos || []) {
      if (info.content) out.push('**' + info.content + '**');
      if (info.tapescripts) {
        out.push('', '<details><summary>听力原文</summary>', '', '```', info.tapescripts, '```', '', '</details>');
      }
      if (info.ref_text && info.ref_text !== info.tapescripts) {
        out.push('', '<details><summary>参考文本</summary>', '', info.ref_text, '', '</details>');
      }
      for (const it of info.items || []) {
        out.push('', '**' + stemOf(it) + '**');
        if (isObjective(it)) {
          out.push('', '- 答案：**' + rightLetters(it).join('、') + '**');
          for (const a of it.answers || []) {
            out.push('  - ' + (a.is_right ? '[x] ' : '[ ] ') + a.content);
          }
        } else {
          const refs = references(it);
          if (refs.length) out.push('', '- 参考答案：' + refs[0]);
        }
      }
      out.push('');
    }
  }
  return out.join('\n');
}

export function paperJson(paper: Paper, plan?: SolvePlan | null): string {
  const data: any = {
    paper_id: paper.paper_id,
    paper_name: paper.paper_name,
    cat: paper.cat,
    source: paper.source,
    total_score: totalScoreOf(paper),
    questions: [],
  };
  for (const q of paper.questions || []) {
    const qd: any = {
      qs_id: q.qs_id, sort: q.sort, title: q.title, content: q.content, infos: [],
    };
    for (const info of q.infos || []) {
      const idict: any = {
        info_id: info.info_id, sort: info.sort, type: info.type,
        type_name: typeName(info.type), content: info.content,
        tapescripts: info.tapescripts, ref_text: info.ref_text,
        audio: info.content_source_sound || info.sound_source,
        mode: modeOf(info.type), items: [],
      };
      for (const it of info.items || []) {
        idict.items.push({
          item_id: it.item_id, sort: it.sort, content: it.content, score: it.score,
          answers: (it.answers || []).map((a) => ({
            answer_id: a.answer_id, content: a.content, is_right: a.is_right,
          })),
          standard_answer: isObjective(it) ? rightLetters(it).join('、') : '',
          reference: references(it)[0] || '',
        });
      }
      qd.infos.push(idict);
    }
    data.questions.push(qd);
  }
  if (plan) data.solve_plan = plan.summary();
  return JSON.stringify(data, null, 2);
}

function csvCell(v: any): string {
  const s = String(v === null || v === undefined ? '' : v);
  if (/[",\n\r]/.test(s)) return '"' + s.replace(/"/g, '""') + '"';
  return s;
}

export function paperCsv(paper: Paper): string {
  const rows: string[][] = [
    ['题组', '小题组', '题号', '题干', '选项', '标准答案', '参考答案', '分值', '音频'],
  ];
  for (const q of paper.questions || []) {
    for (const info of q.infos || []) {
      for (const it of info.items || []) {
        const opts = (it.answers || []).map((a) => a.content).join(' | ');
        const refs = references(it);
        rows.push([
          q.title,
          info.content,
          String(it.sort),
          it.content,
          opts,
          rightLetters(it).join('、'),
          refs.length ? refs[0] : '',
          String(it.score || 0),
          info.content_source_sound || info.sound_source || '',
        ]);
      }
    }
  }
  return rows.map((r) => r.map(csvCell).join(',')).join('\r\n');
}

export function paperText(paper: Paper): string {
  const out: string[] = [];
  out.push('《' + paper.paper_name + '》  paper_id=' + paper.paper_id);
  if (paper.cat) out.push('分类 ' + paper.cat + '    满分 ' + totalScoreOf(paper));
  for (const q of paper.questions || []) {
    const title = q.title || ((q.content || '').split('\n')[0].slice(0, 30));
    out.push('');
    out.push('-- ' + (title || '题组'));
    for (const info of q.infos || []) {
      if (info.content) out.push('  > ' + info.content.slice(0, 80));
      if (info.tapescripts) {
        out.push('  【' + scriptLabel(info) + '】');
        for (const line of info.tapescripts.split('\n')) out.push('      ' + line);
      }
      for (const it of info.items || []) {
        out.push('  ' + stemOf(it));
        if (isObjective(it)) {
          out.push('       * 标准答案：' + rightLetters(it).join('、'));
        } else {
          const refs = references(it);
          if (refs.length) out.push('       > 参考答案：' + refs[0].slice(0, 120));
        }
      }
    }
  }
  return out.join('\n');
}

export function exportPaper(paper: Paper, fmt = 'html', plan?: SolvePlan | null): string {
  const f = (fmt || 'html').toLowerCase();
  if (f === 'html') return paperHtml(paper, plan);
  if (f === 'md' || f === 'markdown') return paperMarkdown(paper);
  if (f === 'json') return paperJson(paper, plan);
  if (f === 'csv') return paperCsv(paper);
  if (f === 'txt') return paperText(paper);
  throw new Error('不支持的导出格式：' + fmt);
}
