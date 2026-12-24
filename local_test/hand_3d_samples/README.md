# Synthetic 3D hand samples for testing

Local test fixtures only. Not clinical examples and not committed model assets.

All variants share the same clean hand (generated here from
`local_test/hand_samples/hand_back.jpg`) and the same painted patch location
and size on an existing 3D model. Only the painted colours differ. Burns were
painted into the GLB texture atlas at the palm UVs:

| File | Appearance painted | Expected triage |
| --- | --- | --- |
| `hand_clean_sample.glb` | untouched | flag `none`, severity `none` |
| `hand_burn_first_degree_sample.glb` | diffuse pink-red, no blisters | flag `possible`, severity `moderate` |
| `hand_burn_second_degree_sample.glb` | red base with pale blister domes | flag `possible`, severity `severe` |
| `hand_burn_third_degree_sample.glb` | near-neutral char centre, grey eschar, red rim | flag `possible`, severity `severe` |
| `hand_burned_sample.glb` | earlier mixed severe patch | flag `possible`, severity `severe` |

Upload any file in Hand 3D → **3D input** to test burn estimation + glow.
Severity is a colour heuristic; it does not prove burn depth.
