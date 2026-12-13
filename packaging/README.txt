Launch Control, Windows package
===============================

Launch Control is a local planner for launching a project. It runs on this computer only: it opens in your
browser at an address of the form http://127.0.0.1:<port>, and it needs no internet connection.

Install
-------
1. Check the download (optional): in PowerShell, run
       Get-FileHash LaunchControl-<version>-windows-x64.zip -Algorithm SHA256
   and compare the result with the .sha256 file published beside the ZIP.
2. Extract the whole ZIP to a folder you own, for example Documents\LaunchControl. Do not run the program
   from inside the ZIP. Administrator rights are not needed, and nothing else is installed.

Start and stop
--------------
- Double-click LaunchControl.exe. A console window opens, and your browser opens once the program is ready.
  Keep the window open while you work.
- To stop, click Quit in the app, or press Ctrl+C in the console window.
- If the program cannot start, the window stays open with the reason. Press Enter to close it.
- Only one copy can use a data folder at a time. If it says it is already running, use its browser tab.

First project
-------------
Click New project. Under Start from, choose a blank project or the template "Indie game, from prototype to
release", which adds milestones, tasks, risks and a release checklist that you can change. A project from
another Launch Control is imported under Backups and transfer.

Your data
---------
- Your projects are in %LOCALAPPDATA%\LaunchControl (workspace.sqlite), not in the program folder.
  Backups are in its backups folder, and a log without your data in its logs folder.
- Create backups and restore them on the Backups page. Keep a copy somewhere else as well.
- Another data folder can be chosen with the environment variable LC_DATA. A folder outside
  %LOCALAPPDATA% may be readable by other users of this computer: check its permissions.

Update
------
Stop the program, delete the old program folder, and extract the new ZIP. Your data stays where it is. A newer
version upgrades the database at its first start, after a backup (named pre-migration-...). An older version
refuses a database that a newer one has upgraded.

Uninstall
---------
Stop the program and delete its folder. That removes the program only. To remove your data as well, delete
%LOCALAPPDATA%\LaunchControl after keeping any backup you want.

Antivirus warnings
------------------
LaunchControl.exe is not signed. Windows SmartScreen may say "Windows protected your PC": choose More info, then
Run anyway, if the checksum matched. Some antivirus programs flag programs built with PyInstaller. Do not turn
your antivirus off. Check the checksum, scan the folder, and if it is quarantined, report it as a false positive
to the antivirus vendor or add an exception for this folder only.

Licence
-------
Launch Control is released under the MIT License: see LICENSE.txt and NOTICE.txt in this folder. It contains
software by others under their own licences. The licenses folder holds each one, and its README.txt lists every
part with its version and licence.

BUILD.txt names this version and the commit of the source code it was built from.
