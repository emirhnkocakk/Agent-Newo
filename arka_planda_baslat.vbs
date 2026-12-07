Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
klasor = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = klasor
sh.Run """" & klasor & "\.venv\Scripts\pythonw.exe"" """ & klasor & "\ajan.py"" calistir", 0, False
