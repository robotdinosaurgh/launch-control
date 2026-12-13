# Clean-machine checklist for the Windows package (LC-18d, D-071; LC-19c, D-074)

Run this as a **standard (not administrator) Windows account that has never had Python or Node**: on this PC, a new
local account (owner's choice, D-071); for a release, in a clean virtual machine (see "In a virtual machine" below,
and docs/RELEASE.md). Use a test project with made-up data, not your real one.

Record for each run: the date, Windows edition and build (`winver`), the account type, the ZIP's file name and SHA-256,
and for each step **pass** or **fail** with what you saw. Copy the results into `docs/STATUS.md`.

## Before you start
1. Sign in as the standard account. In PowerShell: `where.exe python node` must find nothing (the Microsoft Store
   alias `python.exe` in `WindowsApps` counts as nothing only if running it opens the Store). On a computer where
   someone installed Python for all users, `where.exe py` finds `C:\Windows\py.exe`: record it and what `py -0p`
   lists. The program never calls Python, so this does not stop the test, but only a clean machine shows it fully.
2. Copy the ZIP and its `.sha256` to the account's Downloads folder. `Get-FileHash <zip> -Algorithm SHA256` must
   match the `.sha256` file.

## In a virtual machine
Owner's choice for a release (D-074): VirtualBox, with the Windows evaluation virtual machine or ISO that Microsoft
offers for developers. Neither goes into the repository.
1. Create the machine from Microsoft's image without Guest Additions (they install drivers and tools that a user's
   computer does not have). Take a snapshot named "clean" before anything else, so every run starts from it.
2. In the machine, create a **standard** local account and sign in to it. The evaluation image's own account is an
   administrator, and its image may contain developer tools: run "Before you start" in the standard account, and
   record what `where.exe python node py` finds. Sign in to the new account once, shut Windows down, and take a
   second snapshot named "clean-standard" before anything else is copied in or run. Later runs start from it, so
   the account is not made again; "clean" stays, because "clean-standard" is stored as changes to it.
3. Copy the ZIP and its `.sha256` in without a shared folder, on a small virtual disk made with Windows' own tools:
   - On the host, open Disk Management (`diskmgmt.msc`, as an administrator of the host). Action, Create VHD: a file
     outside the repository (for example `Documents\lc-release.vhd`), 200 MB, VHD, fixed size.
   - Right-click the new disk, Initialize Disk (GPT), then New Simple Volume (NTFS, quick format). Copy the ZIP and
     its `.sha256` onto it. Right-click the disk again, Detach VHD. A VHD must never be attached to the host and the
     machine at the same time.
   - With the machine turned off, in VirtualBox: Settings, Storage, the SATA controller, Add Hard Disk, and choose
     the VHD. Start the machine; the disk appears as a drive. Copy both files to the standard account's Downloads.
   Attach it after taking the snapshots, so restoring a snapshot also removes it. Then turn the machine's
   network off in VirtualBox (Settings, Network, cable unplugged) for step 4.
4. Run the steps below. Record the VirtualBox version, the image's name and Windows build, the snapshot the run
   started from, and the ZIP's SHA-256 as the machine computed it. Without Guest Additions nothing can be pasted
   into the machine, so make the folder of step 1 in PowerShell from character codes:
   `$d = "$HOME\Documents\L$([char]0xE4)unch Contr$([char]0xF6)l $([char]0x8A66)"`, then
   `New-Item -ItemType Directory $d` and `Expand-Archive <zip> $d`.
5. Restore the "clean-standard" snapshot when done, so the next release starts from the same machine.

## Steps
| # | Do | Expect |
|---|---|---|
| 1 | Extract the ZIP to `Documents\Läunch Contröl 試` (spaces and non-ASCII on purpose) | One folder `LaunchControl` with `LaunchControl.exe`, `README.txt`, `LICENSE.txt`, `NOTICE.txt`, `BUILD.txt`, `licenses`, `_internal`. No administrator prompt. `BUILD.txt` names the version, the commit, and "Source tree: clean". |
| 2 | Double-click `LaunchControl.exe` | Possibly SmartScreen ("Windows protected your PC"): More info, Run anyway. Note whether it appeared and what the antivirus did. A console window opens; the default browser opens the app. |
| 3 | Create a project, a task and an expense; attach a small PDF or picture (PNG or JPEG) as a receipt. Receipts do not accept text files. | All saved. |
| 4 | Turn off the network (Wi-Fi and cable), reload the page, add another task | Works the same offline. |
| 5 | Double-click `LaunchControl.exe` again while it runs | A second window says it is already running and waits for Enter. |
| 6 | Click **Quit** in the app | The console says "Launch Control stopped." and closes. |
| 7 | Start it again | The project, task, expense and receipt are there. |
| 8 | Stop it with **Ctrl+C** in the console window | It stops. |
| 9 | Create a backup on the Backups page, then restore it | Both succeed. |
| 10 | Quit. Delete the `LaunchControl` folder, extract the ZIP again (update), start | Everything is still there. |
| 11 | Quit. Check `%LOCALAPPDATA%\LaunchControl` | `workspace.sqlite`, `backups`, `logs`. Open `logs\launch-control.log` in Notepad: no user name or folder path. Nothing was written to the program folder. |
| 12 | Uninstall: delete the program folder | Gone; Start menu and Apps list show nothing, because nothing was installed. The data folder stays until you delete it. |

## Afterwards
- Run `scripts\check_package.py --private-words <your list outside the repository> build\dist\LaunchControl` on the
  build machine, if the build did not already use the list.
- If an antivirus program quarantined the program, do not turn the antivirus off: note its name and the detection
  name, and report it as a false positive to the vendor.
