"""UrBackup Client VM VNC(127.0.0.1:5905) 최소 RFB 클라이언트: 캡처·키 입력. 사용: urbk_vnc.py shot out.png | key Return [wait out.png]"""
import socket, struct, sys, time
from PIL import Image
KEYS = {"Return": 0xFF0D, "Tab": 0xFF09, "Down": 0xFF54, "Up": 0xFF52, "Escape": 0xFF1B, "space": 0x20}

def rfb(port=5905):
    s = socket.create_connection(("127.0.0.1", port), 10)
    s.recv(12); s.sendall(b"RFB 003.008\n")
    n = s.recv(1)[0]; types = s.recv(n)
    assert 1 in types, f"인증 필요 {list(types)}"
    s.sendall(b"\x01"); assert struct.unpack(">I", s.recv(4))[0] == 0
    s.sendall(b"\x01")
    w, h = struct.unpack(">HH", s.recv(4)); s.recv(16)
    ln = struct.unpack(">I", s.recv(4))[0]; s.recv(ln)
    s.sendall(struct.pack(">BxxxBBBBHHHBBBxxx", 0, 32, 24, 0, 1, 255, 255, 255, 16, 8, 0))
    s.sendall(struct.pack(">BxH", 2, 1) + struct.pack(">i", 0))
    return s, w, h

def rd(s, n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c: raise EOFError
        b += c
    return b

def shot(out, port=5905):
    s, w, h = rfb(port)
    img = Image.new("RGB", (w, h))
    s.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, w, h))
    got = False
    while not got:
        t = rd(s, 1)[0]
        if t != 0: raise RuntimeError(f"msg {t}")
        n, = struct.unpack(">xH", rd(s, 3))
        for _ in range(n):
            x, y, rw, rh, enc = struct.unpack(">HHHHi", rd(s, 12))
            assert enc == 0
            data = rd(s, rw * rh * 4)
            img.paste(Image.frombuffer("RGB", (rw, rh), data, "raw", "BGRX", 0, 1), (x, y)); got = True
    img.save(out); s.close()

def key(name, port=5905):
    s, _, _ = rfb(port); k = KEYS[name]
    for d in (1, 0):
        s.sendall(struct.pack(">BBxxI", 4, d, k)); time.sleep(0.1)
    time.sleep(0.3); s.close()

def click(x, y, port=5905):
    s, _, _ = rfb(port)
    for m in (0, 1, 0):
        s.sendall(struct.pack(">BBHH", 5, m, x, y)); time.sleep(0.15)
    time.sleep(0.3); s.close()

if __name__ == "__main__":
    a = sys.argv
    if a[1] == "shot": shot(a[2])
    elif a[1] == "click":
        click(int(a[2]), int(a[3]))
        if len(a) > 5: time.sleep(int(a[4])); shot(a[5])
    elif a[1] == "key":
        key(a[2])
        if len(a) > 4: time.sleep(int(a[3])); shot(a[4])
