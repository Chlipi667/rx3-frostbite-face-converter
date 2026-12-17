# RX3 Frostbite Face Converter v0.8.0

Convert FIFA 14, 15 and 16 PC player models into rigged FC 26 FBX files in Blender 5.2 or 5.3. Process one player or scan a folder for a batch.

**[Download the Blender add-on](https://github.com/Chlipi667/rx3-frostbite-face-converter/raw/main/RX3_Face_Importer.zip)** · [Changelog](CHANGELOG.md) · [Version history](https://github.com/Chlipi667/rx3-frostbite-face-converter/tags)

## Install

1. Download `RX3_Face_Importer.zip` using the link above. Keep the ZIP intact.
2. In Blender, open **Edit → Preferences → Add-ons → Install from Disk**. Select the ZIP and enable **RX3 Frostbite Face Converter**.
3. In the 3D Viewport, switch to Object Mode and press **N**. Open the **RX3 Frostbite Face Converter** tab.

All controls are in the sidebar. Hover over the info icon next to a section title for help or click it to open the hint.

The add-on uses Blender’s built-in Python and FBX tools. **Default** is enabled for both batch and single-player conversions. It loads the bundled FC 26 base head (`basehead_0_mesh.fbx`) automatically. Clear **Default** to choose your own FC 26 head FBX.

## Recovery after “Add-on missing”

If Blender reports `_NamespacePath` for `rx3_face` after reinstalling, close all Blender windows and reopen Blender. Check Preferences → Add-ons and enable the converter if listed. Blender can keep an incomplete package in memory after the installer has restored its files.

If the problem persists, disable the old entry, including any missing entry for `rx3_face`, and save preferences. Close Blender. Move the old `rx3_face` folder outside the add-ons directory as a backup if it exists. On Windows with Blender 5.2 the default directory is `%APPDATA%\Blender Foundation\Blender\5.2\scripts\addons`.

Install the [Recovery ZIP](https://github.com/Chlipi667/rx3-frostbite-face-converter/raw/main/RX3_Face_Recovery.zip) from Downloads. Enable the converter, save preferences and restart Blender. Recovery contains the same converter and base head under the separate module name `rx3_frostbite_face_converter`. Keep only one copy enabled and use the same package for subsequent updates.

## Batch conversion

Choose a source folder and click **Scan RX3 Folder**. The scanner searches subfolders and groups files by player ID. It accepts both flat folders and extracted game layouts.

```text
sceneassets/
  heads/head_164835_0.rx3
  hair/hair_164835_0_0.rx3
  hairlod/hairlod_164835_0_0.rx3
```

Review detected editions and select players in the queue. Missing or ambiguous matches are skipped. Select a row to see its source path and any error. Keep different editions of the same player in separate folders. Each player needs a head with eyes, a hair file with at least a haircap, and a hair LOD.

Choose hair weights and an output directory, then click **Convert selected**. Blender processes one player at a time and removes temporary scene objects after each export. A failed player does not stop the queue. Press **Esc** to stop between players. FBX files already written remain on disk.

### Single player and preview

**Single player...** sits directly above **Convert selected** in the sidebar and opens the conversion dialog. It keeps converted meshes in the scene. The optional Hair LOD field can be left blank when the matching file is next to the hair RX3 or in the sibling hairlod directory. Override **Source game** for modified files if detection is incorrect.

**Only Import .rx3**, between **Source models** and **FC 26 reference**, loads the original geometry and UVs without binding, alignment, extra LODs or export.

## Output

Each conversion uses one local timestamp in day, month, year, hour, minute, second and hundredths of a second order. Existing files are preserved. A collision advances the timestamp by one hundredth of a second.

| Example filename | Meshes |
| --- | --- |
| `head_164835_1612202609173000.fbx` | Head LOD 000–002 and eyes LOD 000–001 |
| `hair_164835_1612202609173000.fbx` | Hair LOD 000 and hairlod LOD 001, or hairlod LOD 000 alone |
| `haircap_164835_1612202609173000.fbx` | Haircap LOD 000 |

Internal names keep the FC 26 format, such as `eyes_mat:head_164835_0_0_mesh_lod.000`. The ID comes from the source head filename. Each file includes the reference skeleton.

## Conversion settings

| Source | Auto detection | Y translation | Head scale | Eye UV scale |
| --- | --- | --- | --- | --- |
| FIFA 14 | One eye UV layer, 4u8 bone indices | −0.02787 m | 1.055041116 | 1.66667 |
| FIFA 15 | One eye UV layer, 4u16 bone indices | 0 | 1.055041116 | 1.66667 |
| FIFA 16 | Two eye UV layers | 0 | 1 | 0.75 |

All source meshes use smooth shading. Older heads, eyes, hair, hair LOD and haircaps share the pivot (0, −0.05095, 1.7158) m. A UV mask protects 214 neck vertices and blends 271 transition vertices. **XYZ offset** moves all output meshes together after binding and LOD generation. The skeleton stays in place.

For FIFA 14 and 15, the neck mask first matches UVs on the original 1/65536 grid. If a point is missing, the converter accepts one unique vertex within a radius of 0.0001 UV units. Missing, ambiguous or reused vertices stop conversion for that player. This lookup leaves the original head UVs intact.

Head weights transfer by one-to-one UV matching. Temporary projections separate coincident mouth UVs by ±0.00001. Eye meshes use the Head bone at weight 1. Eye UVChannel0 scales around (0.5, 0.5). The second UV layer is preserved when present and copied from the first otherwise. Hair meshes receive a VColor1 byte color attribute on face corners.

| Hair transfer | CLI argument |
| --- | --- |
| Nearest Face Interpolated (default) | `POLYINTERP_NEAREST` |
| Nearest Edge Interpolated | `EDGEINTERP_NEAREST` |
| Nearest Vertex | `NEAREST` |

## Command line

Run from the repository root with Blender 5.2 or 5.3.

```sh
blender --background --factory-startup --python-exit-code 1 --python convert_fc26.py -- head_164835_0.rx3 hair_164835_0_0.rx3 rx3_face/basehead_0_mesh.fbx output POLYINTERP_NEAREST hairlod_164835_0_0.rx3 16 --offset 0 0 0
```

The last three positional arguments are optional in order. The CLI requires an explicit reference.

## Development and validation

Use Python 3.13 with `bpy==5.2.5` or `bpy==5.3.1` in a separate environment. Run integration tests in fresh processes. The fixture directory must contain the original 14, 15, 16 and 26 folders. Player test fixtures are excluded from Git.

```sh
python -m unittest test_files test_rx3 test_hair test_neck
python check_fabianski.py /path/to/fixtures
python check_conversion.py /path/to/fixtures /path/to/new-output
python check_batch.py /path/to/fixtures RX3_Face_Importer.zip
python check_upgrade.py previous.zip RX3_Face_Importer.zip
python build_addon.py
python check_restart.py
```

The reader supports uncompressed PC RX3l geometry. It does not handle chunkzip or RX3b. The reference needs a rigged head_mat mesh with matching UV topology and a Head bone. Lower head and eye LODs use Decimate. Calibration used Łukasz Fabiański's FIFA 15 and 16 models. Run `python calibrate_neck.py old/head_164835_0.rx3 new/head_164835_0.rx3` to reproduce the mask. Results on other topologies, common eye textures and in-game animations require separate validation. FC 27 morph export is outside this version.

The RX3 layout was studied using FIFA 3D Importer/Exporter 0.70.0a by Death GOD 7 and arti-10.
