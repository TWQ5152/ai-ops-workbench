' One-click daily entry (Windows): runs the local pipeline and shows the result.
' ASCII only on purpose: VBScript files with non-ASCII text need UTF-16 encoding,
' which breaks easily when edited by different tools.
Option Explicit
Dim fso, sh, root, rc
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
root = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
sh.CurrentDirectory = root
rc = sh.Run("cmd /c python pipeline\run_daily.py", 1, True)
If rc = 0 Then
  MsgBox "Daily update finished. Open demo\index.html to view the panel.", vbInformation, "Unit Monitor"
Else
  MsgBox "Daily update failed (exit code " & rc & "). See the console output for details.", vbExclamation, "Unit Monitor"
End If
