@echo off
rem JarvisKulak.exe dosyasini derler (Windows'un kendi derleyicisiyle; ek kurulum gerekmez). Once Jarvis'i kapat.
set C=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319
"%C%\csc.exe" -nologo -optimize+ -unsafe -platform:x64 -target:winexe -codepage:65001 -out:"%~dp0..\JarvisKulak.exe" -win32icon:"%~dp0simge.ico" -resource:"%~dp0model.bin",model.bin -r:System.Drawing.dll -r:System.Windows.Forms.dll "%~dp0JarvisKulak.cs"
