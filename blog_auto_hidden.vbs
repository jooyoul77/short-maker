' blog_auto 를 창 없이 한 번 실행한다 (작업 스케줄러용).
Dim sh, fso, d
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
d = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = d
sh.Run "cmd /c """ & d & "\run_blog_auto.bat""", 0, True
