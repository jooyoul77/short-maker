import argparse
import json
from pathlib import Path
import sys

# Add repository root to sys.path for direct script execution
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_gateway import quality_gate


def _extract_reason_types(reasons):
    types = []
    for r in reasons:
        if isinstance(r, dict):
            t = r.get("type")
            if t:
                types.append(t)
        elif isinstance(r, str):
            types.append(r)
    return types


def classify(failed_cuts):
    data_cuts = []
    listen_cuts = []
    for c in failed_cuts:
        reasons = c.get("reasons", [])
        types = _extract_reason_types(reasons)
        
        # 새 dict를 만들어 원본 보존 및 reasons를 타입 문자열 리스트로 통일
        normalized_c = {
            "cut": c.get("cut"),
            "reasons": types,
            "script": c.get("script", "")
        }
        
        if types and all(t == "mispronounced" for t in types):
            listen_cuts.append(normalized_c)
        else:
            data_cuts.append(normalized_c)
            
    return {"data": data_cuts, "listen": listen_cuts}


def format_report(ok, classified, owner_waived):
    lines = []
    if ok:
        lines.append("결과: 합격")
    else:
        lines.append("결과: 불합격")
    
    data_list = classified.get("data", [])
    if data_list:
        data_parts = []
        for c in data_list:
            reasons_str = ", ".join(c["reasons"])
            data_parts.append(f"{c['cut']}번({reasons_str})")
        lines.append(f"시스템 수정 컷: {', '.join(data_parts)}")
    else:
        lines.append("시스템 수정 컷: 없음")
        
    listen_list = classified.get("listen", [])
    if listen_list:
        listen_nums = [str(c["cut"]) for c in listen_list]
        lines.append(f"귀로 확인하실 컷: {', '.join(listen_nums)}")
    else:
        lines.append("귀로 확인하실 컷: 없음")
        
    if owner_waived:
        waived_nums = [str(w.get("cut")) if isinstance(w, dict) else str(w) for w in owner_waived]
        lines.append(f"이미 면제된 컷: {', '.join(waived_nums)}")
    else:
        lines.append("이미 면제된 컷: 없음")
        
    return "\n".join(lines)


def exit_code(ok, classified):
    if ok:
        return 0
    if classified.get("data"):
        return 2
    if classified.get("listen"):
        return 3
    return 2


def main(argv=None):
    parser = argparse.ArgumentParser(description="Preflight Gate")
    parser.add_argument("--video", required=True, help="Path to video file")
    parser.add_argument("--script", help="Path to script file")
    parser.add_argument("--landscape", action="store_true", help="Landscape mode")
    
    args = parser.parse_args(argv)
    
    video_path = Path(args.video)
    if args.script:
        script_path = args.script
    else:
        script_path = str(video_path.with_suffix(".script.txt"))
        
    # run_upload_gate 호출
    qc = quality_gate.run_upload_gate(
        video=str(video_path),
        script=script_path,
        rerender=False,
        expect=None
    )
    
    stt = qc.get("stt", {})
    error_cuts = stt.get("error_cuts", [])
    owner_waived = stt.get("owner_waived", [])
    
    classified = classify(error_cuts)
    
    # ok 판정: error_cuts가 비어있거나, 모두 owner_waived 되었거나? 
    # 설계서와 기존 테스트 계약상 error_cuts가 비어있으면 ok
    ok = len(error_cuts) == 0
    
    report = format_report(ok, classified, owner_waived)
    print(report)
    
    # 결과 JSON 저장
    output_dir = Path("output/preflight")
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / f"{video_path.stem}.json"
    
    result_data = {
        "ok": ok,
        "classified": classified,
        "owner_waived": owner_waived,
        "qc": qc
    }
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(result_data, f, ensure_ascii=False, indent=2)
        
    return exit_code(ok, classified)


if __name__ == "__main__":
    raise SystemExit(main())
