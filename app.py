"""Launch Control entry point: start.bat runs `python app.py`, and the Windows package (LC-18d) is built from it.
The application is the launch_control package (D-030): api/ (HTTP routes), services/ (business rules),
repository.py (database access)."""

import sys

from launch_control.launcher import run

if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
