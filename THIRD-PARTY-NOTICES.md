# Third-party notices

CC4VI Converter is free software under the GNU General Public License, version 3 or later (see `LICENSE`).

## Code this program derives from
| Project | Authors | Licence | Used for |
|---|---|---|---|
| [TS4SimRipper](https://github.com/CmarNYC-Tools/TS4SimRipper) | cmarNYC, tau534 | GPL-3.0 | Layout of CAS parts, meshes and textures of The Sims 4 (`casp.py`, `geom.py`, `textures.py`), and catalogue tags from TS4CASTools (`naming.py`) |
| [blender-sims4-geom](https://github.com/blancodagoat/blender-sims4-geom) | SmugTomato, blancodagoat | GPL-3.0 | Layout of the GEOM mesh (`geom.py`) |

They are the reason why this program is GPL-3.0.

## Included in the .exe and the installer
The full texts are in the `licenses` folder of the installed program.

| Component | Licence |
|---|---|
| [Python](https://www.python.org) | PSF License |
| [Qt 6 and PySide6](https://www.qt.io/qt-for-python) | LGPL-3.0. They are separate, replaceable files in `_internal/PySide6` and are not modified. Source: https://download.qt.io/official_releases/QtForPython/ |
| [NumPy](https://numpy.org) | BSD-3-Clause, and those of the libraries it carries |
| [Pillow](https://python-pillow.org) | MIT-CMU |
| [PyInstaller](https://pyinstaller.org) (start-up code) | GPL-2.0 with an exception that allows any licence for the programs it packs |

The installer is made with [Inno Setup](https://jrsoftware.org/isinfo.php).

## Downloaded by the user from their official sources
They are **not** part of this repository or of its releases. The program checks their published hashes.

| Component | Licence |
|---|---|
| [Modmee Character Editor](https://github.com/Modmee/modmee-character-editor) 0.43.8, its garment converter | See its repository |
| [vicerpf](https://github.com/0x000NULL/vicerpf) 0.17.0 | MIT |
| [VISE](https://github.com/letilav0/VISE) 1.2.1 and its texture scripts | MIT |

## Names and content of others
The Sims is a trademark of Electronic Arts. Grand Theft Auto is a trademark of Take-Two Interactive. This project is not
affiliated with or endorsed by them, or by the authors of the tools above. It includes no models, textures or programs of
either game; `cc4vi/resources/wardrobe/places.json` only lists the identifiers of the wardrobe slots clothes are added to.
Custom content belongs to its creators.
