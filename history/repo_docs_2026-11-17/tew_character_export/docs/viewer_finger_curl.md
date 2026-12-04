# Finger curl direction

The right hand's finger preset curled outward because `rig_hinges.py` used the
same cross-product orientation for both mirrored hands. A reflection reverses
the cross-product normal. Correcting the right palm normal makes its generated
finger axes point toward the same anatomical side of the palm as the left.

The viewer already applies the signed local axis once. The source correction is
in the hinge generator. The finger-curl preset uses index, middle, ring and pinky
segments `01` and `02`, at 40 degrees each. The left entries remain local Z+ and
the right entries become local Z-. The generator also corrects right thumb `01`,
but the current preset excludes thumbs.

Regenerate from the repository root with the existing venv active.

```powershell
python scripts/rig_hinges.py --glb out/sebastian_rigged_stored.glb --out rig/hinges_stored.json
python scripts/build_viewer.py
```

## Verification

Independent geometry checks evaluated every one of the 16 preset joints at
40 degrees. All eight right-hand segments move their next endpoint inward and
downward after the correction. Previously all eight moved upward. Seven of the
eight paired endpoint displacements mirror the left within `1.5e-7` map units.
The right ring `02` differs by `0.0006244`, consistent with the differing bind
position of its terminal joint.

A separate CPU skinning check posed all 16 joints in sequence on the actual
stored GLB. The corrected right fingertips move downward by 0.00551 to 0.00877
map units, replacing upward movement of 0.01977 to 0.02716. All 752 right-hand
vertices with positive weights on these finger joints change; all 816 left-hand
vertices retain exactly the previous result. The before/after close-ups were
rendered and visually inspected.

The geometry results and images are under the configured work folder at
`renders/finger_curl/verification.json` and
`renders/finger_curl/finger_curl_comparison.png`. The staged viewer hinge JSON
matches `rig/hinges_stored.json`. Original GLBs and `rig/hinges.json` were
preserved. Helper-rule and viewer manual rotation behavior are unaffected.

Refresh the viewer with Ctrl+F5 and choose **finger curl**. In the front camera,
Sebastian's right hand is on the right side of the image. Browser check on this
branch: all 16 preset finger joints turn 40°, the right entries use local Z-1,
and the right index tip moves inward/down like the left (left/right tip vectors
mirror across the character's midline).
