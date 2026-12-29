# Building

You need Windows 10 or 11, 64-bit, and Python 3.13 from [python.org](https://www.python.org). From a clean copy of the
repository:

```
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install --only-binary :all: -r requirements-build.txt
.venv\Scripts\python -c "from cc4vi.components import tools; tools.SCRIPTS.do('install', print)"
.venv\Scripts\python -m unittest discover -s tests
.venv\Scripts\python packaging\build.py
```

The third line downloads the texture scripts of VISE, which some tests need.

`build.py` leaves in `build/release` the installer, the portable version and `SHA256SUMS.txt`. The steps:

1. **PyInstaller** makes a folder with the `.exe` and what it needs. It is a folder and not a single file because it starts
   sooner, does not unpack itself in a temporary folder each time and causes fewer antivirus alarms.
2. The licences are added.
3. The program **checks itself** (`--self-check`): it opens every page in every language, starts a worker process and runs a
   script, without the Python it was built with.
4. **Inno Setup** makes the installer. The script downloads the pinned version, checks its hash and leaves it in
   `build/inno`; nothing is installed in Windows. `--no-installer` skips this step.

`packaging/try_installer.py` installs, updates and uninstalls the result, and checks that the library survives.
`packaging/screenshots.py` makes the pictures of the README, with garments drawn by code,
and `packaging/covers.py` its header and the picture for sharing (`docs/images/social-preview.png`, which is uploaded by hand in
the settings of the repository).

All dependencies are pinned. Two builds contain the same files, but the `.exe` and the installer are not identical bit by
bit.

## Publishing a version
1. Change `VERSION` in `cc4vi/__init__.py` and write what is new in `CHANGELOG.md`, under `## <version>`.
2. Commit, and push a tag with that version: `git tag v1.2.0`, `git push origin main v1.2.0`.
3. GitHub Actions tests, builds and leaves the release as a **draft**, with its files and notes. Read it and publish it.

The links of the README always lead to the latest version, so nothing else has to change. The release fails if the tag and
`VERSION` do not match.

## About this repository, for GitHub
**Description**: Convert The Sims 4 custom clothing into wearable GTA VI clothes for Jason and Lucia. Windows app with 3D
preview, fitting and one-click install.

**Topics**: `gta-6` `gta-vi` `sims-4` `the-sims-4` `custom-content` `modding` `mod-tools` `clothing` `3d` `converter`
`python` `pyside6` `windows`
