' Starts studio.worker --bridge with NO console window; stdout/stderr -> logs\worker.log
Dim sh, fso, d
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
d = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = d
sh.Run "cmd /c """ & d & "\worker_loop_logged.bat""", 0, False
