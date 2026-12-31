// 把仓库里 assets.b64/ 的二进制资源还原回原位（应用图标、启动图、安卓安装包、gradle wrapper 等）。
// 用法：node scripts/restore-binary-assets.mjs
// 这些资源是二进制，直接存进版本库会被当作文本改坏，所以以 base64 随源码一起带着。
// 名字里的 '__' 表示目录分隔符；'.partN.b64' 是同一文件被切成的第 N 段，合并后再还原。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SRC = path.join(ROOT, 'assets.b64');

if (!fs.existsSync(SRC)) {
  console.log('仓库里没有 assets.b64 目录，不需要还原');
  process.exit(0);
}

const groups = new Map();
for (const name of fs.readdirSync(SRC)) {
  if (!name.endsWith('.b64')) continue;
  const m = name.match(/^(.*)\.part(\d+)\.b64$/);
  const key = m ? m[1] : name.replace(/\.b64$/, '');
  const idx = m ? Number(m[2]) : 1;
  if (!groups.has(key)) groups.set(key, []);
  groups.get(key).push({ idx, name });
}

let n = 0;
for (const [key, parts] of groups) {
  parts.sort((a, b) => a.idx - b.idx);
  const chunks = parts.map(p => fs.readFileSync(path.join(SRC, p.name), 'utf8').replace(/\s+/g, ''));
  const rel = key.split('__').join('/');
  const out = path.join(ROOT, rel);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, Buffer.from(chunks.join(''), 'base64'));
  console.log('还原 ' + rel + (parts.length > 1 ? '（' + parts.length + ' 段合并）' : ''));
  n++;
}
console.log('共还原 ' + n + ' 个文件');
