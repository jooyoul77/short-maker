// 정적 검사: 확장 안의 모든 ES import 가 실제로 export 된 이름인지 확인(실크롬 로드 실패 방지).
import { readdirSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { join } from "node:path";
const dir = fileURLToPath(new URL("../../tools/npay_jupjup_ext/", import.meta.url));
const files = readdirSync(dir).filter((f) => f.endsWith(".js"));
const src = Object.fromEntries(files.map((f) => [f, readFileSync(join(dir, f), "utf8")]));
const exportsOf = (s) => {
  const out = new Set();
  for (const m of s.matchAll(/export\s+(?:async\s+)?(?:function\*?|const|let|class)\s+([A-Za-z0-9_$]+)/g)) out.add(m[1]);
  for (const m of s.matchAll(/export\s*\{([^}]*)\}/g)) for (const p of m[1].split(",")) { const n = p.trim().split(/\s+as\s+/).pop(); if (n) out.add(n); }
  return out;
};
import { spawnSync } from "node:child_process";
const bad = [];
for (const f of files) {  // 문법 검사(응답 잘림·괄호 누락 방지)
  const r = spawnSync(process.execPath, ["--input-type=module", "--check"], { input: src[f], encoding: "utf8" });
  if (r.status !== 0) bad.push(`${f}: 문법 오류 ${(r.stderr || "").split("\n").slice(0, 3).join(" ")}`);
}
for (const f of files) {
  for (const m of src[f].matchAll(/import\s*\{([^}]*)\}\s*from\s*["'](\.\/[^"']+)["']/g)) {
    const target = m[2].slice(2);
    if (!src[target]) { bad.push(`${f}: 없는 파일 ${target}`); continue; }
    const ex = exportsOf(src[target]);
    for (const p of m[1].split(",")) { const name = p.trim().split(/\s+as\s+/)[0]; if (name && !ex.has(name)) bad.push(`${f}: ${target} 에 export ${name} 없음`); }
  }
}
if (bad.length) { console.error("FAIL\n" + bad.join("\n")); process.exit(1); }
console.log(`PASS imports ok (${files.length} files)`);
