// 把仓库里 assets.b64/ 的二进制资源还原回原位（应用图标、启动图、gradle wrapper 等）。
// 用法：node scripts/restore-binary-assets.mjs
// 这些资源是二进制，直接存进版本库会被当作文本改坏，所以以 base64 随源码一起带着。
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const SRC = path.join(ROOT, 'assets.b64');

if (!fs.existsSync(SRC)) {
  console.log('仓库里没有 assets.b64 目录，不需要还原');
  process.exit(0);
}

let n = 0;
for (const name of fs.readdirSync(SRC)) {
  if (!name.endsWith('.b64')) continue;
  const rel = name.slice(0, -4).split('__').join('/');
  const out = path.join(ROOT, rel);
  fs.mkdirSync(path.dirname(out), { recursive: true });
  const data = fs.readFileSync(path.join(SRC, name), 'utf8').replace(/\s+/g, '');
  fs.writeFileSync(out, Buffer.from(data, 'base64'));
  console.log('还原 ' + rel);
  n++;
}
console.log('共还原 ' + n + ' 个文件');
