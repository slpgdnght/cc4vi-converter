# Installing, updating and uninstalling

## Installer
`CC4VI.Converter.Setup.exe` lets you choose the folder and add a shortcut to the desktop. By default it installs only for
your user, without administrator rights; the first window also offers installing for everyone.

**Updating**: close the program and open the installer of the new version. It replaces the program and nothing else.

**Uninstalling**: from *Apps* in the Windows settings. It asks whether you also want to delete your library, and keeps it
unless you say yes. The clothes already in the game stay there: to take them out, use **Remove from the game** first.

## Portable version
Unzip `CC4VI.Converter.Portable.zip` in a folder of yours, not in *Program Files*. Your library is kept in the `data`
folder next to the program. To update, replace everything except `data`.

## Your library
Your garments, settings, tools and backups are kept apart from the program:

| Version | Where |
|---|---|
| Installed | `%LOCALAPPDATA%\CC4VI Converter\data` |
| Portable | `data`, next to the program |

**Settings → Your library** opens it. In the installed version you can also choose another folder there, for example on a
bigger drive. The program never moves or deletes the previous one: to take your garments along, close the program, copy the
folder and then choose the copy. `CC4VI Converter.exe --data "D:\My library"` uses a folder just for that time.

| Folder | Contents |
|---|---|
| `library` | Your garments, fits, retouching and notes |
| `tools` | The external tools, downloaded from their official pages |
| `reference` | Files taken from your game. **Do not share them** |
| `output` | The last mod created. **Do not share it** |
| `install` | What was installed in your runner, and the copies of your saves |

`.package` files are read from wherever they are. If you delete one, its garment can no longer be fitted again.
