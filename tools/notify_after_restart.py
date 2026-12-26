"""restart.flag 로 예약한 워커 재기동이 끝나면(PID 변경) 채팅방에 새 PID·동시 처리 수를 1회 보고하고 종료."""
import json, os, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HB = os.path.join(ROOT, "output", "worker", "heartbeat.json")
def hb():
    try: return json.load(open(HB, encoding="utf-8"))
    except Exception: return {}
old = int(sys.argv[1]); t0 = time.time()
while time.time() - t0 < 12 * 3600:
    h = hb()
    if h.get("pid") and h["pid"] != old:
        time.sleep(15); h = hb()
        msg = (f"워커 안전 재기동 완료: 새 PID {h.get('pid')} (기동 {h.get('started_at')}), '# lane: side' 활성.\n"
               f"동시 처리: main(GPU) 1 + code 1 + side 최대 3 (WORKER_SIDE_MAX=3, 풀 8). 독립 조사·문서·테스트만 side 병렬, 크롬·git·adb 는 직렬 유지.")
        subprocess.run([os.path.join(ROOT, "studio", ".venv", "Scripts", "python.exe"),
                        os.path.join(ROOT, "scripts", "github_chat_worker.py"), "--say", msg], cwd=ROOT)
        break
    time.sleep(20)
