# Technical notes

Everything marked *in game* was seen in VODKA-Continued with VISE 1.2.1. The rest says so.

## The path of a garment
`.package` → `casp`/`geom`/`textures` → GLB with an estimated skeleton (`convert`, `skeleton`) → Modmee's converter fits it
to the real body (`fitting`) → hand edits (`retouching`) → VISE mod in `data/output/mods/sims_cc` (`wardrobe`) → runner
(`mod_install`). Modmee is not needed while playing.

## The mod
- `stream/addon`: the models. `textures`: print (BC7, from `decorations_2_3`) and thumbnail of each colour.
- `overrides`: clothing tables. VISE loads only one of each, the first by (load_order, id), so those of VI Shirt Studio are
  merged. New shirts made there need the mod to be installed again.
- The game leaves out a garment whose print or model has no row in its table. Rows are added to
  `packs/base/compound_textures/character_textures_misc_ag` and `packs/base/models/metapeds_t`. A table has to be replaced
  by name: by number VISE refuses. A model row holds the keys of `name`, `name+lo` and `name+hi`.
- `scripts/main.luau` registers the items, opens the section and hands them over. Each colour is one item.
- Never change: package id `sims_cc`, the keys in the `mod` table of the library (they are in the player's saves) and the
  cloth name `simscc_tela`.

## Cloth that does not shine (in game)
Four values were wrong at once; the last one settled it. Do not change them without a reason.
- Finish map of the record and of the mesh: red = metal, green = roughness. Cloth is (0, 235, 0). (`FINISH`, `MATTE`)
- Relief: the flat one of the game, not the life jacket Modmee starts from. (`FLAT`)
- Per-point data: channel 1 = 1A 02 18 FF, 12 and 13 = 0, 17 = neutral. (`POINTS`, `NEUTRAL`)

## Hidden body
Each clothing record inherits masks of the body zones it covers. If skin is missing around a garment, its base record
covers more than the garment. The skirt uses 0x39293480 for that reason. Lucia's shorts base hides 18 torso zones: low-rise
shorts may show the same gap. A skirt record needs one state per state of its parent (`states`); shoes start from records
that already bring them, because vicerpf only accepts a new record with the shape of an existing one.

Zones are only ever added down the chain of records, so they cannot be cleared. When a garment leaves skin in sight
(`bodies.covered`, or **Body under it** in **Adjust**), its record is the usual one with another parent: `open` in
`places.json`, which hides next to nothing, or the shorts record for short trousers.
Bras (`0x2904DB44`) and panties (`0x397A7C2F`) are layers of their own, apart from the body. Under a one-piece the mod
hides them with two records of its own (`add_bare`), since no game record hides them and nothing else. Lucia's tops, jackets and skirts have no better parent than their own.

## Fitting
- The shape is fitted with a plain texture: with the print, Modmee splits the triangles around it and dents the cloth.
- Cloth with two faces is separated 1 mm (`unstick`), because Modmee merges coincident points.
- Modmee ties `fit.txt` to the absolute path of the job (`plan_sha256` and `shape_key`). `point_to_source` rewrites both
  when the project folder moves; otherwise saving fails with "the fit does not belong to this plan".
- Rehearsals on a copy of the library must also use a copy of `reference`: saved garments live there.

## Physique
Uses the weights of the game's muscle bones. How far the game itself moves each one is not known: the amounts are ours.

## Runners
Each adapter says which programs it has, where to look for them, where VISE goes (`home`) and where the saves are. Folders
come from each project's documentation and launcher settings. Finding a runner does not mean the clothes work with it.

## VISE
Installed with the manager in its own bundle (`tools/vise-manage.py`), after a dry run that says which files will change.
Those files are copied to `install/`, the result is checked against the bundle's hashes, and if anything fails the runner
is put back. *Files verified* means the files are right; *Working* is only said when `vise.log`, written after the
installation, names the version and the three plugins we need.

## Limits known
- Modmee: 40,000 triangles, one colour texture up to 2048, no transparency.
- With "Texture detail" lowered, or the graphics memory full, the game shows prints at a lower resolution.

## Where things are
- `cc4vi/interface` (one file per page), `converter`, `runners` (one adapter each), `components`, `localization`, and
  `resources` with everything that is not code: logo, icons, languages, wardrobe script and slots.
- `cc4vi/paths.py` decides the data folder. The program's own folder is never written to.

## The .exe
- There is no Python to run VISE's installer or the texture scripts: the .exe runs scripts itself (`--run-script`), and
  carries the whole standard library because the scripts are downloaded later.
- It is also what the worker processes run (`freeze_support`).
- The installer and the program share the name `CC4VI.Converter` (a mutex): it tells whether the program is open.
- `AppId` in `packaging/installer.iss` must never change: Windows would take the next version for another program.

## Moving from earlier versions
`cc4vi/migration.py` runs on start, only from the source code. `migrate` turns the first, Spanish version into the layout of
1.0.0, and `gather` takes the folders of 1.0.0 to `data`. Nothing is deleted; old settings stay in
`data/install/before-cc4vi`.
