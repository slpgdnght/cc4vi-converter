"""Builds a VISE mod that puts fitted garments in the game's wardrobe, without F5.

Each garment is a new record in the clothing table: model, print and material. The colours of one
garment share the model. Nothing is written to the game folder or the runner's.

The fields without a name were identified by comparing the table with what Modmee 0.43.8 writes in
memory (garment_name.hpp) and with VI Shirt Studio 0.9.1 (thumbnails).
"""
import contextlib
import io
import importlib
import json
import pathlib
import re
import shutil
import struct
import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from itertools import repeat
from typing import NamedTuple

import numpy as np
from PIL import Image

from cc4vi import paths
from cc4vi.converter import fitting, glb, preview
from cc4vi.localization import Problem


class Script:
    """One of VISE's texture scripts. It is loaded on first use, because it may not be installed yet."""

    def __init__(self, name):
        self.name = name

    def __getattr__(self, field):
        if not (paths.TEXTURE_SCRIPTS / f"{self.name}.py").is_file():
            raise Problem("error.tool_missing", tool="@component.vise_scripts")
        if str(paths.TEXTURE_SCRIPTS) not in sys.path:
            sys.path.insert(0, str(paths.TEXTURE_SCRIPTS))
        return getattr(importlib.import_module(self.name), field)


dgtex, stream_texture, ttpf = Script("dgtex"), Script("stream_texture"), Script("ttpf")
VICERPF = paths.VICERPF
EXE = "game_scarlett_master.exe"
# Table: name VISE replaces it by, number inside its archive, and archive.
KITS = ("packs/base/data/character_kits_streamed", "f06b207fe115dd02", "packs.rpf")
THUMBS = ("data/dynamic_art/shop_swatches", "6ab81b1b19b674e2", "data.rpf")
# Lists of clothing textures and models: if the print or model of a garment has no row, the game
# does not dress it. The names come from VISE's tracer (`log_meta_paths`).
PICTURES = ("packs/base/compound_textures/character_textures_misc_ag", "3f22e3e5c26e8ada", "packs.rpf")
MODELS = ("packs/base/models/metapeds_t", "f91b309bb99827ae", "packs.rpf")
VEST = 0x27273D60373160DA  # model Modmee starts from: its row is the mould
PLAIN = 0x2E67967223889F9D  # plain texture of the game: its row is the mould
# Game record ours start from: Jason's "Tops" layer, same family as Modmee's (0x4336A5CF), but with
# every wardrobe style and no print or colour of its own.
DONOR = "0x3637FDD4"
# Where each kind of garment of each character goes: branch and list of the wardrobe, number of our section,
# record it starts from and game garments that give the slot. Identifiers taken from the tables of game 1.0.2.1.
PLACES = json.loads((paths.RESOURCES / "wardrobe/places.json").read_text("utf-8"))
# Relief and finish of the cloth: single-colour textures of the game. Those Modmee uses (0x3AB6C12CF7DC2514,
# 0x1AE6110BB539EA97) are the creases and dirt of a tank top. In "MA" red is metal, green roughness and alpha
# light: (0, 235, 0, 255) is matte cloth. Source: vicerpf (newped.rs, pedpicture.rs).
FLAT = 0x683D29B68D1EA44C
FINISH = {"MA": 0xD66E5A32E3C00E14, "Mb": 0x6BAE5CB272322C12}
CLOTH = "simscc_tela"  # the finish: a row joining "MA" and "Mb". Installed mods use this name: never change it
PAINTED = "0xFCEF23E3"  # palette that leaves the print's colours as they are
STATE = ("_0x41ACF8EB", "_0xEAD733FC", "_0xD689B17F", "_0x9D1000D8")  # model, print, relief, material
SECTION = "Sims CC"
SWATCH = 0x4CE70E1D  # thumbnail of the game used as mould
# Underwear is worn apart from the body: the layers of the game's bras and panties, each with every zone the game's
# own records hide of it. No game record hides these two and nothing else, so the mod adds its own ("bare").
UNDERWEAR = {"0x397A7C2F": "ff03f00180000000" + "0" * 48, "0x2904DB44": "ff0ff00180010000" + "0" * 48}
PEOPLE = {"jason": 0x072B3FF4, "lucia": 0xD058819F}


class Garment(NamedTuple):
    key: str          # internal name, for ever: the game keeps it in the save
    name: str
    job: pathlib.Path  # folder of fitting.fit
    layered: bool = False  # thumbnail as a print on cloth, instead of a full image
    # Name of the model. One starting with "cs_" takes the place of that cutscene model; any other
    # is a new model, which VISE registers from the `addon` folder.
    model: str = "simscc_model_full"
    sharp: bool = True     # print in BC7; otherwise BC1, which soils colour edges
    fields: tuple = ()     # record fields that differ from the usual (for tests)
    donor: str = ""        # game record it starts from, if not that of its place
    who: str = "jason"
    place: str = "tops"    # key of PLACES
    entry: pathlib.Path | None = None    # garment saved by fitting.save, which gives the model
    picture: pathlib.Path | None = None  # print already laid out; otherwise that of the fit
    # What the game hides under it: "" as with the usual record, "all" next to nothing of the body, "bare" the same
    # and the underwear too, "hips" only the hips and thighs, as under shorts.
    under: str = ""

    @property
    def item(self):
        return dgtex.joaat(f"sims_cc_{self.key}_{self.who}")

    @property
    def base(self):
        return self.donor or PLACES[self.who][self.place]["base"]


def vicerpf(game, *arguments):
    done = subprocess.run([str(VICERPF), "--exe", str(game / EXE), *map(str, arguments)],
                          capture_output=True, stdin=subprocess.DEVNULL, timeout=300, env=paths.VICERPF_ENV,
                          creationflags=subprocess.CREATE_NO_WINDOW)
    if done.returncode:
        raise Problem("error.vicerpf", said=done.stderr.decode("utf-8", "replace").strip()[-300:])
    return done.stdout


def stored(key):
    return struct.pack("<Q", key).hex()


def swap(text, field, value, every=False):
    changed, count = re.subn(rf"(<{field}(?: [^>]*)?>)[^<]*(</{field}>)", rf"\g<1>{value}\g<2>", text)
    if count != 1 and not (every and count):
        raise Problem("error.unexpected", what=f"game record, field {field}")
    return changed


# A state of a record (whole, left foot only...) that changes model and print. For footwear and skirts the
# record inherits its states from another; if it brings its own, the game uses those, as with T-shirts.
OWN_STATE = """
            <Item type="_0x37E52277">
              <_0x3EADDCD7>{}</_0x3EADDCD7>
              <_0x46D26D93>0</_0x46D26D93>
              <_0xE7CB9E1B type="_0x147FDAB5">
                <_0x41ACF8EB hex="1">0000000000000000</_0x41ACF8EB>
                <_0xEAD733FC hex="1">0000000000000000</_0xEAD733FC>
                <_0xD689B17F hex="1">0000000000000000</_0xD689B17F>
                <_0x9D1000D8 hex="1">0000000000000000</_0x9D1000D8>
                <_0xB70A22C1 n="0" />
              </_0xE7CB9E1B>
              <_0x1D52BC91>0x00000000</_0x1D52BC91>
              <_0x83698D93 n="0" />
              <_0x35FF19D7 n="0" />
              <_0x3B7601DE n="0" />
              <_0x7E43B9A9 n="0" />
              <_0x12F85293 n="0" />
            </Item>"""


def family(table, ident):
    """A record and those it inherits from, nearest first."""
    out, seen = [], set()
    while ident != "0x00000000" and ident not in seen:
        seen.add(ident)
        start, end = record(table, f"\n{' ' * 10}<_0x65121749>{ident}<", " " * 8)
        out.append(table[start:end])
        ident = re.search(r"<_0x080EEC39>(0x\w+)<", out[-1])[1]
    return out


def parent_for(garment):
    """The game record that gives the hidden zones the garment asks for, or None to keep its own."""
    places = PLACES[garment.who]
    if garment.under in ("all", "bare"):
        found = places[garment.place].get("open")
        return f"0x{bare_ident(found, 0):08X}" if found and garment.under == "bare" else found
    if garment.under == "hips" and garment.place == "pants":
        return places["shorts"]["base"]
    return None


def bare_ident(source, step):
    """The item number of the mod's copy of a game record that also hides the underwear."""
    return int.from_bytes(dgtex.mm3_64(f"cc4vi_bare_{source}_{step}").to_bytes(8, "little")[:4], "little")


def add_bare(table, parent):
    """Adds copies of the "open" record of a game garment and of the one it inherits from, the latter hiding the
    underwear. The game's own records stay as they are.
    """
    start, end = record(table, f"\n{' ' * 10}<_0x65121749>{parent}<", " " * 8)
    root = re.search(r"<_0x080EEC39>(0x\w+)<", table[start:end])[1]
    root_start, root_end = record(table, f"\n{' ' * 10}<_0x65121749>{root}<", " " * 8)
    hidden, found = re.subn(r'(<_0x35FF19D7 n=)"\d+">.*?(</_0x35FF19D7>)', lambda m: (
        f'{m[1]}"{len(UNDERWEAR)}">' + "".join(
            f'\n<Item type="_0x00000102">\n<_0x6098A50E>{layer}</_0x6098A50E>\n'
            f'<_0x063FA3F2 hex="1">{zones}</_0x063FA3F2>\n</Item>' for layer, zones in UNDERWEAR.items())
        + f"\n{m[2]}"), table[root_start:root_end], flags=re.S)
    if not found:
        raise Problem("error.unexpected", what="underwear record")
    for text, at, fields in ((hidden, root_end, (("_0x65121749", f"0x{bare_ident(parent, 1):08X}"),)),
                             (table[start:end], end, (("_0x65121749", f"0x{bare_ident(parent, 0):08X}"),
                                                      ("_0x080EEC39", f"0x{bare_ident(parent, 1):08X}")))):
        for field, value in fields:
            text = swap(text, field, value)
        table = append_record(table, at, ["\n" + text.replace("<Item ", '<Item new="1" ', 1)])
        if at == root_end and root_end < start:  # the first copy moved the other record
            start, end = record(table, f"\n{' ' * 10}<_0x65121749>{parent}<", " " * 8)
    return table


def append_record(table, at, new):
    """Puts records after the one ending at `at`: each counts in the list it goes in."""
    size = re.compile(r'n="(\d+)"').search(table, table.rfind("<_0x593BC9C3 n=", 0, at))
    return table[:size.start(1)] + str(int(size[1]) + len(new)) + table[size.end(1):at] + "".join(new) + table[at:]


def open_record(table, usual, parent):
    """The usual record, inheriting the hidden zones from another game garment.

    The hidden zones come from the records above and can only be added to, never removed. Only the parent changes:
    vicerpf accepts a new record only if it has the shape of one that exists. Also returns the states that the new
    parent has and the record lacks, which would otherwise show the parent's model.
    """
    above = family(table, parent)
    have = set(re.findall(r"<_0x3EADDCD7>(\w+)<", usual))
    missing = [state for state in dict.fromkeys(x for text in above for x in re.findall(r"<_0x3EADDCD7>(\w+)<", text))
               if state not in have]
    return swap(usual, "_0x080EEC39", parent), missing


def kit_record(donor, garment, picture, relief, states=None):
    text = donor.replace("<Item ", '<Item new="1" ', 1)
    if states is None:
        states = [] if garment.donor else PLACES[garment.who][garment.place].get("states", [])
    elif states:
        end = "\n          </_0xEBACF18C>"
        if text.count(end) != 1:
            raise Problem("error.unexpected", what=f"open record of {garment.place}")
        have = len(re.findall(r"<_0x3EADDCD7>", text))
        text = swap_count(text, have + len(states)).replace(end, "".join(map(OWN_STATE.format, states)) + end)
        states = []
    if states:
        empty = '<_0xEBACF18C n="0" />'
        if text.count(empty) != 1:
            raise Problem("error.unexpected", what=f"base record of {garment.place}")
        text = text.replace(empty, f'<_0xEBACF18C n="{len(states)}">{"".join(map(OWN_STATE.format, states))}\n'
                                   "          </_0xEBACF18C>")
    for field, value in (
            ("_0x65121749", f"0x{garment.item:08X}"),
            ("_0x41ACF8EB", stored(dgtex.mm3_64(garment.model))), ("_0xEAD733FC", stored(picture)),
            ("_0xD689B17F", stored(relief)), ("_0x9D1000D8", stored(dgtex.mm3_64(CLOTH))),
            ("_0x5ECF9331", PAINTED), ("_0xC4D75D79", 0), ("_0xF4FB3DEC", 0),
            ("_0xAB5D2A85", 0), ("_0xE13EBAF8", "0x00000000"), *garment.fields):
        text = swap(text, field, value, every=field in STATE)  # the same in every variant
    return text


def swap_count(text, count):
    changed, found = re.subn(r'<_0xEBACF18C n="\d+">', f'<_0xEBACF18C n="{count}">', text)
    if found != 1:
        raise Problem("error.unexpected", what="list of states")
    return changed


def thumb_record(template, garment, picture):
    text = re.sub(r'<Item key="0x\w+"', f'<Item new="1" key="0x{garment.item:08X}"', template, count=1)
    if garment.layered:  # as VI Shirt Studio: cloth of the template with the print on top
        old = re.search(r"<_0x13E0DF5E[^>]*>(\w+)<", text)[1]
        keys, flags = old[:64] + stored(picture), "c0000000"
    else:
        keys, flags = stored(picture) + "0" * 64, "08000000"
    text = swap(swap(text, "_0x13E0DF5E", keys), "_0xFB8C84AF", flags)
    start = text.index("<_0x6F32EE3D")
    count = iter(range(99))
    keep = 4 if garment.layered else 0
    return text[:start] + re.sub(r"<Item>(\d+)</Item>",
                                 lambda m: m[0] if next(count) < keep else "<Item>0</Item>", text[start:])


def record(table, mark, indent):
    at = table.index(mark)
    if table.find(mark, at + 1) >= 0:
        raise Problem("error.unexpected", what=f"repeated record {mark.strip()}")
    start = table.rfind(f"\n{indent}<Item ", 0, at + len(mark)) + 1
    end = f"\n{indent}</Item>"
    return start, table.index(end, at) + len(end)


def add_kits(table, garments, pictures, relief):
    for who, place in dict.fromkeys((g.who, g.place) for g in garments if g.under == "bare" and not g.donor):
        found = PLACES[who][place].get("open")
        if found:
            table = add_bare(table, found)
    for base in dict.fromkeys(g.base for g in garments):
        start, end = record(table, f"\n{' ' * 10}<_0x65121749>{base}<", " " * 8)
        new = []
        for garment, picture in zip(garments, pictures):
            if garment.base != base:
                continue
            parent = None if garment.donor else parent_for(garment)
            donor, states = open_record(table, table[start:end], parent) if parent else (table[start:end], None)
            new.append("\n" + kit_record(donor, garment, picture, relief, states))
        table = append_record(table, end, new)
    return table


def add_thumbs(table, garments, pictures):
    start, end = record(table, f'<Item key="0x{SWATCH:08X}"', " " * 4)
    return table[:end] + "".join("\n" + thumb_record(table[start:end], g, p)
                                 for g, p in zip(garments, pictures)) + table[end:]


def add_pictures(table, pictures, finish=None):
    """One row per texture. `finish` are the maps of the CLOTH finish, {"MA": key, "Mb": key}."""
    start, end = record(table, f'<Item key="0x{PLAIN:016X}"', " " * 4)
    row = table[start:end]
    if row.count('n="0"') != 3 or stored(PLAIN) not in row:
        raise Problem("error.unexpected", what="texture row")

    def new(key):
        return ("\n" + row.replace("<Item ", '<Item new="1" ', 1).replace(f"{PLAIN:016X}", f"{key:016X}")
                .replace(stored(PLAIN), stored(key)))

    table = table[:end] + "".join(map(new, pictures)) + table[end:]
    if finish:
        # vicerpf only adds a row right after another of the same shape: the one being copied.
        molds = re.finditer(r'\n    <Item key="0x(\w+)">\s*<value [^>]*>\s*<_0xE6657B17 n="0" />\s*<guid [^>]*>\w+</guid>'
                            r'\s*<_0x4473CC53 n="0" />\s*<_0x53760AF2 n="2">.*?\n    </Item>', table, re.S)
        mold = next((m for m in molds if re.findall(r"<_0x6098A50E>(\w+)<", m[0]) == list(finish)), None)
        if not mold:
            raise Problem("error.unexpected", what="finish row")
        key = dgtex.mm3_64(CLOTH)
        cloth = swap(mold[0].replace("<Item ", '<Item new="1" ', 1).replace(mold[1], f"{key:016X}"), "guid", stored(key))
        maps = iter(finish.values())
        cloth = re.sub(r'(<_0x063FA3F2 hex="1">)\w+', lambda m: m[1] + stored(next(maps)), cloth)
        table = table[:mold.end()] + cloth + table[mold.end():]
    return table


def add_models(table, names):
    start, end = record(table, f'<Item key="0x{VEST:016X}"', " " * 4)
    new = ""
    for name in names:
        row = table[start:end].replace("<Item ", '<Item new="1" ', 1).replace(
            f"{VEST:016X}", f"{dgtex.mm3_64(name):016X}")
        for field, level in (("guid", ""), ("_0xCB61A7E1", "+lo"), ("_0x20BFFBA8", "+hi")):
            row = swap(row, field, stored(dgtex.mm3_64(name + level)))
        new += "\n" + row
    return table[:end] + new + table[end:]


def contents(table):
    """What a table says. Those that go by key are compared sorted: vicerpf reorders them."""
    table = re.sub(r"<!--.*?-->", "", table, flags=re.S).replace(' new="1"', "")
    head, *parts = re.split(r'(?=\n    <Item key=")', table)
    rows, rest = [], [head]
    for part in parts:  # what follows the last row is not part of it, whichever row is last
        row, close, tail = part.partition("\n    </Item>")
        rows.append(row + close)
        rest.append(tail)
    return [re.sub(r"\s+", " ", x).strip() for x in (*sorted(rows), "".join(rest))]


def edit_table(game, table, base, work, change, items):
    """The table with the new records. Starts from that of `base` if that mod brings one."""
    name, number, archive = table
    shutil.rmtree(work, ignore_errors=True)
    (work / "game").mkdir(parents=True)
    loose = work / f"{number}.zmt"
    mine = base / "overrides/platform" / f"{name}.zmt" if base else None
    loose.write_bytes(mine.read_bytes() if mine and mine.is_file()
                      else vicerpf(game, "cat", f"{game / archive}/{number}.zmt"))
    small = work / "game/table.rpf"
    vicerpf(game, "add", game / "appdata0.rpf", name + ".zmt", loose, "-o", small)

    def text(source, target):
        vicerpf(game, "convert", f"{source}/{number}.zmt", "-o", target)
        file, = target.rglob("*.xml")
        return file.read_text("utf-8")

    before = text(small, work / "before")
    if any(f"0x{i:08X}" in before for i in items):
        raise Problem("error.item_taken")
    edited = work / "mod/table.rpf" / f"{number}.zmt.xml"
    edited.parent.mkdir(parents=True)
    after = change(before)
    edited.write_text(after, encoding="utf-8", newline="\n")
    vicerpf(game, "mod", "pack", work / "game", work / "mod", "-o", work / "ready")
    packed = work / "ready/table.rpf"
    # It is opened again: it must hold what was asked, and nothing else may have changed.
    if contents(text(packed, work / "after")) != contents(after):
        raise Problem("error.unexpected", what=f"table {name} after editing")
    return vicerpf(game, "cat", f"{packed}/{number}.zmt")


def texture(pool, name, image, target, form, mips, mode=0):
    """A new .dgtex with the format of a texture of the game. Returns its key."""
    directory = ttpf.read_pool_directory(pool)
    for mold, line in zip(directory["keys"], directory["records"]):
        facts = ttpf.descriptor_fields(line)
        if (facts["format"], facts["width"], facts["height"], facts["mips"], facts["mode"]) == (
                form, *image.size, mips, mode):
            break
    else:
        raise Problem("error.unexpected", what=f"no texture mould in {pool.name}")
    source = target.with_suffix(".png")
    image.save(source)
    with contextlib.redirect_stdout(io.StringIO()):
        stream_texture.main(["add", "--pool", str(pool), "--name", name, "--template",
                             f"0x{mold:016X}", "--png", str(source), "--out", str(target)])
    source.unlink()
    written = dgtex.read_dgtex(target)
    if written["action"] != dgtex.ADD or written["key"] in directory["index_of"]:
        raise Problem("error.unexpected", what="new texture")
    return written["key"]


def print_image(garment):
    """The print without Modmee's compression, which only fills the gaps between pieces."""
    if garment.picture:
        return Image.open(garment.picture).convert("RGB")
    job = garment.job
    packed = fitting.read_picture((job / "picture.ttpf").read_bytes()).convert("RGB")
    source = glb.picture((job / "print/garment.glb").read_bytes()).convert("RGB")
    if source.size != packed.size:
        return packed
    side = source.width // 8
    gap = np.abs(np.subtract(*(np.asarray(i.resize((side, side), Image.BOX), int) for i in (source, packed)))).max(2)
    same = Image.fromarray(np.uint8(gap < 24) * 255).resize(source.size, Image.NEAREST)
    return Image.composite(source, packed, same)


def thumbnail(garment):
    fitted = fitting.read_fit((garment.job / "fit.mgf").read_bytes())
    picture = print_image(garment)
    view = preview.render(fitted.position, fitted.normal, fitted.uv, fitted.faces, picture, 1400, None)
    front = view.convert("RGB").crop((0, 0, view.width // 2, view.height))
    pixels = np.asarray(front, int)
    drawn = np.abs(pixels - pixels[2, 2]).max(2) > 6
    rows, columns = np.flatnonzero(drawn.any(1)), np.flatnonzero(drawn.any(0))
    box = columns[0], rows[0], columns[-1] + 1, rows[-1] + 1
    side = round(max(box[2] - box[0], box[3] - box[1]) * 1.08)
    out = Image.new("RGB", (side, side), front.getpixel((2, 2)))
    part = front.crop(box)
    out.paste(part, ((side - part.width) // 2, (side - part.height) // 2))
    return out.resize((1024, 1024), Image.LANCZOS)


# Per-point mesh data that affects the cloth: channel -> (what Modmee writes, what the game's cloth has).
# Modmee writes those of its imported characters. Channel 1 seems to be wear: with another value the clothes
# show light patches (tested in game by vicerpf, pedwrite.rs; it is the usual value in the game's clothing).
POINTS = {1: (b"\x5b\x5b\x10\xff", b"\x1a\x02\x18\xff"), 12: (b"\x10\x10\x10\xc8", bytes(4)),
          13: (b"\x7e\0\0\0", bytes(4)), 4: (b"\x63\x16\x5f\x16", b"\0\x20\0\0"),
          15: (b"\xa7\x1d\xb6\x16", b"\0\x20\0\0")}
# Channel 17, not understood. Modmee copies pieces of the vest, which make patches on another garment. This is the
# neutral value the game's clothing has where it says nothing. format: value
NEUTRAL = {0x84: bytes(2) + b"\x80" * 14, 0x4B: bytes(2) + b"\x80" * 6}


# Textures the mesh names: slot -> (those it may bring, the one we set). The new ones are single-colour textures of
# the game. In our kind of mesh (ped_standard) red is metal and green roughness: 0 and 235 is matte cloth. The
# record has the same ones (FINISH, FLAT), because it is not clear which of the two wins.
# Source: vicerpf (pedpicture.rs, newped.rs) and 55 meshes of the game (cloth: 0, 242).
MATTE = {"finish": ((0x3302A5FFC84D04BA, 0xF15BEF3D0443D937), FINISH["MA"]),
         "weave": ((0x3C69E0F6AF840677, 0xC5E70C76E5E61A03), FINISH["Mb"]),
         "relief": ((0x650A0A1EDE16DF18,), FLAT)}


def matte(data):
    """Replaces in a .zdd the gloss textures of another garment by those of matte cloth (MATTE)."""
    for name, (old, new) in MATTE.items():
        found = [struct.pack("<Q", key) for key in old if struct.pack("<Q", key) in data]
        if len(found) != 1 or data.count(found[0]) != 1:
            raise Problem("error.unexpected", what=f"{name} texture in the model")
        at = data.index(found[0])
        data[at:at + 8] = struct.pack("<Q", new)


def cloth_points(data):
    """Writes on each point the values of cloth (POINTS). `data` is a .zdd, changed in place.

    The format of the point block is that of gs_drawable.hpp of Modmee 0.43.8.
    """
    graphics = 16 + (struct.unpack_from("<I", data, 8)[0] & 0x7FFFFFF0)
    blocks = 0
    for start in range(graphics, len(data) - 0x80, 16):
        if struct.unpack_from("<I", data, start)[0] != 0x4042:
            continue
        words = struct.unpack_from("<23I", data, start)
        slots = {slot: (word >> 8) * 2 for slot, word in enumerate(words) if word}
        offsets = [offset for offset in slots.values() if offset > 0x80]
        if not offsets or not POINTS.keys() <= slots.keys():
            continue
        count = (min(offsets) - 0x80) // 8
        for slot, (old, new) in POINTS.items():
            at = start + slots[slot]
            if data[at:at + 4 * count] != old * count:
                raise Problem("error.unexpected", what=f"cloth data in the model (channel {slot})")
            data[at:at + 4 * count] = new * count
        neutral = NEUTRAL.get(words[17] & 0xFF)
        if not neutral:
            raise Problem("error.unexpected", what="cloth data in the model (channel 17)")
        at = start + slots[17]
        data[at:at + len(neutral) * count] = neutral * count
        blocks += 1
    if not blocks:
        raise Problem("error.unexpected", what="model points")


def models(entry, target, model):
    """The three levels of the model saved by fitting.save, under the name `model`."""
    folder, = {p.parent for p in entry.glob("additem-*/picture.ttpf")}
    if not model.startswith("cs_"):
        target /= "addon"
    target.mkdir(parents=True, exist_ok=True)
    for name, facts in json.loads((folder / "manifest.txt").read_text("utf-8")).items():
        stem, _, level = name.partition("+")
        data = bytearray((folder / f"{name}.zdd").read_bytes())
        at = facts["joaat_at"]
        if struct.unpack_from("<I", data, at)[0] != dgtex.joaat(stem):
            raise Problem("error.unexpected", what=f"internal name of {name}")
        struct.pack_into("<I", data, at, dgtex.joaat(model))
        cloth_points(data)
        matte(data)
        (target / (model + (f"+{level}" if level else "") + ".zdd")).write_bytes(data)


def script(garments):
    places = list(dict.fromkeys((g.place, g.who) for g in garments))
    rows = "\n".join(f"    {{ item = 0x{g.item:08X}, name = {json.dumps(g.name, ensure_ascii=False)}, "
                     f"place = {places.index((g.place, g.who)) + 1} }}," for g in garments)
    lines = []
    for place, who in places:
        data = PLACES[who][place]
        lines.append(f"    {{ who = 0x{PEOPLE[who]:08X}, section = {data['section']}, "
                     f"branch = {data['branch']}, list = {data['list']},\n"
                     f"      templates = {{ {', '.join(data['templates'])} }} }},")
    text = (paths.RESOURCES / "wardrobe/script.luau").read_text("utf-8")
    for mark, value in {"--GARMENTS--": rows, "--PLACES--": "\n".join(lines), "--TITLE--": SECTION}.items():
        if text.count(mark) != 1:
            raise Problem("error.unexpected", what=f"script template without {mark}")
        text = text.replace(mark, value)
    return text


def pictures(garment, pools, folder):
    """The print and the thumbnail of a garment. Returns their keys."""
    name = f"simscc_{garment.key}"
    store, form = ("decorations_2_3", 99) if garment.sharp else ("ttdb_peds_0_3", 72)
    return (texture(pools / f"{store}.ttpf", name, print_image(garment), folder / f"{garment.key}.dgtex", form, 10),
            texture(pools / "decorations_2_3.ttpf", name + "_mini", thumbnail(garment),
                    folder / f"{garment.key}_mini.dgtex", 99, 9))


def build(garments, entry, game, target, work, base=None, version="0.1.0", report=lambda done, total: None):
    """Creates the mod folder in `target`. `entry` gives the model of the garments that do not bring their own."""
    if target.exists():
        raise Problem("error.unexpected", what=f"{target} already exists")
    shapes = {}
    for garment in garments:
        if garment.place not in PLACES[garment.who]:
            raise Problem("error.no_section", who=garment.who.title(), place=f"@place.{garment.place}")
        fitted = fitting.read_fit((garment.job / "fit.mgf").read_bytes())
        first = shapes.setdefault(garment.model, fitted)
        if any(a.shape != b.shape or not np.array_equal(a, b)
               for a, b in zip((fitted.position, fitted.uv, fitted.faces), (first.position, first.uv, first.faces))):
            raise Problem("error.unexpected", what="colours that do not share a model")
    if len({g.item for g in garments}) != len(garments):
        raise Problem("error.item_taken")
    package = work / "package"
    shutil.rmtree(package, ignore_errors=True)
    for model, garment in {g.model: g for g in garments}.items():
        models(garment.entry or entry, package / "stream", model)
    folder = package / "textures"
    folder.mkdir()
    pools = game / "data/ttdb/peds"
    keys = []
    with ProcessPoolExecutor(min(4, len(garments))) as pool:  # each process takes a few hundred MB
        for done, pair in enumerate(pool.map(pictures, garments, repeat(pools), repeat(folder)), 1):
            keys.append(pair)
            report(done, len(garments))
    items = [g.item for g in garments]
    new_models = [m for m in dict.fromkeys(g.model for g in garments) if not m.startswith("cs_")]
    with ThreadPoolExecutor(4) as pool:
        tables = list(pool.map(lambda x: (x[0], edit_table(game, x[0], base, work / x[0][1], x[1], items)), (
            (KITS, lambda t: add_kits(t, garments, [k[0] for k in keys], FLAT)),
            (THUMBS, lambda t: add_thumbs(t, garments, [k[1] for k in keys])),
            (PICTURES, lambda t: add_pictures(t, [k[0] for k in keys], FINISH)),
            (MODELS, lambda t: add_models(t, new_models)))))
    for (name, *_), data in tables:
        file = package / "overrides/platform" / f"{name}.zmt"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
    (package / "scripts").mkdir()
    (package / "scripts/main.luau").write_text(script(garments), encoding="utf-8", newline="\n")
    (package / "vise.mod.json").write_text(json.dumps({
        "schema": "vise.mod.v1", "id": target.name, "name": SECTION, "version": version,
        "entry": "scripts/main.luau", "load_order": 0}, indent=2) + "\n", encoding="utf-8", newline="\n")
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(package), str(target))
    return keys
