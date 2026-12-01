' Start the window without a console flash.
Set shell = CreateObject("WScript.Shell")
Set files = CreateObject("Scripting.FileSystemObject")
folder = files.GetParentFolderName(WScript.ScriptFullName)
shell.Run """" & folder & "\ClaudeGuard.exe"" app", 0, False
