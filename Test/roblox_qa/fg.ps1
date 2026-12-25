Add-Type @"
using System;using System.Runtime.InteropServices;
public class W{[DllImport("user32.dll")]public static extern bool ShowWindow(IntPtr h,int c);[DllImport("user32.dll")]public static extern bool SetForegroundWindow(IntPtr h);}
"@
$p=Get-Process RobloxStudioBeta|select -First 1
"handle: $($p.MainWindowHandle) title: $($p.MainWindowTitle)"
[W]::ShowWindow($p.MainWindowHandle,9)|Out-Null
[W]::SetForegroundWindow($p.MainWindowHandle)
Start-Sleep 2
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$b=[Windows.Forms.SystemInformation]::VirtualScreen;$bm=New-Object Drawing.Bitmap $b.Width,$b.Height;$g=[Drawing.Graphics]::FromImage($bm);$g.CopyFromScreen($b.Location,[Drawing.Point]::Empty,$b.Size);$bm.Save("D:\shorts-maker\Test\roblox_qa\s2.png")
