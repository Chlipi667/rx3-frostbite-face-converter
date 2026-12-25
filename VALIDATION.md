# Validation for v0.13.0

## FC 26 neck fit

Tests ran in Blender's Python module 5.2.2 LTS and 5.3.1 with the default base head and zero XYZ offset. The two supplied FIFA 16 models each have 3,157 vertices in LOD 000. The largest distance from a matched neck point to its target was 83.909 mm for 52649 and 144.837 mm for 52652 before conversion.

| Head level | Fixed vertices per player | Maximum error before export | Maximum error after FBX reimport |
| --- | ---: | ---: | ---: |
| LOD 000 | 324 | 0 mm | < 0.000265 mm |
| LOD 001 | 160 | 0 mm | < 0.000265 mm |
| LOD 002 | 77 | 0 mm | < 0.000265 mm |

`check_neck.py` compares the live mesh with reference coordinates in world space, then reloads the exported file. It checks the LOD 000 triangle indices and the positions of all 2,672 vertices outside the correction area. The 161 vertices in the transition band intentionally blend into the player's aligned head and are excluded from the fixed-point totals. The lower-level measurement locates the neck using the closest reference surface point and triangle areas.

Both heads also passed with the separate FC 26 Fabiański reference, which has 324, 161 and 77 fixed points. With a custom reference containing only LOD 000, that level matched and the status reported the two simplified levels. A texture-only job retained the selected reference's geometry.

## Regression tests

Both Blender versions passed 57 unit tests, installation, restart, source selection, loose formats, 30 UV overlap cases and the earlier 15 full player conversions. The release installer also passed in-session upgrades from v0.11.1, v0.11.2 and the v0.13.0 development build. The FIFA 14, 15 and 16 fixtures passed with and without a shared XYZ offset. The edited UV fixture for 10049 passed separately.

Across the 15 earlier sets, the comparison with 0.12.0-dev covered 45 FBX files and 60 DDS files. LOD 000 kept the same head weights, UVs and vertex coordinates outside the fit region. Eye meshes stayed identical. Hair, hair LOD and haircap retained their geometry and UVs. Their weights can change because transfer uses the fitted surface. All DDS files were byte-identical.

On the 17 sets with the bundled reference, no triangle in the corrected neck region or either lower head level reversed orientation relative to its reference. This check compares triangle normals on the same vertex indices. The final conversion in FIFER, animation and the body seam in game still need manual verification.

# Earlier validation for v0.12.0-dev

The installed add-on was tested with Blender's Python module in 5.2.2 LTS and 5.3.1. Both versions passed 53 unit tests, installation, upgrade from 0.11.3-dev, restart, batch processing and all 30 original UV overlap tests. The 15 previous sets retained their positions, weights and UV channels across 45 FBX files. The 60 DDS outputs were byte-identical to 0.11.3-dev.

## Editable sources and expression maps

The test used the supplied player 158023 texture RX3. The scanner identified four members. The separate head, eyes, hair and hair textures for the full conversion test came from the FIFA 16 Fabiański fixture. Those assets are excluded from the five-map sample and the source archive.

| Assignment | Source | Output | Verification |
| --- | --- | --- | --- |
| Face color | head_cm | BC1 sRGB | 1024 × 1024 |
| Specmask | head_sk and head_cm | BC4 UNORM | 1024 × 1024 |
| Face normal | head_nm | BC5 UNORM | 11 original mip levels preserved byte for byte |
| Expression normal | head_wkl_nm | BC5 UNORM | 11 original mip levels preserved byte for byte |
| Expression ambient | Estimated from head_wkl_nm | BC4 UNORM | 1024 × 1024 with 11 mip levels |

All five maps were byte-identical between Blender versions. The output folder contained ten files with the complete test set. Removing the regular normal and hair geometry left eight files, including the expression pair and the separate haircap. Supplying an existing BC4 ambient preserved all its data. Clearing the sources returned six fallback outputs. The original source RX3 was unchanged.

## Loose files

The tests read PNG, TGA, HDR, JPG, JPEG and DDS. A 33 × 25 image verified the orientation of the top and bottom rows, odd-sized mip levels, and RGB values under transparent pixels in PNG and TGA. The geometry test exported a FIFA 16 head and eyes to FBX, OBJ, GLB and glTF, then converted each model back to FBX. On reimport, all 3,157 head vertices matched the clean RX3 result with identical per-bone weights, positions within 0.000002 m and UVs within 0.000001 units.

See [development and validation](README.md#development-and-validation) to rerun these tests. The fixture files stay outside Git.

## Manual checks pending

Review the new panel in the Blender desktop UI, including narrow sidebar widths. Check the expression ambient in FC 26 during facial animation. Its intensity and BC4 format are provisional because no original FC 26 ambient was provided for comparison. Inspect any generated scalp or neutral colors and replace them with a player's own assets where possible.

---

## Previous UV overlap validation for v0.11.3-dev

The UV overlap changes were first tested against v0.11.2. Automated checks used Blender's Python module in 5.2.2 LTS and 5.3.1. Manual inspection and FC 26 animation tests are pending.

## What failed

The four failures came from synthetic UV edits on the FIFA 15 and 16 Fabiański meshes. The original test covered ten batches per edition, including FIFA 14. Each batch copied the UV coordinates of 50 vertices to their respective neighbors, leaving the positions and triangle indices unchanged. Two batches stalled because too few adjacent vertices had already been matched. In two others, an earlier tentative match used a reference point that a different vertex needed. The converter stopped before transferring those weights.

## Checks on the four patches

The patch includes both adjacent edited vertices and competitors for the same reference points. The search starts from the original uncontested anchors. It considers every one-to-one assignment within 0.02 UV units that preserves at least three neighboring matches per recovered vertex. A search that reaches its limit cannot return a result.

| Edition and test | Vertices reconsidered | Viable assignments | Triangles checked | Assignments preserving winding | Preserved edges, best vs runner-up |
| --- | ---: | ---: | ---: | ---: | ---: |
| FIFA 15, 1 | 4 | 9 | 15 | 1 | 12 vs 10 |
| FIFA 15, 9 | 8 | 4 | 39 | 1 | 36 vs 32 |
| FIFA 16, 1 | 10 | 29 | 38 | 1 | 41 vs 38 |
| FIFA 16, 5 | 10 | 32 | 43 | 1 | 45 vs 42 |

For each patch, the unique assignment that preserved the winding of every triangle also preserved the most mesh edges. Every other viable assignment reversed or flattened at least one triangle. The solver has no access to the original UVs of the edited points or the expected weights. The test harness keeps the clean mapping for comparison.

For the four cases, separate temporary RX3 copies were edited directly in the UV buffer and converted using the installed ZIP. After FBX reimport, the LOD 0 positions and per-bone weights of all 3,157 head vertices exactly matched the unedited v0.11.2 exports in both Blender versions. Each output retained the 50 edits. The recovery changes the correspondence used for binding. It does not repair texture distortions already present in an edited UV layer.

## Reproduction

Use the unmodified FIFA 14, 15 and 16 fixtures in their numbered directories. The meshes and textures stay outside the source archive.

```sh
python -m unittest test_files test_rx3 test_hair test_neck test_uv_match test_uv_patch test_textures
python check_overlaps.py /path/to/fixtures --extended
```

The original run uses seed 123. All 30 cases passed both on the synthetic projection and through the Blender binding code that discovers its own anchors. The extended run uses seeds 301 through 360 and compares the full vertex correspondence on 1,800 additional projected layouts. It recorded 1,791 exact matches and nine refusals. Seven had inconsistent local winding, one exceeded the patch size limit, and one lacked a unique result confirmed by both checks. No accepted mapping differed from the clean baseline.

Both Blender versions passed 47 unit tests. On the 15 earlier conversion sets, all 45 FBX files kept the same positions, bone weights and UV channels as v0.11.2. All 60 DDS files were byte-identical.

## Limits and manual checks

These are controlled tests with a known correspondence. An arbitrary mod can change the underlying topology, the UV chart or even the initial anchors. The two checks reduce uncertainty and cannot prove that every possible mod has the intended rigging.

For manual verification, inspect the tongue, ears and facial deformation with the head rig in Blender. In FC 26, compare neutral and animated poses with known working heads, check the neck seam and switch LODs. Include real modded faces with overlapping UVs.
