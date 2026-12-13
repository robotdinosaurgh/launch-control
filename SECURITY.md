# Security

## Reporting a problem

Please report a security problem privately, through GitHub: on the repository's **Security** tab, choose **Report a vulnerability**. Do not open a public issue for it.

Say what you found, which version (the Windows package's ZIP name, or the commit), how to reproduce it, and what someone could do with it. Use synthetic data in what you send: never your real projects, backups, logs, receipts or tokens.

This is a one-person project, so there is no fixed time for an answer. You will get one when the report has been read, and the fix can thank you in [CHANGELOG.md](CHANGELOG.md) if you want to be named.

## Supported versions

Only the latest release gets security fixes. Launch Control is at 0.x: there is no long-term support yet.

## What Launch Control protects, and what it does not

Launch Control runs on one computer, for one user, with no account and no network service:

- It listens on 127.0.0.1 only, checks the Host and Origin of every request, and needs a session cookie and a CSRF token for every change. The session starts through a one-time link that the program opens in your browser.
- It loads nothing from the internet, sends nothing, and starts no other program than your browser. Imported files, Markdown and feedback are treated as untrusted data. Attached files are only ever downloaded, never opened.
- It keeps no secrets: there are no passwords, and a GitHub import is a file you save yourself.

It does **not** protect your data from malware, or from someone who can use your Windows account: the database and backups are not encrypted. A data folder chosen with `LC_DATA` takes the permissions of where it is; see "Who can read your data" under [Recovery in the user guide](docs/USER_GUIDE.md#recovery). Never make the server reachable from a network.

The Windows package is not signed. Check its SHA-256 checksum against the `.sha256` file published beside it.

Problems in these areas are in scope: anything that lets a web page, an imported file or another user of the computer read or change your data through Launch Control, run code, or make it connect anywhere.
