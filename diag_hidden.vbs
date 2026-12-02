' hidden diag run (same chain as the worker: wscript -> cmd -> python)
Dim sh, fso, d
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
d = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = d
sh.Run "cmd /c ""set PYTHONUTF8=1&& cd /d """"" & d & """"" && studio\.venv\Scripts\python.exe tools\diag_claude_auth.py scheduler""", 0, True
