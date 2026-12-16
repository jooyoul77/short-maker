import json
from pathlib import Path
P = Path("docs/specs/storyboard_364_fusion_news.json")
sb = json.loads(P.read_text(encoding="utf-8")); cuts = {c["id"]: c for c in sb["cuts"]}
c2 = cuts["C2"]
drop = {"callout_label", "callout_value", "ctx_note", "stat_row"}
c2["elements"] = [e for e in c2["elements"] if e["id"] not in drop]
by = {e["id"]: e for e in c2["elements"]}
by["graph_card"].clear()
by["graph_card"].update({"id":"graph_card","kind":"real_chart","rect":[1040,180,820,470],
  "line":{"color":"#f3ead6","width":6,"shape":"data"},
  "series":[{"label":"12·07","value":816.28},{"label":"12·11","value":822.26}],
  "pins":[{"i":0,"kind":"low","text":"816.28원","dy":46},{"i":1,"kind":"high","text":"822.26원","dy":-46}],
  "source":"출처: 이데일리 · 원·엔 재정환율","axes":False})
by["chart_note"].update({"text":"실측값 · 12·07 → 12·11","rect":[1040,676,700,44],"font":30})
by["graph_note"].update({"text":"원·엔 재정환율","rect":[1040,724,620,44],"font":28})
ART = {"id":"article","kind":"article_card","rect":[72,166,892,668],"in":150,
  "paper":"#f3ead6","ink":"#141a24","rule":"#e0261c","band":"#0b1526","muted":"#5b6472",
  "masthead":"이데일리","meta":"원·엔 재정환율 · 12·07",
  "headline":["100엔당 816.28원","19년 만에 가장 낮은 값"],
  "paras":[["원·엔 재정환율이 12월 7일 장중 ","100엔당 816.28원","까지 내려왔습니다."],
           ["약 19년 만에 가장 낮은 수준입니다."],
           ["다음 주 일본은행 결정이 변수로 꼽힙니다."]],
  "focus":{"para":0,"part":1},"zoom":[1.0,1.45],"hl":"#f6cf55"}
c2["elements"].insert(len(c2["elements"]) - 1, ART)
c2["motion"] = [{"id":"dissolve_in","from":123,"to":131},{"id":"kenburns","from":123,"to":243},
  {"id":"graph_draw","from":127,"to":147,"easing":"ease_in_out"},{"id":"pin_pop","frames":[147,153],"ramp":8},
  {"id":"date_label_fade","from":133,"to":141},{"id":"panel_in","from":123,"to":133},
  {"id":"note_rise","from":150,"to":164},{"id":"article_in","from":150,"to":162,"easing":"ease_out"},
  {"id":"article_zoom","from":168,"to":232,"easing":"ease_in_out"},{"id":"hl_swipe","from":214,"to":230,"easing":"ease_out"}]
c2["copy_all"] = ["12·07","이데일리","원·엔 재정환율 · 12·07","100엔당 816.28원","19년 만에 가장 낮은 값",
  "원·엔 재정환율이 12월 7일 장중 ","까지 내려왔습니다.","약 19년 만에 가장 낮은 수준입니다.",
  "다음 주 일본은행 결정이 변수로 꼽힙니다.","출처: 이데일리 · 원·엔 재정환율",
  "실측값 · 12·07 → 12·11","원·엔 재정환율","816.28원","822.26원","12·07 · 19년 만에 가장 낮은 값",
  "도입","최저","반등","변수","12·07 816.28원 → 12·11 822.26원 · 19년 만에 가장 낮은 값 · 다음 주 일본은행 금리 결정"]
c3 = cuts["C3"]; b3 = {e["id"]: e for e in c3["elements"]}
b3["table"].update({"kind":"split_compare","rect":[120,230,1300,470]})
b3["row1"].update({"side":"left","rect":[150,262,560,392],"header":"최저","chip":"12·07","value":"816.28원","note":"19년 최저"})
b3["row2"].update({"side":"right","rect":[740,262,560,392],"header":"반등","chip":"12·11","value":"822.26원","note":"6원 반등"})
if "vs_divider" not in b3:
    c3["elements"].insert(c3["elements"].index(b3["table"]) + 1,
        {"id":"vs_divider","kind":"bar","rect":[700,262,4,392],"color":"#e0261c"})
c3["motion"] = [m for m in c3["motion"] if m["id"] != "split_in"]
c3["motion"].insert(2, {"id":"split_in","from":256,"to":272,"easing":"ease_out"})
c3["copy_all"] = ["최저","반등","12·07","816.28원","12·11","822.26원","19년 최저","6원 반등",
  "▲ 6원 가까이","12·07 → 12·11 · 6원 가까이 반등","도입","변수",
  "12·07 816.28원 → 12·11 822.26원 · 19년 만에 가장 낮은 값 · 다음 주 일본은행 금리 결정"]
c4 = cuts["C4"]; b4 = {e["id"]: e for e in c4["elements"]}
b4["chain"].clear()
b4["chain"].update({"id":"chain","kind":"timeline","axis":{"x0":300,"x1":1440,"y":466},
  "nodes":[{"i":1,"x":360,"y":466,"r":52,"chip":"12·07","label":"19년 최저"},
           {"i":2,"x":900,"y":466,"r":52,"chip":"12·11","label":"6원 반등"},
           {"i":3,"x":1440,"y":466,"r":52,"chip":"다음 주","label":"일본은행 결정 ?"}],
  "edges":[[1,2],[2,3]],"edge_width":6})
c4["copy_all"] = ["변수","19년 최저","6원 반등","일본은행 결정 ?","12·07","12·11","다음 주","816원 선",
  "도식 · 실제 시계열 아님","다음 주 일본은행 결정 · 816원 선, 지켜질까?","도입","최저","반등",
  "12·07 816.28원 → 12·11 822.26원 · 19년 만에 가장 낮은 값 · 다음 주 일본은행 금리 결정"]
P.write_text(json.dumps(sb, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("patched")
