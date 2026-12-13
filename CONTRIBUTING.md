# Contributing

Thank you for your interest. Launch Control is a one-person project for now, so:

- **Issues are welcome:** bug reports, questions and ideas. Search the open issues first.
- **Pull requests are not accepted yet.** If you have a fix, describe it in an issue instead.
- **Security problems are never reported in an issue.** See [SECURITY.md](SECURITY.md).

## A good bug report

- The version: the name of the Windows package's ZIP, or the commit if you run from source.
- Windows' version, and whether you use the package or `start.bat`.
- What you did, what you expected, and what happened instead.
- If the app showed an error with a `ref` code, the matching line from `%LOCALAPPDATA%\LaunchControl\logs\launch-control.log`. The log holds no request bodies, tokens or local paths, but read it before you paste it.

Never attach your real data: no database, backup, project file, receipt or screenshot with private names. If a problem needs data to show it, make a new project with invented data.

## Ideas

Launch Control stays local, single-user and offline, with nothing that needs an account, a paid service or an AI ([the specification](docs/spec/01_Specification.md) says what is in and out of scope). An idea that fits that is the most likely to be taken up.

## Working on the code yourself

You are free to change your own copy under the [MIT License](LICENSE). [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) explains the code layout, the tests and how to build the UI and the Windows package.
