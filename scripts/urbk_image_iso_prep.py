"""이미지 복구 ISO 준비: UrBackup Restore Stick 2.6.0 (x64) ISO 위치 확인·CD-ROM 마운트.
사용: python scripts/urbk_image_iso_prep.py check|download|mount [--yes]
 - ISO 는 D:\\vm\\iso 에 둔다(파일명에 urbackup·restore 포함).
 - download: URBK_ISO_URL(urbackup.org 공식 링크)이 설정돼 있을 때만.
 - mount: 안내 출력. --yes 면 Client 를 soft 종료 → .vmx 에 ISO CD-ROM 추가 → 기동."""
import sys, os, subprocess, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
from urbk_vm import detect, load_env, find_vmrun

ISO_DIR = Path(r"D:\vm\iso")


def find_iso():
    if ISO_DIR.is_dir():
        for p in ISO_DIR.glob("*.iso"):
            n = p.name.lower()
            if "urbackup" in n and "restore" in n:
                return p
    return None


def download():
    url = os.environ.get("URBK_ISO_URL") or load_env().get("URBK_ISO_URL")
    if not url or "urbackup.org" not in url:
        raise SystemExit("공식 다운로드 페이지(urbackup.org)에서 ISO 를 D:\\vm\\iso 에 저장하거나 URBK_ISO_URL 지정")
    ISO_DIR.mkdir(parents=True, exist_ok=True)
    dst = ISO_DIR / "UrBackup Restore Stick 2.6.0 x64.iso"
    urllib.request.urlretrieve(url, dst)
    print("saved", dst)


def mount(yes):
    iso = find_iso()
    if not iso:
        raise SystemExit("ISO 없음: check/download 먼저")
    vmx = detect()["client"]
    if not vmx:
        raise SystemExit("Client VM 탐지 실패")
    print("수동: VMware > Client > Settings > CD/DVD > Use ISO image file =", iso, "> Connected 체크 > 부팅 시 Esc 로 CD 선택")
    if not yes:
        print("자동 적용은 --yes")
        return
    vmrun = find_vmrun()
    subprocess.run([vmrun, "-T", "ws", "stop", vmx, "soft"])
    lines = [l for l in Path(vmx).read_text(encoding="utf-8").splitlines()
             if not l.lower().startswith(("ide1:0.", "bios.bootdelay"))]
    lines += ['ide1:0.present = "TRUE"', 'ide1:0.deviceType = "cdrom-image"',
              f'ide1:0.fileName = "{iso}"', 'ide1:0.startConnected = "TRUE"', 'bios.bootDelay = "5000"']
    Path(vmx).write_text("\n".join(lines) + "\n", encoding="utf-8")
    subprocess.run([vmrun, "-T", "ws", "start", vmx])


if __name__ == "__main__":
    a = sys.argv[1] if len(sys.argv) > 1 else "check"
    if a == "check":
        print("ISO:", find_iso() or "없음 (D:\\vm\\iso)")
    elif a == "download":
        download()
    elif a == "mount":
        mount("--yes" in sys.argv)
