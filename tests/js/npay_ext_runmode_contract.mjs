// 계약 테스트: docs/specs/npay_jupjup_ext.md §14. 구현자는 이 파일을 수정하지 않는다.
import assert from "node:assert/strict";
import { runModeFromSearch as f } from "../../tools/npay_jupjup_ext/runmode.js";
assert.equal(f("?run=force"), "force");
assert.equal(f("?run=FORCE"), "force");
assert.equal(f("?x=1&run=force&y=2"), "force");
assert.equal(f("?run=1"), "run");
assert.equal(f("?run=reload"), "reload");
assert.equal(f("?a=1&run=RELOAD"), "reload");
assert.equal(f("?run=now"), "run");
for (const v of ["", "?", "?run=", "?run=zzz", "?other=force", undefined, null]) assert.equal(f(v), null, String(v));
console.log("PASS 4 groups");
