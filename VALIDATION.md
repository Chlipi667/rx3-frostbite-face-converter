# Validation for v0.15.3

The release passed 74 unit tests on both Blender Python 5.2.2 LTS and 5.3.1. The installer passed clean installation, restart, recovery with a leftover legacy folder and upgrades from v0.13.0 and the v0.15.3 test build. Switching tabs preserved the scanned queue. The tools ran with an empty output directory setting and were unavailable during batch conversion.

The nine FIFA 17 to FC 25 comparisons produced the same measurement CSVs as the final test build with both references. The full RX3 batch of 15 players and variants retained identical positions, weights and UVs across 45 FBXs and byte-identical contents across 60 DDS files compared with that build. The [README](README.md#development-and-validation) lists the commands. Test player files are excluded from the repository.

## Standalone tools

| Test | Result |
| --- | --- |
| Specmask from face color | The RX3, loose DDS and PNG tests produced BC4_UNORM with mipmaps. The loose results matched the shared generator byte for byte. |
| Coeff from hair color and coeff | On the supplied 164994 DDS files, the mean absolute difference between the calculated High Pass mask and the decoded BC7 alpha was 1.03 out of 255. All three RGB channels had mean absolute errors below 1. |
| Output protection | Repeated writes created numbered files and preserved earlier results. Simulated export failure removed the partial copy. |
| Eye Converter on 15 head RX3s | Three Fabiański editions and 12 modified heads produced exactly the same reimported eye positions and UVs as the full converter. |
| Eye Converter on 15 older FBXs | The v0.13 head files retained their three head LODs. Eye positions differed from the corresponding full RX3 conversions by less than 0.0003 mm per axis. The maximum absolute UV difference was below 0.000007. |
| Head preservation | Reimporting the updated 176264 FBX preserved head UVs and weights exactly at all three LODs. The largest head coordinate change was under 0.0004 mm. |
| Scene and file inputs | Both modes passed for FIFA 14, 15 and 16. The tests also covered native FC 26 eyes, a missing LOD 001, standalone OBJ and GLB eyes, a custom FC 26 reference, original rig reuse, hidden backups and a conflicting object name. A hair-only FBX failed without adding objects. |

## Complete head FBXs

The file picker operator processed 26 complete heads. The set covered 15 earlier converter FBXs with legacy eyes, ten original Fabiański heads from FIFA 17 through FC 26 and one previously converted FC 25 head. Each test started with a copy of the input already open in the scene. The tests compared each source to a fresh import of its output in `converted`.

- All supplied head LODs retained their object names, triangles and bone hierarchy. The largest change to a head coordinate was 0.000306 mm. The tolerance for weights and UV components was 0.000001.
- All 26 outputs had exactly two eye meshes, 320 and 32 triangles, both UV channels and a single Head weight of 1.0 per vertex. Each pair used the head's skeleton.
- Additional generated fixtures covered equally detailed LOD 000 and 001 meshes in reverse order, a missing LOD 001 and eyes with no original armature binding. The same selection included an eyes-only FBX and one missing LOD 000. The tool skipped those two and wrote all three valid heads.
- The source files and scene selection survived. Repeating the operation kept the first result and its filename, placing the next copy in `converted/var_1`.

## Fabiański from FIFA 17 to FC 25

The installed add-on processed all nine original head FBXs twice, first with the bundled base head and then with Fabiański's FC 26 FBX as the custom reference. Blender's Python modules 5.2.2 LTS and 5.3.1 produced identical measurement CSVs. The original FC 26 player file supplied the comparison target for both runs.

The measurements below are maximum absolute errors across the two eyes using **Default**. The baseline is the first development build with the complete head file picker, before the FIFA 17–19 and missing LOD corrections. Each size error is the larger of the horizontal and vertical span errors. The center error is a 3D distance. All measurements are in millimeters, rounded to four decimal places.

| Source | Eye LOD | UV radius | Baseline size error | v0.15.3 size error | Baseline center error | v0.15.3 center error |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| FIFA 17–19 | 000 | 0.15 | 2.7118 | 0.0030 | 0.0010 | 0.0010 |
| FIFA 20–FC 25 | 000 | 0.15 | 0.0016 | 0.0016 | 0.0112 | 0.0112 |
| FIFA 17–20 | 001 | 0.10 | 3.6713 | 0.0265 | 5.8220 | 0.1246 |
| FIFA 21–FC 25 | 001 | 0.10 | 0.0000 | 0.0000 | 0.0003 | 0.0003 |

### What changed

- FIFA 17–19 had 132 vertices and 200 triangles. Their UVs matched the raw FIFA 16 pair. Earlier converter FBXs had already applied a 0.75 factor. The detector checks the 11 × 6 grid on UVChannel1 and the extent of UVChannel0 on each side before using source radius 0.20 for a target radius of 0.15. A heavily edited map may fall outside these checks.
- FIFA 20–FC 25 had 198 vertices and 320 triangles on LOD 000. All positions and both UVs matched the FC 26 original after matching vertices. A different choice of diagonals changed 118 triangles, explaining the small difference in interpolated iris centers. These native surfaces were preserved.
- FIFA 17–20 contained only the detailed level. The bundled lower mesh has its own rest position and a shorter central surface. The tool keeps its vertices and UVChannel1 intact. It scales only the central UVChannel0 islands around (0.5, 0.5) by 1.004 horizontally and 0.735 vertically. These rounded factors average the two eyes' fits at radius 0.10 against the original lower level shared by FIFA 21–FC 26. The player's custom FC 26 reference reduced the missing level's center error below 0.001 mm and retained both native UV maps.

### Measurement limits

The test reimports each saved FBX and independently interpolates points on UVChannel0 triangles in world space. LOD 000 uses U = −1.5 and 0.5. Both LOD 001 eye centers use U = 0.5. All use V = 0.5. The tested radii were 0.10, 0.15 and 0.20 on LOD 000, and 0.05, 0.075 and 0.10 on the smaller central island of LOD 001. Across all radii, maximum span errors with the bundled head were 0.136 mm on LOD 000 and 0.061 mm on LOD 001. The custom player reference brought both below 0.010 mm.

One player supplied the calibration and test cases. The measurements describe UV samples on the meshes. They cannot establish the exact visible iris edge or blink shading without the common texture and game renderer. FIFER and in-game rendering still need manual verification.

## Previously converted FC 25 head

The reported head contained two identical eye LODs, each with 132 vertices, 200 triangles and two identical UV maps. Both iris centers had a unique 3D position. In Blender UV coordinates, the positive-X eye reached V = 0.625 at most. The upper sample at V = 0.65 fell outside the mesh. The previous error grouped this case with conflicting hits.

The vertical measurement on that eye used a radius of 0.12 around V = 0.5 on both source and reference. The other three measurements retained radius 0.15. With the bundled reference, independent measurements on the reimported FBX produced the following results in millimeters.

| Eye | Axis | UV radius | Source | Calibrated target | Export |
| --- | --- | ---: | ---: | ---: | ---: |
| −X | Horizontal | 0.15 | 11.28204 | 11.47090 | 11.47091 |
| −X | Vertical | 0.15 | 10.89364 | 10.82011 | 10.82009 |
| +X | Horizontal | 0.15 | 10.77154 | 10.94507 | 10.94509 |
| +X | Vertical | 0.12 | 8.49973 | 8.47083 | 8.47085 |

Blender Python 5.2.2 LTS and 5.3.1 produced identical measurements. With both the bundled reference and a custom FC 26 reference, the calibrated center error was below 0.001 mm. The three head LODs retained their coordinates, topology, UVs and weights, and the original 317-bone hierarchy was preserved. The output eyes used 320 and 32 triangles, two UV layers and a single Head weight of 1.0 per vertex. The reference meshes passed the rigid translation check.

### Accuracy of the shorter measurement

For a control, we clipped the opposite eye of the same head and each eye of the UV-normalized FIFA 17–19 Fabiański meshes to V = 0.625 in memory. At the full 0.15 radius, the fitted height changed by 0.1191 mm on the opposite eye and at most 0.0497 mm on the Fabiański controls. Center and width differences stayed below 0.001 mm. These comparisons estimate sensitivity to clipping. The missing outer sample on the reported eye has no ground truth. The common texture, blink shading and FIFER output still require visual testing.

## FIFA 14–16 eye geometry and UVs

The same player, Łukasz Fabiański (164835), supplied the calibration and the comparison. The tests converted FIFA 14, 15 and 16 twice each, using the bundled FC 26 base head and his own FC 26 FBX. An independent calculation on the reimported FBX measured the center of UVChannel0 on each eye at U = −1.5 or 0.5 and V = 0.5. It measured 3D spans along U and V by interpolating points on the mesh. These are geometric measurements on a calibration player. The game texture and blink shader were unavailable.

| Reference | Largest center error | Largest span error at UV radius 0.15 | Largest span error at radii 0.10 and 0.20 |
| --- | ---: | ---: | ---: |
| Bundled FC 26 | < 0.0004 mm | < 0.0001 mm | < 0.136 mm |
| Fabiański FC 26 | < 0.0004 mm | < 0.0001 mm | < 0.0001 mm |

The old LOD 000 had 132 vertices and 200 triangles. The exported pair matches the selected FC 26 topology at both levels (198/320 and 42/32 vertices/triangles). Each eye retained its shape within 0.001 mm after FBX reimport. Its rigid translation matched between levels. UVChannel1 matched the reference on every face corner, as did both UV maps on LOD 001. All vertices carried one Head weight of 1.0.

## Calibration and limits

The sampling radius of 0.15 on the modern UV chart is a measurement convention. The actual texture boundary may differ. The source radii were 0.09 for FIFA 14/15 and 0.20 for FIFA 16, based on the previous UV multipliers. Each correction is the measured FC 26 center minus the aligned source center, and each scale ratio is the corresponding FC 26 span divided by the aligned source span. The FIFA 14 and 15 corrections are averaged. These values require more players for independent confirmation.

Test in the game with its shared eye texture. Check both eyes in a neutral pose, through a full blink, in side view and as the LOD changes. Repeat after any downstream conversion in FIFER. The measurements cannot confirm the rendered result in FC 26 or 27.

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
