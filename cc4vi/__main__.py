"""The entry point, for `python -m cc4vi` and for the .exe.

  CC4VI Converter.exe [--data <folder>]      opens the window
  CC4VI Converter.exe --run-script <file> …  runs a Python script: VISE's installer is one, and there may be no Python
  CC4VI Converter.exe --self-check <report>  checks that the build is complete, with an empty library
"""
import multiprocessing
import os
import pathlib
import runpy
import sys
import tempfile
import traceback


def run_script(arguments):
    for stream in (sys.stdout, sys.stderr):
        if stream:
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.argv = arguments
    runpy.run_path(arguments[0], run_name="__main__")
    return 0


def main():
    arguments = sys.argv[1:]
    if arguments[:1] == ["--run-script"] and len(arguments) > 1:
        return run_script(arguments[1:])
    if arguments[:1] == ["--self-check"] and len(arguments) > 1:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            os.environ["CC4VI_DATA"] = folder
            from cc4vi import selfcheck
            return selfcheck.main(arguments[1])
    if arguments[:1] == ["--data"] and len(arguments) > 1:
        os.environ["CC4VI_DATA"] = str(pathlib.Path(arguments[1]).resolve())  # before `paths` is loaded
    try:
        from cc4vi.interface.app import main as window
        return window()
    except Exception:  # not even the window could be made: the system draws the message
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, "CC4VI Converter could not start.\n\n" + traceback.format_exc()[-900:],
                                         "CC4VI Converter", 0x10)
        return 1


if __name__ == "__main__":
    multiprocessing.freeze_support()  # the .exe is also what its worker processes run
    sys.exit(main())
