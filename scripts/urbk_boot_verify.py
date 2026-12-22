"""복구 후: Client VM 하드 종료 → .vmx 에서 복구 ISO(ide1:0) 분리 → 기동 → 표식 파일 소멸 검증. Client 전용."""
import sys, time, subprocess, shutil
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from urbk_vm import detect, find_vmrun, Guest

vmx = detect()["client"]; assert vmx and "client" in vmx.lower()
vmrun = find_vmrun()
if sys.argv[1] == "detach":
    subprocess.run([vmrun, "-T", "ws", "stop", vmx, "hard"])
    shutil.copy(vmx, vmx + ".bak_iso")
    lines = [l for l in Path(vmx).read_text(encoding="utf-8").splitlines() if not l.lower().startswith(("ide1:0.", "sata0:1.", "bios.bootorder", "bios.bootdelay"))]
    lines += ['bios.bootOrder = "hdd,cdrom"', 'bios.bootDelay = "0"']
    Path(vmx).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(subprocess.run([vmrun, "-T", "ws", "start", vmx]).returncode)
else:
    g = Guest(vmx)
    for _ in range(60):
        rc, out = g.ps("Test-Path C:\\AFTER_BACKUP_WILL_DISAPPEAR.txt; (Get-CimInstance Win32_OperatingSystem).LastBootUpTime")
        if rc == 0:
            print("exists/boot:", out.replace("\n", " | "))
            print("RESULT:", "MISSING = OS 롤백 PASS" if out.strip().splitlines()[0] == "False" else "STILL EXISTS = FAIL")
            break
        time.sleep(10)
    else:
        print("게스트 응답 없음", out)
