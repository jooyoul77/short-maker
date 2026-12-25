param([string]$op,[int]$x=0,[int]$y=0,[string]$out="s6.png",[int]$wait=3)
Add-Type @"
using System;using System.Runtime.InteropServices;
public class I{[DllImport("user32.dll")]public static extern bool SetCursorPos(int x,int y);[DllImport("user32.dll")]public static extern void mouse_event(uint f,uint x,uint y,uint d,int e);[DllImport("user32.dll")]public static extern void keybd_event(byte k,byte s,uint f,int e);}
"@
if($op -eq "click"){[I]::SetCursorPos($x,$y)|Out-Null;Start-Sleep -m 300;[I]::mouse_event(2,0,0,0,0);[I]::mouse_event(4,0,0,0,0)}
if($op -eq "f5"){[I]::keybd_event(0x74,0,0,0);[I]::keybd_event(0x74,0,2,0)}
if($op -eq "sf5"){[I]::keybd_event(0x10,0,0,0);[I]::keybd_event(0x74,0,0,0);[I]::keybd_event(0x74,0,2,0);[I]::keybd_event(0x10,0,2,0)}
Start-Sleep $wait
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$b=[Windows.Forms.SystemInformation]::VirtualScreen;$bm=New-Object Drawing.Bitmap $b.Width,$b.Height;$g=[Drawing.Graphics]::FromImage($bm);$g.CopyFromScreen($b.Location,[Drawing.Point]::Empty,$b.Size);$bm.Save("D:\shorts-maker\Test\roblox_qa\$out")
