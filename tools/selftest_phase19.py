"""Phase 19 단위 테스트: 씬 타입별 긴 I2V 프롬프트 (GPU 불필요)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from studio.pipeline import scenes as S

ok = True
def check(name, cond):
    global ok
    print(("OK  " if cond else "FAIL"), name)
    ok = ok and cond

os.environ["SHORTS_I2V_LONG"] = "1"
tpl = S.load_template("product_short")
seen = set()
for i, b in enumerate(tpl["beats"], 1):
    _, v = S.draft_prompts("라면 그릇", "", i, b, "ramen bowl")
    seen.add(v)
    n = len(v.split())
    check(f"{b['id']}: 길이 {n}어 >= 60", n >= 60)
    check(f"{b['id']}: 제품 형태 고정 문구", "stable product edges" in v and "no logo warping" in v)
    check(f"{b['id']}: no-text 꼬리가 맨 끝", v.endswith(S.NO_TEXT))
    check(f"{b['id']}: 템플릿 변수 치환", "{" not in v)
    check(f"{b['id']}: 카메라/화풍 태그 유지", S.CAMERA_BY_BEAT[b["id"]] in v and S.STYLE_BY_BEAT[b["id"]] in v)
check("비트별 프롬프트가 서로 다름", len(seen) == len(tpl["beats"]))
# 템플릿 없음: 씬 번호 순환
a = S.draft_prompts("x", "", 1)[1]; b2 = S.draft_prompts("x", "", 2)[1]
check("비템플릿: 길이 및 순환", len(a.split()) >= 50 and a != b2 and a.endswith(S.NO_TEXT))
# 멱등: 이미 끝난 프롬프트를 _finish 에 다시 넣어도 태그 중복 없음
again = S._finish(a, "dolly in")
check("멱등(no-text 한 번만)", again.count(S.NO_TEXT) == 1)
# 기본값은 꺼짐
os.environ.pop("SHORTS_I2V_LONG", None)
off = S.draft_prompts("x", "", 3, tpl["beats"][2], "mop")[1]
check("기본(미설정)이면 확장 없음", "stable product edges" not in off and len(off.split()) < 40)
os.environ["SHORTS_I2V_LONG"] = "1"
# 기존 템플릿 기본 문구 보존
_, h = S.draft_prompts("x", "", 1, tpl["beats"][0], "mop")
check("템플릿 기본 문구 보존", "Fast punchy camera push-in on a mop" in h)
print("PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
