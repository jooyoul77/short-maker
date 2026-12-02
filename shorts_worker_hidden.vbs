' Starts the shorts-queue worker with NO window (wscript //B). Waits so Task Scheduler shows the task as Running.
Dim sh, fso, d
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
d = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = d
sh.Run "cmd /c """ & d & "\worker_loop.bat""", 0, True
