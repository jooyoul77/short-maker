import sys, json, time
sys.path.insert(0, "Test/ai_warroom")
import muse_adb_bridge as m
facts = json.load(open("docs/reports/sian_chip10y_20261228/verified_facts.json", encoding="utf-8"))
lines = []
for f in facts["facts"]:
    lines.append(f'{f["id"]} {f["claim"]}={f["value"]}')
prompt = ("너는 한국어 경제 쇼츠 작가야. 아래 확정 팩트만 써서 '숫자로 읽는 세상' 60초 CNN 라이브 쇼츠 대본 1안과 위기·호기심형 제목 3안을 써줘. "
 "규칙: 첫 3초 강한 후킹, 아나운서 연결체(~인데요/~게 된 겁니다) 사용하고 ~입니다 연속 금지, 투자권유 0건, 마지막은 내 지갑 1줄 번역 후 구독 엔딩, 팩트표에 없는 숫자 금지, 가정값은 가정이라고 표기. 팩트: "
 + " / ".join(lines))
prompt = prompt.replace("\n", " ")
print(len(prompt))
br = m.MuseBridge(m.live_runner(), max_wait_sec=180)
try:
    r = br.ask(prompt)
    time.sleep(3)
    full = br.ask_full()
    json.dump({"ask": r, "full": full}, open("scratch/muse_chip10y_out.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("OK", full["method"], len(full["text"]))
except m.BridgeStop as e:
    print("STOP", e); sys.exit(2)
