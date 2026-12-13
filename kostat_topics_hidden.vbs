' Runs the daily KOSTAT topic collection with NO window. Waits so Task Scheduler shows the task as Running.
Dim sh, fso, d
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
d = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = d
sh.Run "cmd /c """ & d & "\run_kostat_topics.bat""", 0, True
