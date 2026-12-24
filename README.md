# RX3 Frostbite Face Converter v0.11.2

Convert FIFA 14, 15 and 16 PC player models and textures into rigged FC 26 FBX files and DDS maps in Blender 5.2 or 5.3. Process one player or scan a folder for a batch.

**[Download the Blender add-on](https://github.com/Chlipi667/rx3-frostbite-face-converter/raw/main/RX3_Face_Importer.zip)** · [Changelog](CHANGELOG.md) · [Version history](https://github.com/Chlipi667/rx3-frostbite-face-converter/tags)

## Install

**Upgrading from v0.8.0 or earlier?** Disable the old standard add-on (`rx3_face`) first. If you used Recovery, install the new ZIP over that version. Both installations now use one download and one module, `rx3_frostbite_face_converter`. Keep only one copy enabled.

1. Download `RX3_Face_Importer.zip` using the link above. Keep the ZIP intact.
2. In Blender, open **Edit → Preferences → Add-ons → Install from Disk**. Select the ZIP and enable **RX3 Frostbite Face Converter**.
3. In the 3D Viewport, switch to Object Mode and press **N**. Open the **RX3 Frostbite Face Converter** tab.

All controls are in the sidebar. Hover over the info icon next to a section title for help or click it to open the hint.

The add-on uses Blender’s built-in Python and FBX tools. **Default** is enabled for both batch and single-player conversions. It loads the bundled FC 26 base head (`basehead_0_mesh.fbx`) automatically. Clear **Default** to choose your own FC 26 head FBX.

## Recovery after “Add-on missing”

If Blender reports `_NamespacePath` for `rx3_face`, disable the old entry in Preferences → Add-ons, including any missing entry for that name. Install `RX3_Face_Importer.zip` as described above, save preferences and restart Blender. Its module name bypasses the incomplete legacy folder.

If you need to back up the old `rx3_face` folder, close Blender and move that folder outside the add-ons directory. On Windows with Blender 5.2 the default directory is `%APPDATA%\Blender Foundation\Blender\5.2\scripts\addons`.

## Batch conversion

Choose a source folder and click **Scan RX3 Folder**. The scanner searches subfolders and groups files by player ID. It accepts both flat folders and extracted game layouts.

```text
sceneassets/
  heads/head_164835_0.rx3
  faces/face_164835_0_0_0_0_0_0_0_0_textures.rx3
  hair/hair_164835_0_0.rx3
  hair/hair_164835_0_textures.rx3
  hairlod/hairlod_164835_0_0.rx3
```

Review detected editions and select players in the queue. Missing or ambiguous matches are skipped. Select a row to see its source path and any error. Keep different editions of the same player in separate folders. Each player needs a head with eyes, a hair file with at least a haircap, and a hair LOD.

Choose hair weights and an output directory, then click **Convert selected**. **Export DDS textures** is on by default. Clear it for FBX only. Blender processes one player at a time and removes temporary scene objects after each export. A failed player does not stop the queue. Press **Esc** to stop between players. Completed sets remain on disk.

### Single player and preview

**Single player...** sits directly above **Convert selected** in the sidebar and opens the conversion dialog. It keeps converted meshes in the scene. The optional Hair LOD field can be left blank when the matching file is next to the hair RX3 or in the sibling hairlod directory. Override **Source game** for modified files if detection is incorrect.

**Only Import .rx3**, between **Source models** and **FC 26 reference**, loads the original geometry and UVs without binding, alignment, extra LODs or export.

Both raw import and conversion read the hair and haircap vertex buffer names when available. This supports either order, including `haircap_lash`. Unnamed two-part files use the legacy hair-first order. A single part is treated as a haircap. Duplicate hair triangles are skipped and opposite-facing triangles are preserved on separate vertices with matching UVs. All repairs happen in memory.

## Output

Each conversion writes one set of FBX and DDS files to `output/ID/var_N/`. The sidebar, single-player dialog and command line all use the first free variant number starting at zero. The result message shows the assigned folder. Existing variants and older timestamped files stay untouched.

For example, converting three heads with ID `164835` into an empty output directory creates `164835/var_0/`, `164835/var_1/` and `164835/var_2/`. For bulk import, each folder uses the same filenames with fixed `_0_0_` fields.

| Example filename | Meshes |
| --- | --- |
| `head_164835_0_0_mesh.fbx` | Head LOD 000–002 and eyes LOD 000–001 |
| `hair_164835_0_0_mesh.fbx` | Hair LOD 000 and hairlod LOD 001, or hairlod LOD 000 alone |
| `haircap_164835_0_0_mesh.fbx` | Haircap LOD 000 |

Internal names keep the FC 26 format, such as `eyes_mat:head_164835_0_0_mesh_lod.000`. The ID comes from the source head filename. Each file includes the reference skeleton.

### DDS textures

The converter looks for the player's face and hair texture RX3 files next to the models and in the local game folders. It prefers matching IDs and the dedicated `faces` and `hair` folders. Missing texture files leave the corresponding DDS maps out of the export. If a mod uses unusual filenames, select **Single player...** and set **Face textures RX3** or **Hair textures RX3** explicitly. These fields take RX3 containers.

| Example filename | DXGI format | Source |
| --- | --- | --- |
| `face_164835_0_0_color.dds` | BC1_UNORM_SRGB (72) | Face color, usually `head_cm` |
| `face_164835_0_0_specmask.dds` | BC4_UNORM (80) | Skin coverage from `head_sk` or face color, with fine detail from face color |
| `face_164835_0_0_normal.dds` | BC5_UNORM (83) | Existing face bump or normal map only |
| `hair_164835_0_0_coeff.dds` | BC7_UNORM (98) | RGB mapped to (R, B, 255) with the coefficient mask in alpha |
| `hair_164835_0_0_color.dds` | BC3_UNORM_SRGB (78) | Hair color with its original alpha, usually `hair_cm` |

The reader checks the image channels as well as internal names to recognize reordered or renamed mod maps. Face and hair containers are processed independently. Ambiguous maps or corrupt data stop the affected player. You can still export the meshes by clearing **Export DDS textures**.

An existing face normal map, including a FIFA 14 bump, exports separately as `normal` in BC5_UNORM. The converter reads X and Y from red and green for standard maps, or alpha and green for detected DXT5nm maps. It converts each supplied mip level and fills missing smaller levels by averaging and renormalizing the vectors. It never generates a missing normal.

Select a finished row to see which source the converter used for skin coverage. **RX3 specmask** uses the red channel of `head_sk` because blue can carry other data in FIFA 16. **Generated specmask** estimates coverage from the cheeks, forehead and neck on the shared FIFA UV layout. Both paths use face color to darken dense hair and extract pores and stubble with a two-scale high-pass filter. Where compression or smoothing has erased the skin texture, the filter adds a repeatable pattern of fine dark dots on light gray skin. The filter works at up to 1024 × 1024 and preserves the resolution of larger supplied masks. Check unusual UV layouts, facial hair and painted highlights in game.

### Hair masks

The hair color and coefficient maps have separate alpha channels. The converter keeps hair color transparency and moves the original coefficient blue channel to green. The exported coefficient blue channel stays white (255). Select a completed row to see how its coefficient alpha was produced.

- **RX3 coeff mask** keeps the supplied coefficient alpha and its existing mip levels, subject to BC7 compression.
- **High Pass coeff mask** means the source alpha was entirely black or white. The converter reads the underlying hair RGB, including transparent pixels, scales it to the coefficient resolution and applies a high-pass filter to bring out strand detail. The generated grayscale mask approximates the FC 26 reference.

DDS files have DX10 headers and full mip chains down to 1 × 1. Compatible face color and hair color blocks are copied directly. Missing hair color mip levels are filtered in linear light with alpha averaged separately. The BC7 encoder uses the NumPy version bundled with Blender. No external texture tools are required.

## Conversion settings

| Source | Auto detection | Y translation | Head scale | Eye UV scale |
| --- | --- | --- | --- | --- |
| FIFA 14 | One eye UV layer, 4u8 bone indices | −0.02787 m | 1.055041116 | 1.66667 |
| FIFA 15 | One eye UV layer, 4u16 bone indices | 0 | 1.055041116 | 1.66667 |
| FIFA 16 | Two eye UV layers | 0 | 1 | 0.75 |

All source meshes use smooth shading. Older heads, eyes, hair, hair LOD and haircaps share the pivot (0, −0.05095, 1.7158) m. A UV mask protects 214 neck vertices and blends 271 transition vertices. **XYZ offset** moves all output meshes together after binding and LOD generation. The skeleton stays in place.

### Edited and overlapping head UVs

Two vertices can share a UV coordinate and still need different bone weights. The converter keeps the original head UVs and vertex positions intact during weight transfer. It separates recognizable mouth pairs by ±0.00001 on temporary projections. Extra copies of a split corner can share a match only when their 3D positions and UVs coincide.

1. The converter finds unique matches within 0.0005 UV units. When several vertices claim the same reference point, it sets all of them aside for further checks.
2. If at least 75% of the head has unique matches, nearby matched vertices guide the search for locally shifted UVs. For overlaps, the converter checks whether the mesh edges allow only one complete assignment for the group. Otherwise, each pair selected by connectivity must be the unique best match in both directions.
3. Each recovered match must lie within 0.02 UV units and agree with at least three matched neighbors. If the result remains ambiguous, conversion stops for that player and the batch continues.

For FIFA 14 and 15, the converter maps neck protection from the matched reference vertices. The neck mask uses the original 1/65536 grid and accepts one unique vertex within 0.0001 UV units of a missing point. If a custom reference lacks a usable neck layout, the converter checks the original RX3 neck UVs.

### Eyes and hair

Eye meshes use the Head bone at weight 1. Eye UVChannel0 scales around (0.5, 0.5). The second UV layer is preserved when present and copied from the first otherwise. Hair meshes receive a VColor1 byte color attribute on face corners.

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

The last three positional arguments are optional in order. The CLI requires an explicit reference. Use `--no-dds` for FBX only, or pass `--face-textures PATH` and `--hair-textures PATH` to override automatic lookup.

## Development and validation

Use Python 3.13 with `bpy==5.2.5` or `bpy==5.3.1` in a separate environment. Run integration tests in fresh processes. The fixture directory must contain the original 14, 15, 16 and 26 folders. Player test fixtures are excluded from Git.

```sh
python build_addon.py
python -m unittest test_files test_rx3 test_hair test_neck test_uv_match test_textures
python check_fabianski.py /path/to/fixtures
python check_conversion.py /path/to/fixtures /path/to/new-output
python check_batch.py /path/to/fixtures RX3_Face_Importer.zip
python check_upgrade.py previous.zip RX3_Face_Importer.zip
python check_restart.py
```

The geometry reader supports uncompressed PC RX3l. The texture reader also supports chunkzip v2 and DXT1, DXT3 and DXT5 rasters with power-of-two dimensions up to 4096. RX3b is unsupported. The reference needs a rigged head_mat mesh with matching UV topology and a Head bone. Lower head and eye LODs use Decimate. Calibration used Łukasz Fabiański's FIFA 15 and 16 models. Run `python calibrate_neck.py old/head_164835_0.rx3 new/head_164835_0.rx3` to reproduce the mask. Results on other topologies, common eye textures and in-game animations require separate validation. FC 27 morph export is outside this version.

The RX3 layout was studied using FIFA 3D Importer/Exporter 0.70.0a by Death GOD 7 and arti-10.
