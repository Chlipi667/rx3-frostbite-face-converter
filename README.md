# RX3 Frostbite Face Converter v0.15.3

Convert FIFA 14, 15 and 16 PC player models and textures into rigged FC 26 FBX files and DDS maps in Blender 5.2 or 5.3. Process one player or scan a folder for a batch.

**[Download RX3_Face_Importer.zip](https://github.com/Chlipi667/rx3-frostbite-face-converter/releases/download/v0.15.3/RX3_Face_Importer.zip)** · [Release notes](https://github.com/Chlipi667/rx3-frostbite-face-converter/releases/tag/v0.15.3) · [Changelog](CHANGELOG.md) · [Validation results](VALIDATION.md)

Choose **Converter** for a full player conversion. For a FIFA 17 to FC 25 head FBX, use **[Tools → Eye Converter](#eye-converter)** to update both eye LODs before processing the file in FIFER. Switching tabs keeps the player queue and export settings.

## Install

**Upgrading from v0.8.0 or earlier?** Disable the old standard add-on (`rx3_face`) first. If you used Recovery, install the new ZIP over that version. Both installations now use one download and one module, `rx3_frostbite_face_converter`. Keep only one copy enabled.

1. Download `RX3_Face_Importer.zip` from **Assets** in the release. Keep the ZIP intact. GitHub’s **Source code** archives are for development.
2. In Blender, open **Edit → Preferences → Add-ons → Install from Disk**. Select the ZIP and enable **RX3 Frostbite Face Converter**.
3. In the 3D Viewport, switch to Object Mode and press **N**. Open the **RX3 Frostbite Face Converter** tab.

All controls are in the sidebar. Hover over the info icon next to a section title for help or click it to open the hint.

The add-on uses Blender’s built-in Python and FBX tools. **Default** is enabled for both batch and single-player conversions. It loads the bundled FC 26 base head (`basehead_0_mesh.fbx`) automatically. Clear **Default** to choose your own FC 26 head FBX.

## Recovery after “Add-on missing”

If Blender reports `_NamespacePath` for `rx3_face`, disable the old entry in Preferences → Add-ons, including any missing entry for that name. Install `RX3_Face_Importer.zip` as described above, save preferences and restart Blender. Its module name bypasses the incomplete legacy folder.

If you need to back up the old `rx3_face` folder, close Blender and move that folder outside the add-ons directory. On Windows with Blender 5.2 the default directory is `%APPDATA%\Blender Foundation\Blender\5.2\scripts\addons`.

## Tools

Open the **Tools** tab in the sidebar. Each tool works independently of the converter queue, reference settings and output directory. The texture tools write beside the input and add `_1`, `_2` and so on if the name is taken. Complete head FBXs go into `converted`. Click the folder icon beside the last result to open its directory.

| Tool | Choose | Result |
| --- | --- | --- |
| **Specmask Generator** | A face color image or a face texture RX3 | A BC4_UNORM DDS beside the color input. For example, `face_164835_0_0_color.png` produces `face_164835_0_0_specmask.dds`. |
| **Coeff Mask Generator** | Hair color and coeff images, or a hair texture RX3 containing both maps in **Hair color** with **Coeff** empty | A BC7_UNORM DDS beside the coeff input, such as `hair_164994_0_0_coeff_masked.dds`. A numbered RX3 uses the standard FC 26 output name. |
| **Eye Converter** | One or more complete head FBXs | Each original head and skeleton with two [FC 26 eye LODs](#eyes-and-hair) in a single FBX. |

**Specmask Generator** uses the face color alone, even when an RX3 also includes a specmask. **Coeff Mask Generator** always replaces alpha in the output with High Pass detail from the hair color RGB, including the pixels behind transparency. It fits the mask to the coeff resolution and keeps the RGB channel order of loose files by default. Enable **Legacy coeff RGB** for old FIFA coeff images that need the blue channel copied to green and blue set to white. RX3 coeff maps use this conversion automatically. BC7 encoding can slightly change channel values. Both generators include mipmaps down to 1 × 1.

### Eye Converter

#### Head FBX · FIFA 17 to FC 25

1. In Object Mode, open **Tools → Eye Converter**. Keep the **Head FBX** input and **Default** reference selected.
2. Click **Convert Head FBX** and select one or more complete player head FBXs in the file browser. Use one player per file. The tool reads the head and both eye LODs directly. No manual import, LOD selection, year or player ID is required.
3. Open the **converted** folder beside the originals. Pass the new head FBXs to FIFER for the next stage.

For example, `heads/head_164835_0_0_mesh.fbx` produces `heads/converted/head_164835_0_0_mesh.fbx`. If that file exists, the next copy goes into `converted/var_1/`, then `converted/var_2/`. Scanning the original folder skips FBXs under `converted`.

The tool reads the existing Frostbite coordinates. It uses the detailed pair to locate each iris, fits the FC 26 eye surfaces and includes both levels with the existing head LODs and skeleton. Explicit LOD names take priority over triangle counts. A missing LOD 001 is supplied from the reference. LOD 001 alone cannot supply the iris landmarks. The FBX goes through Blender's importer and exporter. The full converter's head scaling, neck reconstruction and weight transfer are skipped.

The original FIFA 17–19 heads in the [Fabiański comparison](VALIDATION.md) use the same eye UV scale as FIFA 16. The tool detects that layout from geometry and both UV layers. It accounts for the original scale when sampling the iris and keeps the FC 26 mesh at its original size. FIFA 20–FC 25 already had compatible detailed eyes in this test.

Some modded heads retain an older eye mesh with a shorter UV island. If a measurement falls outside that island, the tool uses a smaller symmetric interval on the affected axis of that eye and the matching FC 26 template. The iris center stays fixed during this adjustment. A missing center, conflicting 3D positions at a sampled point or less than two thirds of the required symmetric span will stop the fit. Check the first UV layer on eye LOD 000 if you see one of these errors.

When an aligned head FBX has no LOD 001, Eye Converter keeps that level at the reference's own rest position. With **Default** it adjusts the central UV islands on the bundled low mesh. If you have the player's own FC 26 head, clear **Default** and select it to use the player's lower level unchanged. Existing compatible eye pairs retain both levels. Check modified UV maps and LOD transitions in game.

#### Other inputs

- **Other file** accepts a head RX3, an eyes-only RX3 or an FBX, OBJ, GLB or glTF model with eyes. Complete head FBXs use the same `converted` folder. For loose eyes, the new `<source>_eyes_fc26.fbx` contains both eye meshes and a skeleton. A raw head RX3 supplies the eyes only. Use **Converter** to convert the rest of that head.
- **Scene** works in Object Mode. Select an eye mesh or let the tool find one visible pair. If several players are present, select the desired LOD 000. The tool looks for a matching LOD 001 and supplies it when missing. It selects the new pair and hides the originals under `RX3 original`. Use Undo to restore the previous scene.
- The high-detail mesh needs both eye surfaces and a usable first UV map. A mesh named `Eyes` works without a LOD suffix. A low-detail mesh alone cannot supply the iris landmarks. The tool reuses a compatible source rig or loads one from the FC 26 reference.
- **Auto** reads the FIFA edition from the head RX3 or from eyes loaded with **Only Import .rx3** in this version. Other loose meshes default to aligned FC 26 coordinates. Choose the correct FIFA year for raw geometry. For an eyes-only RX3 with a single UV channel, choose FIFA 14 or 15 manually.
- Leave **Player ID** blank to use the detected ID or 0 if no ID is available. Clear **Default** to choose a custom FC 26 reference.

## Batch conversion

In **Converter**, choose a source folder and click **Scan folder**. The scanner searches subfolders and groups files by player ID. It accepts both flat folders and extracted game layouts.

```text
sceneassets/
  heads/head_164835_0.rx3
  faces/face_164835_0_0_0_0_0_0_0_0_textures.rx3
  hair/hair_164835_0_0.rx3
  hair/hair_164835_0_textures.rx3
  hairlod/hairlod_164835_0_0.rx3
```

### Source files

Select a player in **Source models**. The **Source files** section shows the planned destination and the original folder, for example `face_158023_0_0_color (faces folder)`. Hover over a row to see the full path and RX3 member. Select a row to see its filename and destination extension. A wrench marks generated outputs or the reference head.

- **Replace** assigns one input. Choosing another face RX3 for the normal leaves the other maps unchanged.
- **Remove** clears one assignment without changing the source file. Optional outputs disappear. Required outputs return to their labeled defaults. Removing an expression normal also removes its ambient assignment.
- **Add** uses the chosen role or **Detect all**. For a container, **Detect all** assigns all recognized members. An explicit role also accepts an unusually named loose file.
- The pencil edits the output player ID. The plus button creates a new player without a scan. If the files have no ID, enter one before exporting.
- Use the edition menu to override automatic alignment. The default for loose models is FC 26 coordinates. Choose the source FIFA edition for raw legacy geometry.

The scanner pairs assets by ID and variant directory. Keep different editions in separate folders. It checks common folders such as `heads`, `faces`, `hair`, `models` and `textures`. A numbered file takes precedence over an unnumbered one. At equal ID priority a loose file can replace one map from a container. If candidates tie, choose the source manually. An unnumbered file shared by multiple IDs needs explicit assignment. Scanning again resets the list and any manual changes.

| Input | Recognized examples |
| --- | --- |
| Face color | `face.png`, `color.jpg`, `head_cm.tga`, `face_158023_0_0_color.dds` |
| Skin and normal | `head_sk.dds`, `specmask.png`, `normal.hdr`, `bump.jpeg` |
| Expressions | `head_wkl_nm.dds`, `wrinkles.png`, `face_expression_158023_0_0_normal.dds`, `ambient.png` |
| Hair textures | `hair.png`, `hair/color.tga`, `coeff.dds` |
| Models | `head_158023.obj`, `haircap.fbx`, `hair.glb`, `hairlod.gltf` |

Supported loose textures include DDS, PNG, TGA, HDR, JPG, JPEG, BMP, TIFF and EXR. The converter reads channels without a display transform, preserves transparent RGB where available and clamps floating-point channels to 0–1 for the output. Each side may be up to 4096 pixels. FBX, OBJ, GLB and glTF models use Blender's importers. They require compatible head topology, UVs and scale. The converter reads world coordinates in meters. Use recognizable names for the head, eyes, hair and haircap in multipart files.

### Export and preview

Choose hair weights and an output directory, then click **Convert selected**. **Export DDS textures** is on by default. Clear it for FBX only. Blender processes one player at a time and removes temporary scene objects after each export. A failed player does not stop the queue. Press **Esc** to stop between players. Completed sets remain on disk.

**Single player...** uses the active player's assignments by default and keeps converted meshes in the scene. Clear **Use Source files** to select paths manually. In manual mode the optional Hair LOD field can be left blank when the matching file is next to the hair RX3 or in the sibling hairlod directory.

**Only Import .rx3** loads the original geometry and UVs without binding, alignment, extra LODs or export.

Both raw import and conversion read the hair and haircap vertex buffer names when available. This supports either order, including `haircap_lash`. Unnamed two-part files use the legacy hair-first order. A single part is treated as a haircap. Duplicate hair triangles are skipped and opposite-facing triangles are preserved on separate vertices with matching UVs. All repairs happen in memory.

## Output

Each conversion writes one set of FBX and DDS files to `output/ID/var_N/`. The sidebar, single-player dialog and command line all use the first free variant number starting at zero. The result message shows the assigned folder. Existing variants and older timestamped files stay untouched.

For example, converting three heads with ID `164835` into an empty output directory creates `164835/var_0/`, `164835/var_1/` and `164835/var_2/`. For bulk import, each folder uses the same filenames with fixed `_0_0_` fields.

| Example filename | Meshes |
| --- | --- |
| `head_164835_0_0_mesh.fbx` | Head LOD 000–002 and eyes LOD 000–001 |
| `hair_164835_0_0_mesh.fbx` | Hair LOD 000 and hairlod LOD 001, or hairlod LOD 000 alone |
| `haircap_164835_0_0_mesh.fbx` | Haircap LOD 000 |

Internal names keep the FC 26 format, such as `eyes_mat:head_164835_0_0_mesh_lod.000`. The ID comes from the editable player row or the head filename in manual mode. Each file includes the reference skeleton.

### DDS textures

With DDS enabled, a complete export always contains the head and haircap FBX files plus face color, specmask, hair color and coeff. Hair FBX appears only when hair geometry or a hair LOD is available. The face normal and the expression pair are independent optional inputs.

**Missing sources** use visible substitutes. The selected FC 26 reference supplies a missing head or eyes. A missing haircap uses a thin scalp shell fitted to the aligned head. The converter uses neutral colors for missing face and hair color, derives missing coeff from hair color and estimates specmask from face color. Substitutes do not recover a player's original appearance. Replace them before final use. The converter never borrows assets from another player automatically.

| Example filename | DXGI format | Source |
| --- | --- | --- |
| `face_164835_0_0_color.dds` | BC1_UNORM_SRGB (72) | Face color, usually `head_cm` |
| `face_164835_0_0_specmask.dds` | BC4_UNORM (80) | Skin coverage from `head_sk` or face color, with fine detail from face color |
| `face_164835_0_0_normal.dds` | BC5_UNORM (83) | Existing face bump or normal map only |
| `face_expression_164835_0_0_normal.dds` | BC5_UNORM (83) | Existing wrinkle or expression normal |
| `face_expression_164835_0_0_ambient.dds` | BC4_UNORM (80) | Supplied ambient or an estimate from the expression normal |
| `hair_164835_0_0_coeff.dds` | BC7_UNORM (98) | RGB mapped to (R, B, 255) with the coefficient mask in alpha |
| `hair_164835_0_0_color.dds` | BC3_UNORM_SRGB (78) | Hair color with its original alpha, usually `hair_cm` |

The reader checks the image channels as well as internal names to recognize reordered or renamed mod maps. Face and hair containers are processed independently. Ambiguous maps or corrupt data stop the affected player. You can still export the meshes by clearing **Export DDS textures**.

An existing face normal map, including a FIFA 14 bump, exports separately as `normal` in BC5_UNORM. The converter reads X and Y from red and green for standard maps, or alpha and green for detected DXT5nm maps. It converts each supplied mip level and fills missing smaller levels by averaging and renormalizing the vectors. It never generates a missing normal.

RX3 format 7 stores two unsigned BC5 channels. The converter preserves the supplied blocks and mip levels of `head_nm` and `head_wkl_nm` separately. An expression normal enables its companion ambient DDS. The generated grayscale estimate darkens converging normal slopes at three scales and leaves flat areas white. Use **Replace** to supply a matching ambient instead. No expression maps are synthesized when the expression normal is absent.

Select a finished row to see which source the converter used for skin coverage. **RX3 specmask** uses the red channel of `head_sk` because blue can carry other data in FIFA 16. **Generated specmask** estimates coverage from the cheeks, forehead and neck on the shared FIFA UV layout. Both paths use face color to darken dense hair and extract pores and stubble with a two-scale high-pass filter. Where compression or smoothing has erased the skin texture, the filter adds a repeatable pattern of fine dark dots on light gray skin. The filter works at up to 1024 × 1024 and preserves the resolution of larger supplied masks. Check unusual UV layouts, facial hair and painted highlights in game.

### Hair masks

The hair color and coefficient maps have separate alpha channels. The converter keeps hair color transparency and moves the original coefficient blue channel to green. The exported coefficient blue channel stays white (255). Select a completed row to see how its coefficient alpha was produced.

- **RX3 coeff mask** keeps the supplied coefficient alpha and its existing mip levels, subject to BC7 compression.
- **High Pass coeff mask** means the source alpha was entirely black or white. The converter reads the underlying hair RGB, including transparent pixels, scales it to the coefficient resolution and applies a high-pass filter to bring out strand detail. The generated grayscale mask approximates the FC 26 reference.

DDS files have DX10 headers and full mip chains down to 1 × 1. Compatible face color and hair color blocks are copied directly. Missing hair color mip levels are filtered in linear light with alpha averaged separately. A supplied BC7_UNORM coefficient DDS with a full mip chain and an existing mask can pass through unchanged. The BC7 encoder uses the NumPy version bundled with Blender. No external texture tools are required.

## Conversion settings

| Source | Auto detection | Y translation | Head scale |
| --- | --- | --- | --- |
| FIFA 14 | One eye UV layer, 4u8 bone indices | −0.02787 m | 1.055041116 |
| FIFA 15 | One eye UV layer, 4u16 bone indices | 0 | 1.055041116 |
| FIFA 16 | Two eye UV layers | 0 | 1 |

All source meshes use smooth shading. Older heads, source eye landmarks, hair, hair LOD and haircaps share the pivot (0, −0.05095, 1.7158) m. The FIFA 14 and 15 scale adjustment protects 214 vertices and scales 271 others progressively.

### FC 26 neck reconstruction

Single-player, batch and command-line conversions automatically fit the neck to the selected FC 26 head after source alignment. Leave **Default** enabled to use the included base head. For a custom fit, choose an FC 26 head FBX with all three rigged head LODs. Keep **XYZ offset** at zero for direct comparison with that reference. A nonzero offset moves all meshes together after reconstruction and leaves the skeleton in place.

The converter uses the verified UV and topology matches to find each neck vertex, even when the original 3D neck folds over itself. The standard LOD 000 has three regions.

| Region | Vertices | Rest position |
| --- | ---: | --- |
| Collar and lower neck | 324 | Exact world coordinates from the selected FC 26 reference |
| Upper neck and jaw transition | 161 | Smooth blend into the aligned player head |
| Remaining head | 2,672 | Aligned player coordinates |

The exact fit extends through 0.30 on the calibrated scale mask, before the first jaw controls. The converter keeps the original LOD 000 triangles, UVs and skin weights. Split copies of the same point follow the same match. Hair weights are sampled from the fitted head.

LOD 001 and 002 use their own reference geometry, UVs and skin weights. The converter interpolates the player's displacement on the reference surface and holds the neck fixed at each level. The bundled reference has 160 fixed points in LOD 001 and 77 in LOD 002. If a custom reference lacks a usable lower level, the converter simplifies the fitted head for that level and reports **Simplified missing head LODs**. Only levels supplied by the reference can match its coordinates exactly.

### Edited and overlapping head UVs

Two vertices can share a UV coordinate and still need different bone weights. The converter keeps the original head UVs and vertex positions intact during weight transfer. It separates recognizable mouth pairs by ±0.00001 on temporary projections. Extra copies of a split corner can share a match only when their 3D positions and UVs coincide.

1. The converter finds unique matches within 0.0005 UV units. When several vertices claim the same reference point, it sets all of them aside for further checks.
2. If at least 75% of the head has unique matches, nearby matched vertices guide the search for locally shifted UVs. For overlaps, the converter checks whether the mesh edges allow only one complete assignment for the group. Otherwise, each pair selected by connectivity must be the unique best match in both directions.
3. Each recovered match must lie within 0.02 UV units and agree with at least three matched neighbors.
4. If local matching stalls, the converter reconsiders the entire affected patch, including any earlier tentative matches. It searches for one-to-one assignments consistent with the original anchors and those same limits. Exactly one assignment must preserve the direction of every UV triangle in the patch. It must also preserve more mesh edges than every other viable assignment.

The extra check requires a consistent surrounding chart and reference triangles. It stops on conflicting evidence, ties, patches larger than 16 vertices or a search exceeding 20,000 states per head. In these cases the batch skips the affected player. The extra check runs only when the usual matching pass fails.

The neck mask uses the original 1/65536 grid and accepts one unique vertex within 0.0001 UV units of a missing point. If a custom reference lacks a usable neck layout, the converter checks the original source UVs in reference order.

### Eyes and hair

The converter replaces legacy eyes with both eye levels from the selected FC 26 reference. LOD 000 has 198 vertices and 320 triangles. LOD 001 has 42 vertices and 32 triangles. A custom reference without a complete compatible pair uses the bundled eyes and reports **Bundled FC 26 eyes**. Each eye has a single `Head` weight of 1.0 at both levels.

- The source eye surface supplies the position and size of each iris. After FIFA alignment, the converter samples the center and spans inside UV triangles. It applies separate corrections for FIFA 14/15 and FIFA 16 calibrated on Łukasz Fabiański.
- In the full RX3 converter, each FC 26 eye moves by translation alone. Both levels share that translation. LOD 000 adjusts only `UVChannel0` about each eye’s own tile center. The negative U tile stays separate. `UVChannel1` and both UV maps on LOD 001 retain their native values. The standalone [Eye Converter](#eye-converter) handles missing Frostbite levels separately.
- To update an older converter FBX, select the head mesh and keep the game set to **FC 26** for already aligned geometry. A compatible native FC 26 eye pair passes through unchanged. For raw legacy models choose the original FIFA edition. **Only Import .rx3** still loads the original meshes.
- If the converter cannot find a unique iris point or the requested size falls outside the sampling range, it reports an error for that player. Inspect the first eye UV layer and source game setting.

The add-on does not modify the game's shared eye texture. The measurements use UV landmarks. Verify the upper iris during blinking in game, especially after further conversion to FC 27.

Hair meshes receive a VColor1 byte color attribute on face corners.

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

Use Python 3.13 with `bpy==5.2.2` or `bpy==5.3.1` in a separate environment. Run integration tests in fresh processes. The fixture directory must contain the original 14, 15, 16 and 26 folders. Player test fixtures are excluded from Git.

```sh
python build_addon.py
python -m unittest test_files test_rx3 test_hair test_neck test_uv_match test_uv_patch test_sources test_textures test_eyes test_tools
python check_tools.py /path/to/fixtures-with-textures RX3_Face_Importer.zip
python check_frostbite.py RX3_Face_Importer.zip /path/to/heads/head_*.fbx
python check_frostbite_iris.py RX3_Face_Importer.zip /path/to/fabianski-17-25 /path/to/26/head_164835_0_0_mesh.fbx /path/to/new-results
python check_overlaps.py /path/to/fixtures --extended
python check_fabianski.py /path/to/fixtures
python check_loose.py /path/to/fixtures/16
python check_sources.py /path/to/fixtures-with-textures/16 /path/to/face_158023_0_0_0_0_0_0_0_0_textures.rx3 /path/to/new-test-output
python check_conversion.py /path/to/fixtures /path/to/new-output
python check_eyes.py /path/to/fixtures /path/to/new-eye-output
python check_neck.py /path/to/new-neck-output /path/to/head_52649_0.rx3 /path/to/head_52652_0.rx3
python check_batch.py /path/to/fixtures RX3_Face_Importer.zip
python check_upgrade.py previous.zip RX3_Face_Importer.zip
python check_restart.py
```

The geometry reader supports uncompressed PC RX3l. The texture reader also supports chunkzip v2 and DXT1, DXT3, DXT5 and BC5 rasters with power-of-two dimensions up to 4096. RX3b is unsupported. The reference needs a rigged head_mat mesh with matching UV topology and a Head bone. Neck calibration used Łukasz Fabiański's FIFA 15 and 16 models. Run `python calibrate_neck.py old/head_164835_0.rx3 new/head_164835_0.rx3` to reproduce the mask. Results on other topologies, common eye textures and in-game animations require separate validation. FC 27 morph export is outside this version.

The RX3 layout was studied using FIFA 3D Importer/Exporter 0.70.0a by Death GOD 7 and arti-10.
