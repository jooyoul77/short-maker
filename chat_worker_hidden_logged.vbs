' Starts scripts\github_chat_worker.py with NO console window; stdout/stderr -> logs\chat_worker.log
' Duplicate start is blocked by the worker's own singleton (127.0.0.1:47454).
Dim sh, fso, d
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
d = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = d
sh.Environment("PROCESS")("PYTHONUTF8") = "1"
If Not fso.FolderExists(d & "\logs") Then fso.CreateFolder(d & "\logs")
sh.Run "cmd /c """"" & d & "\studio\.venv\Scripts\python.exe"" scripts\github_chat_worker.py >> logs\chat_worker.log 2>&1""", 0, False
