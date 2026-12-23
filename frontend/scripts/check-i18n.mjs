// Every interface text (tr, trn) needs a Serbian entry, and an entry may only use the placeholders its key has.
import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const app = fileURLToPath(new URL("../app", import.meta.url));
// The same in both languages: product names, codes and commands.
const SAME = new Set(readFileSync(new URL("./i18n-same.txt", import.meta.url), "utf8").split("\n").filter(Boolean));

const files = (dir) => readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
  e.isDirectory() ? files(join(dir, e.name)) : /\.tsx?$/.test(e.name) ? [join(dir, e.name)] : []);
const entries = new Map([...["sr.ts", "sr-server.ts"].map((f) => readFileSync(join(app, "lib", f), "utf8")).join("\n").matchAll(/^ {2}("(?:[^"\\]|\\.)*"): ("(?:[^"\\]|\\.)*"),$/gm)]
  .map((m) => [JSON.parse(m[1]), JSON.parse(m[2])]));
const slots = (s) => new Set(s.match(/\{\d+\}/g) ?? []);

const problems = [];
for (const file of files(app)) {
  if (/i18n\.tsx$|sr(-server)?\.ts$/.test(file)) continue;
  for (const m of readFileSync(file, "utf8").matchAll(/\btrn?\(("(?:[^"\\]|\\.)*")/g)) {
    const key = JSON.parse(m[1]);
    if (!entries.has(key) && !SAME.has(key)) problems.push(`no Serbian text in ${file.slice(app.length + 1)}: ${key}`);
  }
}
for (const [key, value] of entries) {
  const known = slots(key);
  for (const s of slots(value)) if (!known.has(s)) problems.push(`${s} is not in the English text: ${key}`);
}
if (problems.length) { console.error([...new Set(problems)].join("\n")); process.exit(1); }
console.log(`${entries.size} Serbian entries, nothing missing`);
