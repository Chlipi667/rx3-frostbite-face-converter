# Changelog

Each release lists changes since the previous tag. Empty categories are omitted. The first two versions were reconstructed from development history.

## v0.15.3

### Added

- **Converter** and **Tools** tabs in the Blender sidebar. Switch between them without losing the player queue or export settings. Each tool works independently and has a shortcut to its last output folder.
- **Specmask Generator** creates a BC4_UNORM DDS from a face color image or a face texture RX3, even if the RX3 already contains a specmask.
- **Coeff Mask Generator** replaces the coeff alpha channel with a High Pass mask from hair color, including RGB detail behind transparent pixels. Use two images or a hair texture RX3 containing both maps. The BC7_UNORM output keeps the RGB channel order of loose files by default. **Legacy coeff RGB** applies the older FIFA channel conversion, which is automatic for RX3. Both texture tools include mipmaps and save numbered copies beside the inputs to protect existing files.
- **Eye Converter → Head FBX** updates one or more complete FIFA 17 to FC 25 heads for the next step in FIFER. Select the FBXs directly. The tool detects the player and eye LODs, preserves the head meshes, weights, UVs and skeleton, and saves each complete FBX under its original filename in a sibling `converted` folder. Repeat exports use `converted/var_1`, `var_2` and so on. Invalid files are reported individually so other players can still export.
- **Other file** accepts RX3, FBX, OBJ, GLB and glTF inputs, including loose eyes. **Scene** updates the visible or selected pair, keeps hidden originals and supports Undo. A detailed pair is sufficient. **Only Import .rx3** records the source edition for automatic alignment in Scene mode.

### Changed

- The full converter and Eye Converter now fit native FC 26 eye meshes to the iris position and size measured separately for each eye. The 3D surfaces keep their original scale. LOD 000 uses player-specific UVChannel0 adjustments, the FC 26 UV tile layout and the reference UVChannel1. Both eye LODs have two UV maps and a single `Head` weight of 1.0 per vertex.
- Compatible FC 26 eye pairs pass through unchanged. Previously converted heads with legacy eyes can be processed again in their existing Frostbite coordinates. If a custom reference lacks a complete eye pair, the tool uses the bundled FC 26 eyes and reports the substitution.
- Folder scans skip generated eye FBXs and heads under `converted`. Original coeff files take priority over generated masked copies.

### Fixed

- Original FIFA 17–19 eyes now use the correct UV scale. Detection distinguishes the original 11 × 6 UV grid from previously scaled exports to avoid undersized irises.
- Explicit LOD names take priority over triangle counts, including two equally detailed eye meshes and older material suffixes. Opening the same player in Blender no longer changes the incoming LOD numbers. Unbound eyes can reuse the head's armature.
- When a Frostbite head lacks eye LOD 001, the tool uses the lower reference mesh at its own rest position. Only the bundled fallback receives a correction to its central UV islands. Compatible supplied lower levels and custom references retain their maps.
- Modded eyes with a shortened UV island can use a smaller symmetric measurement on the affected axis. The iris center stays fixed. Missing UV coverage and overlapping triangles with conflicting 3D positions now produce distinct errors. Ambiguous fits still stop safely.

### Removed

- Fixed eye UV multipliers, duplication of the legacy UV layer for missing eye maps and decimation of the legacy mesh to produce eye LOD 001.

### Tests

- Added reimport checks for eye geometry, UVs, rigging, full head preservation and repeated exports, plus tests for standalone masks, missing LODs, clipped UVs and ambiguous overlaps. The Fabiański comparison records per-eye position and size measurements for FIFA 17 to FC 25 against FC 26 in CSV. See [validation results](VALIDATION.md).

## v0.13.0

### Added
- **Source files** shows each FC 26 destination alongside the original folder. Review RX3 members, assign individual inputs, add players and edit IDs before single-player or batch conversion.
- The scanner accepts loose DDS, PNG, TGA, HDR, JPG, JPEG, BMP, TIFF and EXR textures and compatible FBX, OBJ, GLB and glTF meshes.
- Face normals and expression normals can be exported separately as BC5 DDS files. An expression normal includes a supplied or estimated BC4 ambient map.
- Automatic FC 26 neck reconstruction uses the selected reference in single-player, batch and command-line conversions. The collar and lower neck match the reference in world space, with a smooth transition to the player's jaw.
- New tests cover source assignments, loose assets, texture channels, UV overlaps and exported neck positions on all three levels. See the [validation results](VALIDATION.md).

### Changed
- Head LOD 001 and 002 use their own reference geometry, UVs and weights when available. They inherit the converted player's facial shape. The export status identifies any missing levels generated by simplification.
- Hair and haircap weights use the fitted surface. The shared XYZ offset still applies to every mesh after fitting.
- A full export includes the head, haircap, face color, specmask, hair color and coeff. The list identifies each substitute in advance. Hair geometry, face normal and expression maps depend on available inputs. FBX-only export remains available.

### Fixed
- Displaced neck vertices follow the verified skinning correspondence, including split source corners and edited UVs. Local corrections reduce folds around the eyelids on lower LODs.
- Interacting UV overlaps can be resolved by checking alternative assignments against triangle winding and neighboring edges. Conversion stops when the evidence conflicts or more than one assignment remains viable.
- Rounded OBJ UV coordinates can identify a shared mouth pair within one millionth of a UV unit when the assignment is unique on both sides.

## v0.11.2

### Fixed
- Modded heads with overlapping UVs at distinct 3D positions can now receive separate FC 26 bone weights. The converter checks nearby mesh connections when local UV shifts alone cannot identify a match. It leaves the original head UV layers untouched.
- Split corners with identical positions and UVs now contribute all their edges to matching. Neck protection uses the reference match for each copy.

### Added
- Tests cover overlapping UVs, multiple vertices claiming one reference point, reordered vertices, split corners in edited patches and ties that must stop conversion.

## v0.11.1

### Fixed
- Hair coefficients now export as BC7_UNORM (DXGI 98) with a separate alpha mask. Hair color exports as BC3_UNORM_SRGB (DXGI 78) with its original transparency. Missing hair color mip levels use linear-light RGB filtering and linear alpha averaging.

### Added
- A High Pass fallback generates coefficient alpha from unmasked hair RGB when the original coefficient alpha is entirely black or white. The conversion result identifies the mask source.
- A NumPy BC7 encoder with independent color and alpha indices, plus tests for block decoding, channel mapping, mask generation and mip levels.

## v0.11.0

### Changed
- Batch, single-player and CLI exports now use `ID/var_0/`, `ID/var_1/` and so on. Each conversion reserves the first available folder and reports its path. Every variant keeps the same FC 26 filenames with fixed `_0_0_` fields.
- Both generated and RX3-based specmasks use a two-scale high-pass filter on face color to bring out pores and stubble. The filter fills in lost pores on smooth skin with a repeatable pattern of dark dots. Skin stays light gray and dense hair is black. Color detail is sampled at up to 1024 × 1024.

### Fixed
- Hair coefficient DDS files now have a white blue channel at every mip level for both black and white source green channels. Source red stays in red and source blue moves to green.

### Added
- Tests cover variant allocation and rollback, all eight filenames, skin detail on different complexions, supplied mask resolution and the blue channel on supplied and generated mip levels.

### Removed
- Timestamp suffixes on new exports. Existing files are left in place.

## v0.10.2

### Changed
- Existing face normal maps now export as BC5_UNORM (DXGI 83). The exporter stores X and Y from red and green, or alpha and green for DXT5nm. It converts supplied mip levels and renormalizes vectors when filling missing levels. Faces without a normal map still export without one.

### Added
- Tests for BC5 block layout, channel values, packed DXT5nm normals and supplied mip levels.

## v0.10.1

### Added
- Tests for optional DXT1, DXT3 and DXT5 normals, including unnamed packed normals. The upgrade check now compares the active add-on version with the installed ZIP.

### Fixed
- Existing face bump and normal maps now export as `normal_ID_timestamp.dds` alongside the other maps. The converter keeps the source compression, alpha and supplied mip levels. It generates no normal when the source has none.
- Normal export leaves both existing and generated specmasks unchanged.

## v0.10.0

### Added
- Face and hair texture export for PC RX3l and chunkzip v2 containers. The four DDS outputs use DX10 headers, full mip chains and the FC 26 formats listed in the [README](README.md#dds-textures).
- Recognition of renamed and reordered texture maps using their channels. Existing FIFA 15 and 16 skin masks use red for BC4. Missing masks are estimated from face color. Bump and normal maps are skipped.
- Hair coefficient conversion to (R, B, 255 − G) and preservation of hair color alpha.
- An **Export DDS textures** checkbox, explicit RX3 texture fields for single-player conversions and equivalent CLI options.
- Tests for compressed and modded RX3 containers, BC block conversion, DDS formats, generated masks and file collisions.

### Changed
- Matching textures export by default alongside the three FBX files. A player's FBX and DDS files share one timestamp and ID folder. Existing mesh-only sets remain supported.
- The batch detail line reports the number of DDS files and the source of the specmask.

## v0.9.0

### Added
- Local UV matching for edited head patches using neighboring vertices. The same mapping guides neck protection without rewriting the source UVs.
- Regression tests for hair buffer order, duplicate triangles, displaced UVs, per-player folders and upgrades from both previous packages.

### Changed
- All three FBX files now go into an ID subfolder. Multiple variants keep their distinct timestamps in the same folder.
- The single `RX3_Face_Importer.zip` installer uses the former Recovery module name. Disable the old standard add-on before upgrading.

### Fixed
- Import and conversion now recognize reversed hair and haircap buffers in named RX3 files.
- Repeated hair triangles no longer block Blender validation. Opposite-facing triangles retain their own vertices and UVs.
- Coincident split head vertices can share a unique reference weight assignment while retaining both vertices.

### Removed
- The separate `RX3_Face_Recovery.zip` download.

## v0.8.0

### Fixed
- Small UV shifts in modified FIFA 14 and 15 heads no longer cause false neck mask failures. A unique match within 0.0001 UV units can recover a missing mask point without editing head UVs.

### Added
- Distinct errors for missing and ambiguous neck UVs, plus regression tests for shifted points, the tolerance boundary and vertex reuse.

## v0.7.3

### Added
- Recovery ZIP with a separate module name for installations affected by a cached `rx3_face` namespace. See [recovery instructions](README.md#recovery-after-add-on-missing).
- Tests for saved preferences, loading in a fresh process, and installing alongside an incomplete legacy directory.
- This changelog and a build script for both packages.

### Changed
- Both ZIPs are rebuilt from source and the bundled base head on each build.

### Fixed
- Prevented simultaneous registration of two copies of the converter. Recovery bypasses an incomplete legacy module. It cannot restore files removed outside Blender.

## v0.7.2

### Added
- Sidebar-only RX3 import button, action tooltips and help icons for the three sections.

### Changed
- Moved Single player above Convert selected and set the add-on author to Chliper.

### Removed
- File menu entries for RX3 import and FC 26 conversion.

## v0.7.1

### Added
- Bundled FC 26 base head for both single and batch conversions.

### Changed
- Default loads the bundled FBX automatically. Clear it to select a custom file.

### Removed
- The preference for a separate local default FBX.

## v0.7.0

### Added
- Viewport sidebar, recursive player discovery, edition detection in the queue, batch conversion and reference selection.
- Timestamped filenames with collision handling for repeated exports.

### Changed
- Nearest Face Interpolated became the default hair transfer method.
- Switched the README to English.

### Removed
- The restriction on output folders containing earlier exports.

## v0.6.0

### Added
- FIFA 14 Y correction, shared scaling of older models and UV-based neck protection.
- FIFA 14 and 15 detection using bone index formats.

### Changed
- Eye UV multipliers to 1.66667 for FIFA 14/15 and 0.75 for FIFA 16.

## v0.5.2

### Fixed
- Reloaded submodules when updating the add-on in the same Blender session.
- Applied smooth shading to all source meshes before conversion.

### Added
- FC 26 preview names, matching hair LOD discovery and a versioned conversion command in the Import menu.

## v0.5.1

### Changed
- Applied one shared XYZ offset to all meshes and LODs.

### Removed
- Separate eye position and UV offset controls.

## v0.5

### Added
- FC 26 mesh names, eye conversion, lower head and eye LODs, hair LOD import and smooth shading.
- Support for haircaps without a main hair mesh.

## v0.4

### Added
- Nearest Edge Interpolated and Nearest Face Interpolated hair transfer options.

### Changed
- Used Blender defaults for VColor1.

## v0.3

### Added
- FC 26 conversion with UV-based weight transfer, mouth overlap handling, armature binding and FBX export.

## v0.2

### Changed
- Legacy import keeps geometry and UVs for conversion.

### Removed
- Import of source vertex groups and color attributes.

## v0.1

### Added
- Initial PC RX3 reader and Blender importer for geometry, UV layers, weights and packed color channels.
