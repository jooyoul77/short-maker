import sys, os, json, uuid, urllib.request
ROOT = "D:/shorts-maker"; sys.path.insert(0, ROOT + "/tools"); import telegram_notify as tn
env = tn._read_env(); tok, chat = tn._creds()
cap = sys.argv[2]; bd = uuid.uuid4().hex
f = {"chat_id": chat, "caption": cap}; t = str(env.get("TG_TOPIC_PREVIEW", "")).strip()
if t.isdigit(): f["message_thread_id"] = t
body = b"".join(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in f.items())
body += f'--{bd}\r\nContent-Disposition: form-data; name="photo"; filename="c.jpg"\r\nContent-Type: image/jpeg\r\n\r\n'.encode() + open(sys.argv[1], "rb").read() + b"\r\n" + f"--{bd}--\r\n".encode()
r = urllib.request.Request(f"https://api.telegram.org/bot{tok}/sendPhoto", data=body, headers={"Content-Type": f"multipart/form-data; boundary={bd}"})
print("topic", bool(t.isdigit()), json.load(urllib.request.urlopen(r, timeout=60)).get("ok"))
