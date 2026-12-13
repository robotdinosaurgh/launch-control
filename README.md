# Launch Control

A local workspace for planning, producing and launching an indie game: roadmap and tasks, calendar, budget, assets and their licences, risks, decisions, weekly reviews, marketing, playtests, issues, feedback and the release checklist, for several projects side by side.

It runs on your own computer and opens in your browser. It needs no account, no internet connection, no paid service and no AI, and it never posts, sends or changes anything on its own. Your projects stay in one database on your computer, with backups you can restore.

**Status:** version 0.1.1, a pre-release, for Windows (tested on Windows 11). The Windows package is not signed. What changed is in [CHANGELOG.md](CHANGELOG.md).

## Install the Windows package

1. From the repository's **Releases** page on GitHub, download `LaunchControl-<version>-windows-x64.zip` and the `.sha256` file beside it. Check the download in PowerShell: `Get-FileHash LaunchControl-<version>-windows-x64.zip -Algorithm SHA256` must print the checksum in the `.sha256` file.
2. Extract the whole ZIP to a folder you own, for example `Documents\LaunchControl`. Administrator rights are not needed, and nothing else is installed.
3. Double-click `LaunchControl.exe`. A console window opens, and your browser opens once the program is ready. Keep the window open while you work. To stop, click **Quit** in the app, or press Ctrl+C in the console window.

Windows SmartScreen may say "Windows protected your PC" because the program is not signed: choose **More info**, then **Run anyway**, if the checksum matched. Do not turn your antivirus off; if it quarantines the program, report a false positive to its vendor. The `README.txt` in the ZIP covers updating, uninstalling and antivirus warnings in full.

## Run from source

1. Install Python 3.12 or 3.11 from python.org, with the Python launcher enabled, and get this repository (a clone, or its ZIP extracted to a folder you own).
2. Double-click `start.bat`. The first run creates a virtual environment with Python 3.12 (or 3.11) and installs the hashed, locked dependencies from `requirements.lock` (internet required). Later runs work offline. The server listens on a random free port on 127.0.0.1, and the browser opens only after the server answers its health check. Keep the console open. To stop, click **Quit** in the app or press Ctrl+C in the console.

### If startup fails
- **Dependency install failed** (for example, no internet on the first run): connect and run start.bat again. Nothing needs deleting; the install is only marked complete (`.venv\launch-control-install.json`) after it succeeds, so the next start retries it.
- **Python not found or unsupported:** install Python 3.12 or 3.11 from python.org with the Python launcher enabled. An existing `.venv` built with another version still works but prints a warning; to rebuild it, rename the `.venv` folder and start again.
- **"Already running with this data folder":** another Launch Control is open. Use its browser tab, or stop it (Quit in the app, or Ctrl+C in its console window) and start again. Launch Control never stops another program for you.
- **Port:** a random free port is used by default. To pin one, set `$env:LC_PORT='8766'` before starting; if that port is taken, startup stops with a message and leaves the other program alone.
- **Browser did not open, or "no session in this tab":** stop Launch Control and start it again.
  - The startup link opens a session once, within 10 minutes; reusing it does nothing.
  - While the app runs, reloads and new tabs in that same browser keep working.
  - A different browser, or the same browser after it was closed, needs a restart of Launch Control.
- **Manual start:** in PowerShell in the extracted folder, run `py -3.12 scripts\bootstrap.py` (or `py -3.11`), then `.venv\Scripts\python.exe app.py`. `app.py --no-browser` starts without opening a browser; `app.py --smoke` starts, passes the health check and stops.

The package and `start.bat` use the same data folder, so both work with the same projects, though not at the same time.

Never expose this server on a public network.

## Your first project

Click **New project**. Under **Start from**, choose a blank project or the template *Indie game, from prototype to release*, which adds milestones, tasks with dependencies, risks and a release checklist, without any dates, estimates or scores: everything in it is a suggestion to change. A project file from another Launch Control is imported under **Backups and transfer**.

New to Launch Control? [A first guide](docs/GETTING_STARTED.md) walks you through your first project. The [user guide](docs/USER_GUIDE.md) explains every page.

## Your data

- Your projects are in `%LOCALAPPDATA%\LaunchControl\workspace.sqlite`, never in the program folder. Backups are in its `backups` folder, and a local log without your data in its `logs` folder.
- A daily backup is made on the first use each day, and another before every import, restore or upgrade. **Create backup** makes one now; **Backups and transfer** restores one. Keep a copy somewhere else as well.
- Another data folder can be chosen with the environment variable `LC_DATA`. A folder outside `%LOCALAPPDATA%` may be readable by other accounts on the computer. The data is not encrypted.
- **Update:** stop the program and replace the program folder (or the source) with the new version. The database is upgraded at the first start, after a backup.
- **Uninstall:** stop the program and delete its folder. Your data stays until you delete `%LOCALAPPDATA%\LaunchControl` yourself.

[Recovery](docs/USER_GUIDE.md#recovery) in the user guide covers backups, restore and moving to another computer in detail.

## Documentation

- [A first guide](docs/GETTING_STARTED.md): your first project, and what each page is for.
- [User guide](docs/USER_GUIDE.md): every page, backups and recovery.
- [Development](docs/DEVELOPMENT.md): code layout, tests, building the UI and the Windows package.
- [Specification](docs/spec/01_Specification.md), [decision log](docs/DECISIONS.md) and [status](docs/STATUS.md).

## Security

Launch Control listens on 127.0.0.1 only and loads nothing from the internet. Report a security problem privately, as [SECURITY.md](SECURITY.md) explains, never in a public issue.

## Contributing

Bug reports and ideas are welcome as issues; pull requests are not taken yet. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

Launch Control is released under the [MIT License](LICENSE), copyright 2026 robotdinosaurgh. It uses software by others under their own permissive licences: see [NOTICE](NOTICE) and [docs/DEPENDENCIES.md](docs/DEPENDENCIES.md).
