' Run gh-chat-worker with no console window (style 0 = hidden). Log: D:\_scratch\logs\gh-chat-worker\worker.log
' Duplicate start is blocked by the worker's own singleton (127.0.0.1:47454).
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = "D:\shorts-maker"
sh.Environment("PROCESS")("PYTHONUTF8") = "1"
cmd = "cmd /c ""D:\shorts-maker\studio\.venv\Scripts\python.exe scripts\github_chat_worker.py >> D:\_scratch\logs\gh-chat-worker\worker.log 2>&1"""
sh.Run cmd, 0, False
