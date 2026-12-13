Dim sh, fso, d, py, cmd, rc
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
d = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = d
py = d & "\.venv\Scripts\pythonw.exe"
If Not fso.FileExists(py) Then py = d & "\.venv\Scripts\python.exe"
If Not fso.FileExists(py) Then py = "pythonw.exe"
cmd = """" & py & """ """ & d & "\tray.py"""
rc = sh.Run(cmd, 0, True)
WScript.Quit rc
