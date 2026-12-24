# Changelog

Each release lists changes since the previous tag. Empty categories are omitted. The first two versions were reconstructed from development history.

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
