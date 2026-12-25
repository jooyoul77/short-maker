import sys,time,ctypes
sys.path.insert(0,'Test/gui_agent_v1')
from PIL import ImageGrab
x,y=int(sys.argv[1]),int(sys.argv[2])
u=ctypes.windll.user32
u.SetCursorPos(x,y);time.sleep(.2);u.mouse_event(2,0,0,0,0);u.mouse_event(4,0,0,0,0)
time.sleep(float(sys.argv[3]) if len(sys.argv)>3 else 3)
im=ImageGrab.grab(all_screens=True).crop((0,0,2560,1440));im.resize((1920,1080)).save('tmp/lp35/s.png')
