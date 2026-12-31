<p align="center"><img src="docs/images/header.png" alt="CC4VI Converter: Sims 4 custom clothing, ready to wear in GTA VI"></p>

<p align="center">Turn custom clothing for The Sims 4 into clothes Jason and Lucia can wear in GTA VI.</p>

<p align="center"><a href="../../releases/latest"><b>Download the latest version</b></a> · <a href="docs/usage.md">How to use it</a> · <a href="CHANGELOG.md">What is new</a></p>

![The library](docs/images/library.png)

CC4VI Converter is a Windows program. You give it `.package` files, it fits the clothes to the bodies of the game, and it
puts them in the usual wardrobe, in a section of their own called **Sims CC**. You do not need to know about 3D modelling.

## What it does
- **Imports files or whole folders** and sorts them: T-shirts, pants, jackets, dresses, skirts and shoes. What is not
  clothing is left out.
- **Fits each garment** to the real body of Jason or Lucia, in a few seconds.
- **Shows it in 3D**, with every colour, on the character.
- **Lets you correct it**: size, length, position and looseness, or brushes to move, smooth or erase cloth.
- **Tries other physiques**, with more or less weight and muscle.
- **Keeps the original colours** as options, and lets you group garments in collections.
- **Installs and removes the clothes** in your runner, copying your saves first.
- **Takes care of what it needs**: it downloads, checks, updates and repairs the tools it uses.
- Speaks **English and Spanish**.

| Settings | Collections |
|---|---|
| ![Settings](docs/images/settings.png) | ![Collections](docs/images/collections.png) |

The garments in the pictures were drawn for this page: they are nobody's custom content.

## What you need
- Windows 10 (version 1809 or later) or Windows 11, 64-bit.
- Your own copy of the game, version 1.0.2.1, and a runner to play it.
- About 1 GB of free space, and an Internet connection the first time.

## Installing it
1. Go to [Releases](../../releases/latest) and download **CC4VI.Converter.Setup.exe**.
2. Open it and follow the steps. It does not need administrator rights.
3. Open **CC4VI Converter** from the Start menu.

Windows may say that it does not know the publisher, because the program is not signed: choose *More info* and *Run
anyway* only if you downloaded it from this page. `SHA256SUMS.txt` lets you check the file.

If you would rather not install anything, download **CC4VI.Converter.Portable.zip**, unzip it whole and open
`CC4VI Converter.exe`. More in [Installing, updating and uninstalling](docs/installation.md).

## Using it
1. In **Settings**, choose your language, your game folder and your runner.
2. In **Components**, press **Install what is missing**.
3. In **Library**, import your `.package` files, choose a garment and press **Fit to body**. Tick the colours you want.
4. Close the game and, in **In game**, press **Install in the game**.
5. In the game, open the wardrobe of Jason or Lucia and look for **Sims CC** in each kind of clothing.

To update, press **Check for updates** in **Settings**. Do not save your game until you see that everything is right. The [guide](docs/usage.md) explains each step.

## Runners
The clothes are loaded by [VISE](https://github.com/letilav0/VISE), which works inside your runner.

| Runner | State |
|---|---|
| VODKA-Continued | **Verified in the game**, with VISE 1.2.1 |
| Vodka Reborn | A user reports that the clothes show up, with VISE 1.2.2. Choose its folder under *Other runner* |
| VODKA, Darner, LARP / LARPCity, Tequila | The program knows them, but nobody has confirmed the clothes in the game yet |
| Others | You can choose their folder by hand. Not verified |

If you try one, [tell us how it went](../../issues/new/choose).

## What has been seen in the game
| | Seen working | Not checked yet |
|---|---|---|
| Clothes | T-shirts, pants, jackets, boots, low shoes, dresses, skirts | Shorts, garments retouched by hand, taking the underwear off under one-pieces |
| Textures | The usual ones (RLE2) | LRLE, only tried with our own test images |

It does not convert hair, accessories, hats, make-up or tattoos, and it does not edit UVs.

## If something goes wrong
| Problem | What to do |
|---|---|
| A file ends in *Error*: a mesh is missing | It is a recolour: it only brings colours. Import the creator's original file too |
| The **Sims CC** section does not appear | Open **Components**: VISE has to say *Working* after opening the game once. Then see **In game** |
| A garment does not appear, or part of the body is missing | Do not save. Take it off, untick it and [report it](../../issues/new/choose) |
| Skin shows through the cloth | Turn up **Looseness** or **Size** in *Fit*, or use *Inflate* in *Retouch* |
| You want your own font for the titles | Put the `.ttf` or `.otf` files in a `fonts` folder inside your library (*Settings* → *Your library*) and start again |
| Parts of the character disappear, or skin goes through the cloth | Change **Body under it** in *Adjust* and install in the game again |
| The print looks blurry | Raise *Texture detail* in the game. With the graphics memory full, the game lowers it by itself |
| The antivirus complains | Programs packed like this one sometimes cause false alarms. Check the file against `SHA256SUMS.txt` |
| My library is empty after moving it | **Settings → Your library → Choose folder** |

## Respect the creators
Custom clothing belongs to those who made it, and many do not allow converting or sharing it. Keep what you convert for
yourself unless its creator says otherwise. The finished mods and the `reference` folder also hold parts of your game: do
not share them.

## Taking part
Reports, translations and code are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). To build the program yourself, see
[Building](docs/building.md); to know how it works inside, the [technical notes](docs/technical-notes.md).

## Thanks
- **cmarNYC** and the authors of [TS4SimRipper](https://github.com/CmarNYC-Tools/TS4SimRipper), and those of
  [blender-sims4-geom](https://github.com/blancodagoat/blender-sims4-geom), for documenting the formats of The Sims 4.
- [Modmee](https://github.com/Modmee/modmee-character-editor), whose converter fits the clothes to the bodies.
- [VISE](https://github.com/letilav0/VISE), which loads them in the game.
- [vicerpf](https://github.com/0x000NULL/vicerpf), which reads the files of the game.
- The creators of custom content.

## Licence
[GPL-3.0-or-later](LICENSE). See [the notices](THIRD-PARTY-NOTICES.md) for everything it builds on. This is a fan project,
not affiliated with Electronic Arts, Rockstar Games or Take-Two Interactive.
portwatch-verify-hvemsvfuzugd
