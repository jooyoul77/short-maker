"""Minimal RFB client (loopback, no auth): capture / key. usage: vnc_grub_enter.py capture out.png | key out.png"""
import socket, struct, sys, time
from PIL import Image

def conn(port=5905):
    s = socket.create_connection(("127.0.0.1", port), timeout=15)
    def rd(n):
        b = b""
        while len(b) < n:
            c = s.recv(n - len(b))
            if not c: raise EOFError
            b += c
        return b
    rd(12); s.sendall(b"RFB 003.008\n")
    n = rd(1)[0]; types = rd(n)
    if 1 not in types: raise SystemExit(f"auth required: {list(types)}")
    s.sendall(b"\x01"); 
    if struct.unpack(">I", rd(4))[0] != 0: raise SystemExit("sec fail")
    s.sendall(b"\x01")
    w, h = struct.unpack(">HH", rd(4)); rd(16); ln = struct.unpack(">I", rd(4))[0]; rd(ln)
    s.sendall(struct.pack(">BxxxBBBBHHHBBBxxx", 0, 32, 24, 0, 1, 255, 255, 255, 16, 8, 0))
    s.sendall(struct.pack(">BxHi", 2, 1, 0))
    return s, rd, w, h

def grab(s, rd, w, h, out):
    s.sendall(struct.pack(">BBHHHH", 3, 0, 0, 0, w, h))
    img = Image.new("RGB", (w, h)); got = 0
    while got < w * h:
        t = rd(1)[0]
        if t != 0:
            if t == 2: continue
            raise SystemExit(f"msg {t}")
        n = struct.unpack(">xH", rd(3))[0]
        for _ in range(n):
            x, y, rw, rh, enc = struct.unpack(">HHHHi", rd(12))
            if enc != 0: raise SystemExit(f"enc {enc}")
            data = rd(rw * rh * 4)
            img.paste(Image.frombuffer("RGB", (rw, rh), data, "raw", "BGRX", 0, 1), (x, y)); got += rw * rh
    img.save(out); return img.size

if __name__ == "__main__":
    mode, out = sys.argv[1], sys.argv[2]
    s, rd, w, h = conn()
    time.sleep(1); print(grab(s, rd, w, h, out))
    if mode == "key":
        for d in (1, 0): s.sendall(struct.pack(">BBxxI", 4, d, 0xFF0D)); time.sleep(0.1)
