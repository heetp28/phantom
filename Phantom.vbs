' Phantom Developer Cockpit — Windowless Desktop App Launcher
Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = scriptDir

venvPython = scriptDir & "\.venv\Scripts\pythonw.exe"
mainScript = scriptDir & "\src\phantom\main.py"

If fso.FileExists(venvPython) Then
    WshShell.Run """" & venvPython & """ """ & mainScript & """", 0, False
Else
    WshShell.Run "pythonw.exe """ & mainScript & """", 0, False
End If
