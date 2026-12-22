"""ReaR 베어메탈 복구 VNC 자동화 (loopback 5906). usage: 80_rear_recover.py shot NAME | key NAME KEY.. | type NAME TEXT | wait SEC"""
import struct, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import vnc_grub_enter as v
OUT = Path(__file__).resolve().parents[2] / "docs/reports/bareos_rear_manual"
KEYS = {"enter": 0xFF0D, "down": 0xFF54, "up": 0xFF52, "tab": 0xFF09, "esc": 0xFF1B}
def press(s, k):
    for d in (1, 0): s.sendall(struct.pack(">BBxxI", 4, d, k)); time.sleep(0.05)
def main():
    a = sys.argv[1:]; s, rd, w, h = v.conn(5906); time.sleep(0.5)
    if a[0] == "key":
        for k in a[2:]: press(s, KEYS[k])
    elif a[0] == "type":
        for ch in a[2]: press(s, ord(ch) if ch != "\n" else 0xFF0D)
        press(s, 0xFF0D)
    time.sleep(1.5)
    if a[0] != "wait": print(v.grab(s, rd, w, h, str(OUT / f"{a[1]}.png")))
main()
