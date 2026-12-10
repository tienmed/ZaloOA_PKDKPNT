Option Explicit
' Silent 24/7 launcher for Zalo OA Gateway (zero console flash, dynamic paths)
Dim fso, shell, projectRoot, localAppData, pythonwExe, pythonExe, runnerPy, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

projectRoot = fso.GetParentFolderName(WScript.ScriptFullName)
localAppData = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%")

pythonwExe = localAppData & "\ZaloOAGateway\.venv\Scripts\pythonw.exe"
pythonExe = localAppData & "\ZaloOAGateway\.venv\Scripts\python.exe"
runnerPy = projectRoot & "\run_service.py"

shell.CurrentDirectory = projectRoot

If fso.FileExists(pythonwExe) Then
    cmd = """" & pythonwExe & """ """ & runnerPy & """"
ElseIf fso.FileExists(pythonExe) Then
    cmd = """" & pythonExe & """ """ & runnerPy & """"
Else
    cmd = "pythonw """ & runnerPy & """"
End If

' 0 = vbHide (no window), False = do not wait
shell.Run cmd, 0, False
