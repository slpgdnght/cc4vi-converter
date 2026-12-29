import pathlib
import re
import struct
import sys
import unittest


sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from cc4vi import paths  # noqa: E402
from cc4vi.converter import wardrobe  # noqa: E402
from cc4vi.converter.wardrobe import dgtex  # noqa: E402

FIELDS = "".join(f"\n          <{f}>0</{f}>" for f in (
    "_0x5ECF9331", "_0xC4D75D79", "_0xF4FB3DEC", "_0xAB5D2A85", "_0xE13EBAF8"))
KITS = f"""<r>
    <Item type="a">
      <_0x593BC9C3 n="1">
        <Item type="_0xF795E8BA">
          <_0x65121749>{wardrobe.DONOR}</_0x65121749>
                <_0x41ACF8EB hex="1">00</_0x41ACF8EB>
                <_0xEAD733FC hex="1">00</_0xEAD733FC>
                <_0xD689B17F hex="1">00</_0xD689B17F>
                <_0x9D1000D8 hex="1">00</_0x9D1000D8>{FIELDS}
        </Item>
      </_0x593BC9C3>
    </Item>
    <Item type="b">
              <_0x65121749>{wardrobe.DONOR}</_0x65121749>
    </Item>
</r>"""


@unittest.skipUnless((paths.TEXTURE_SCRIPTS / "dgtex.py").is_file(), "the texture scripts of VISE are missing")
class Wardrobe(unittest.TestCase):
    garments = [wardrobe.Garment("one", 'Tee "One"', None), wardrobe.Garment("two", "Tee Two", None)]

    def test_kits_added_next_to_donor_only(self):
        out = wardrobe.add_kits(KITS, self.garments, [1, 2], 3)
        self.assertIn('<_0x593BC9C3 n="3">', out)
        self.assertEqual(out.count('<Item new="1"'), 2)
        for garment, picture in zip(self.garments, (1, 2)):
            self.assertIn(f"<_0x65121749>0x{garment.item:08X}<", out)
            self.assertIn(wardrobe.stored(picture), out)
        self.assertEqual(out.count(f"<_0x65121749>{wardrobe.DONOR}<"), 2)

    def test_picture_rows_copy_the_plain_one(self):
        plain = wardrobe.PLAIN
        row = (f'\n    <Item key="0x{plain:016X}">\n      <a n="0" /><b n="0" /><c n="0" />'
               f'<guid hex="1">{wardrobe.stored(plain)}</guid>\n    </Item>')
        out = wardrobe.add_pictures(f"<r>{row}\n</r>", [0xABC])
        self.assertIn(row, out)
        self.assertIn('<Item new="1" key="0x0000000000000ABC">', out)
        self.assertEqual(out.count(wardrobe.stored(0xABC)), 1)
        maps = "".join(f'<Item type="c"><_0x6098A50E>{n}</_0x6098A50E><_0x063FA3F2 hex="1">00</_0x063FA3F2></Item>'
                       for n in ("MA", "Mb"))
        stock = ('\n    <Item key="0x00000000000000AA">\n<value type="v"><_0xE6657B17 n="0" /><guid hex="1">00</guid>'
                 f'<_0x4473CC53 n="0" /><_0x53760AF2 n="2">{maps}</_0x53760AF2></value>\n    </Item>')
        cloth = wardrobe.add_pictures(f"<r>{stock}{row}\n</r>", [], {"MA": 5, "Mb": 6})
        self.assertIn(stock, cloth)
        self.assertIn(f'key="0x{dgtex.mm3_64(wardrobe.CLOTH):016X}"', cloth)
        self.assertRegex(cloth, rf'n="2">.*MA<.*{wardrobe.stored(5)}.*Mb<.*{wardrobe.stored(6)}')
        with self.assertRaises(ValueError):  # a row with variants is no use as a mould
            wardrobe.add_pictures(f"<r>{row}\n</r>".replace('<a n="0" />', '<a n="1" />'), [0xABC])

    def test_model_row_names_every_level(self):
        row = (f'\n    <Item key="0x{wardrobe.VEST:016X}">\n      <guid hex="1">00</guid>'
               '<_0xCB61A7E1 hex="1">00</_0xCB61A7E1><_0x20BFFBA8 hex="1">00</_0x20BFFBA8>\n    </Item>')
        out = wardrobe.add_models(f"<r>{row}\n</r>", ["tee_full"])
        self.assertIn(row, out)
        for level, field in (("", "guid"), ("+lo", "_0xCB61A7E1"), ("+hi", "_0x20BFFBA8")):
            key = wardrobe.stored(dgtex.mm3_64("tee_full" + level))
            self.assertIn(f'<{field} hex="1">{key}<', out)
        # The levels, checked against a row of the game (metapeds, cs_danny).
        host = "cs_danny_shirtcasual_mr1_000_regular_h_oc_tu_short_full"
        self.assertEqual(wardrobe.stored(dgtex.mm3_64(host + "+lo")), "6d0dc817fbc0f07a")
        self.assertEqual(wardrobe.stored(dgtex.mm3_64(host + "+hi")), "ec4f51f08cebef7d")

    def test_contents_ignores_order_but_not_values(self):
        one, two = '\n    <Item key="1">\n    </Item>', '\n    <Item key="2">\n    </Item>'
        self.assertEqual(wardrobe.contents(f"<r>{one}{two}\n</r>"), wardrobe.contents(f"<r>{two}{one}\n</r>"))
        self.assertNotEqual(wardrobe.contents(f"<r>{one}{two}\n</r>"), wardrobe.contents(f"<r>{one}\n</r>"))
        tail = "\n  <b>\n    <Item>\n    </Item>\n  </b></r>"  # another list after it: not part of the last row
        self.assertEqual(wardrobe.contents(f"<r>{one}{two}{tail}"), wardrobe.contents(f"<r>{two}{one}{tail}"))

    def test_every_place_has_its_record_and_section(self):
        both = [wardrobe.Garment(f"{who}_{place}", place, None, who=who, place=place)
                for who, places in wardrobe.PLACES.items() for place in places]
        self.assertEqual(len({g.item for g in both}), len(both))
        text = wardrobe.script(both)
        for garment in both:
            data = wardrobe.PLACES[garment.who][garment.place]
            self.assertRegex(garment.base, r"^0x[0-9A-F]{8}$")
            self.assertTrue(data["templates"])
            self.assertIn(f"who = 0x{wardrobe.PEOPLE[garment.who]:08X}", text)
            self.assertIn(f"branch = {data['branch']}", text)
        # Each base in its own list: both counts have to go up.
        kits = KITS.replace("</r>", KITS.split("<r>")[1].replace(wardrobe.DONOR, "0x00000AAA"))
        out = wardrobe.add_kits(kits, [self.garments[0], wardrobe.Garment("three", "Tee", None, donor="0x00000AAA")], [1, 2], 3)
        self.assertEqual(out.count('<_0x593BC9C3 n="2">'), 2)

    def test_shoes_and_skirts_bring_their_own_states(self):
        place = wardrobe.PLACES["lucia"]["boots"]
        table = KITS.replace(wardrobe.DONOR, place["base"]).replace(
            "          <_0x65121749>", '          <_0xEBACF18C n="0" />\n          <_0x65121749>', 1)
        table = re.sub(r"\n +<_0x(41ACF8EB|EAD733FC|D689B17F|9D1000D8) .*?</[^>]*>", "", table)
        boots = wardrobe.Garment("boot", "Boots", None, who="lucia", place="boots", model="simscc_boot_full")
        out = wardrobe.add_kits(table, [boots], [7], 3)
        self.assertIn(f'<_0xEBACF18C n="{len(place["states"])}">', out)
        for state in place["states"]:
            self.assertEqual(out.count(f"<_0x3EADDCD7>{state}<"), 1)
        self.assertEqual(out.count(wardrobe.stored(dgtex.mm3_64(boots.model))), len(place["states"]))
        self.assertEqual(out.count(wardrobe.stored(7)), len(place["states"]))
        with self.assertRaises(ValueError):
            wardrobe.add_kits(table.replace('n="0" />', 'n="1">', 1), [boots], [7], 3)

    def test_script(self):
        text = wardrobe.script(self.garments)
        self.assertIn(r'name = "Tee \"One\""', text)
        self.assertNotIn("0x0 ", text)

    def test_model_key(self):
        key = dgtex.mm3_64("cs_ghost_jacketsuit_mr1_000_regular_o_hl_long_full")
        self.assertEqual(key, 0x60D120FF1D9B128E)  # additem-hosts.txt of Modmee
        self.assertIn(wardrobe.stored(dgtex.mm3_64("simscc_model_full")),
                      wardrobe.add_kits(KITS, self.garments[:1], [1], 3))

    def test_matte(self):
        for pick in (0, 1):  # those of the vest and those of fitting.COTTON
            data = bytearray(b"".join(struct.pack("<QQ", 6, old[pick % len(old)]) for old, _ in wardrobe.MATTE.values()))
            wardrobe.matte(data)
            self.assertEqual(data, b"".join(struct.pack("<QQ", 6, new) for _, new in wardrobe.MATTE.values()))
        with self.assertRaises(ValueError):
            wardrobe.matte(data)

    def test_cloth_points(self):
        count, head = 3, bytearray(0x80)
        struct.pack_into("<I", head, 0, 0x4042)
        body = bytes(8 * count)
        for slot, (old, _) in wardrobe.POINTS.items():
            struct.pack_into("<I", head, 4 * slot, (0x80 + len(body)) // 2 << 8 | 0x26)
            body += old * count
        struct.pack_into("<I", head, 4 * 17, (0x80 + len(body)) // 2 << 8 | 0x84)
        body += bytes(range(16)) * count
        data = bytearray(struct.pack("<4I", 0, 0, 32, 0) + bytes(32) + head + body)
        size = len(data)
        wardrobe.cloth_points(data)
        self.assertEqual(len(data), size)
        self.assertTrue(data.endswith(b"".join(new * count for _, new in wardrobe.POINTS.values())
                                      + wardrobe.NEUTRAL[0x84] * count))
        with self.assertRaises(ValueError):  # already changed or unknown: never touched blindly
            wardrobe.cloth_points(data)


if __name__ == "__main__":
    unittest.main()
