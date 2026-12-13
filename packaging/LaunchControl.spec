# PyInstaller build of the Windows package (LC-18d, D-071). Run by scripts\build_windows.py, not by hand:
# that script installs the locked tools, adds the README and licence notices, zips the folder and checks it.
#
# One folder, not one file: nothing is unpacked into a temporary folder at each start, the program starts faster,
# and antivirus programs flag it less often. No UPX, for the same reason.
import pathlib

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

REPO = pathlib.Path(SPECPATH).parent  # noqa: F821 (SPECPATH is set by PyInstaller)

a = Analysis(  # noqa: F821
    [str(REPO / "app.py")],
    pathex=[str(REPO)],
    # The program reads these by path (state.ROOT): the compiled UI, the database migrations and the templates.
    datas=[
        (str(REPO / "static"), "static"),
        (str(REPO / "migrations"), "migrations"),
        (str(REPO / "templates"), "templates"),
        *collect_data_files("tzdata"),
    ],
    # uvicorn chooses its protocol and lifespan modules by name at run time.
    hiddenimports=collect_submodules("uvicorn") + collect_submodules("launch_control"),
    # setuptools, packaging and distutils are build tools of .venv-build that PyInstaller's analysis took in, without
    # any import by the program (LC-19b): the program does not use them, and their licences were not in the package.
    excludes=["tkinter", "_tkinter", "pydoc_data", "lib2to3", "idlelib", "ensurepip", "venv", "test"]
    + ["setuptools", "pkg_resources", "_distutils_hack", "distutils", "packaging"],
    noarchive=False,
    optimize=0,  # asserts and docstrings stay: FastAPI reads docstrings into the API description
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LaunchControl",
    console=True,  # its window shows the address and messages; Ctrl+C or Quit in the app stops it
    icon="NONE",
    version=str(REPO / "build" / "version_info.txt"),  # written by build_windows.py from launch_control.__version__
    upx=False,
    strip=False,
    debug=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    name="LaunchControl",
    upx=False,
    strip=False,
)
