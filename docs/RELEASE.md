# Releasing Launch Control

How a version is released (LC-19c, D-074). For 0.1.0 the release is **private**: a GitHub Release in the private repository, with the Windows package and its checksum. Making the repository or a release public is a later decision of the owner.

Every step records its evidence (a command and its actual output, a file and its SHA-256, a checklist with pass or fail). The evidence goes into `docs/STATUS.md`. A step without evidence has not happened.

The private words file stays outside the repository (D-070). Below it is `C:\path\outside\the\repository\private-words.txt`.

## Who does what

| Step | Who |
|---|---|
| 1. Release commit | builder, committed with the owner's approval |
| 2. Checks of the source | builder |
| 3. Build | builder or owner (the private words file is the owner's) |
| 4. Smoke and clean machine | builder runs the smoke; the owner runs the checklist in the virtual machine |
| 5. `main` and the tag | builder, with the owner's approval |
| 6. Release check | builder or owner |
| 7. Push and draft release | builder, with the owner's approval; the owner publishes the draft |
| 8. Evidence | builder |

## 1. Release commit
On the ticket's branch, a commit that only:
- dates the version's entry in `CHANGELOG.md`: `## 0.1.0 — YYYY-MM-DD`, the day the tag is made;
- says in `docs/STATUS.md` that this commit is the release candidate.

`__version__` in `launch_control/__init__.py` must already be the version. If a later step fails, fix it in a new commit, make a new release commit, and start again from step 2. A tag is made only at step 5, so nothing has to be moved.

## 2. Checks of the source
```
.venv\Scripts\python.exe -m unittest discover -s tests
py -3.12 scripts\check_package.py --private-words C:\path\outside\the\repository\private-words.txt
```
Also ruff format, the pyflakes rules, mypy and `npm run build` as in [DEVELOPMENT.md](DEVELOPMENT.md#tests). CI must pass on the pushed branch when it is pushed (step 7).

## 3. Build
From the release commit, with nothing changed and no untracked file (`git status` shows nothing):
```
py -3.12 scripts\build_windows.py --private-words C:\path\outside\the\repository\private-words.txt
```
or `& (uv python find 3.12) scripts\build_windows.py ...` (see [DEVELOPMENT.md](DEVELOPMENT.md#windows-package)). The package's `BUILD.txt` records the commit and whether the tree was clean. A build from a modified tree says so in `BUILD.txt` and cannot be released. Record the ZIP's name, size, file count and SHA-256 that the build prints.

## 4. Smoke and clean machine
```
py -3.12 scripts\smoke_package.py
```
Then [packaging/CHECKLIST.md](../packaging/CHECKLIST.md) on this ZIP **in a virtual machine** (its section "In a virtual machine"; owner's choice: VirtualBox with Microsoft's Windows evaluation image). Record the checklist's results, the Windows build, and the ZIP's SHA-256 as the virtual machine computed it.

## 5. `main` and the tag
When steps 2–4 have passed on this commit, and with the owner's approval:
```
git switch main
git merge --ff-only <release branch>
git tag -a v0.1.0 -m "Launch Control 0.1.0"
```
`main` moves forward to the release commit without a merge commit (owner's choice). `--ff-only` stops if `main` has a commit that the branch does not.

## 6. Release check
On `main` at the tag:
```
py -3.12 scripts\release.py --private-words C:\path\outside\the\repository\private-words.txt
```
It publishes nothing. It checks the CHANGELOG date, a clean tree, an annotated `v0.1.0` on HEAD that `main` contains, the ZIP against its `.sha256`, and `BUILD.txt` against the tag's commit. It also runs `check_package.py` with the private words on the unpacked ZIP and the working tree. Every failure is listed. If all pass, it writes `dist\LaunchControl-0.1.0-release-notes.md` from the CHANGELOG entry and prints the release command.

## 7. Push and draft release
With the owner's approval of each:
```
git push origin main v0.1.0
gh release create v0.1.0 --draft --verify-tag --title "Launch Control 0.1.0" --notes-file dist\LaunchControl-0.1.0-release-notes.md dist\LaunchControl-0.1.0-windows-x64.zip dist\LaunchControl-0.1.0-windows-x64.zip.sha256
```
The release is a draft until the owner publishes it on GitHub. In a private repository, a published release is seen only by those with access to the repository. Check that CI passed on the pushed `main`. Download the ZIP from the draft and compare its SHA-256 with the `.sha256`.

## 8. Evidence
In `docs/STATUS.md`, in a commit on `main` after the tag: the date, the tag and its commit, the ZIP's name, size and SHA-256, and the results of steps 2–7. Paths to the evidence (the checklist's notes, the commands' output) are included where they are kept.

## Not part of a release
- Signing the program. It is not signed, and `packaging/README.txt` says what SmartScreen and antivirus programs do.
- A separate source archive. The source is the tag, and its commit hash identifies it.
- Making anything public. Before the repository is made public, its whole history must be checked: the spec, `CLAUDE.md` and the decision log name the owner's private project, and the baseline commit holds the private alpha as received.
