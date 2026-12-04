# Metal check and magenta test (2026-11-22)

Target: `pl0000_tools_metal_c_ng`, Inner_Recesses (chapter 5). All work was
read-only on the live install; the sandbox self-test installed and uninstalled
copies only.

## 1. Tint recipe used in the failed confirmation

`scripts\make_accessory_tint.py`, alpha **0.75** over the original diffuse:

| category | tint colour | submeshes |
|---|---|---|
| `fittings` | (80, 200, 230) cyan | `m_metal5`, `m_metal__mt` (buckle frame, clasp hooks, badge area) |
| `belt_buckle` | (230, 60, 200) magenta | `m_vest_metal__nvm`, `m_vest_metal_damage__dvm` |
| `holster_ring` | (255, 150, 30) orange | `m_ring__rm` |

Mask counts on Inner_Recesses (default allow-list, pl0003 included):

| area | pixels |
|---|---:|
| `fittings` | 227,702 |
| `belt_buckle` | 17,383 |
| `holster_ring` | 4,980 |
| selected mask | 250,065 |
| excluded (em1300 / np00xx_01xx) | **41,990** |
| pl0003 ring (now included) | 4,980 |

Map: `accessory_install\metal_check\metal_mask_labelled.png`
(red = excluded, blue outline = pl0003 ring; categories and counts in the
legend). Note the **badge sits inside the red excluded area**: the default mask
does not tint it. That is one reason the badge looked plain.

## 2. Render from the patched Inner_Recesses decode

The character exporter normally resolves this material to
`Losing_Grip_on_Ourselves`. For this check it was forced to Inner_Recesses by
copying the vmtr files to a sandbox root and removing the
`pl0000_tools_metal_c_ng` line from every atlas except Inner_Recesses; the
patched Inner_Recesses `.pages` was the tint build. `vt_materials.json` then
recorded:

```
characters/pl/pl0000/model/texture/pl0000_tools_metal_c_ng
  atlas Inner_Recesses  x 15360  y 10080  w 960  h 480
```

Renders (stock above, patched below):

- `accessory_install\metal_render\renders\compare_views.png` — full body.
- `compare_belt.png` — belt/holster.
- `compare_buckle_badge.png` — buckle frame, hooks and badge.
- `compare_holster_hip.png` — back holster loop/ring.

What the renders show:

- buckle frame and clasp hooks take the cyan tint;
- the back loop takes the tint;
- the **badge stays silver** because it is in the 41,990 excluded px;
- `m_vest_metal` takes the magenta tint (visible as a magenta rectangle on the
  back belt).

The CPU renderer paints the diffuse, so it shows the tint more strongly than
the game does. The game result is spec-dominated (next section).

## 3. Why a diffuse tint is weak on this material

Extracted Inner_Recesses decl
`generated/decls/material/characters/pl/pl0000/model/texture/pl0000_tools_metal_c_ng.decl`:

```
lppalbedoprogram      lppalbedocharacterwithspec
diffusemap            "characters/pl/pl0000/model/texture/pl0000_tools_metal_C_NG"
bumpmap               "characters/pl/pl0000/model/texture/pl0000_tools_metal_N_NG"
specularmap           "characters/pl/pl0000/model/texture/pl0000_tools_metal_S_NG"
powergloss            105.000000
newspecularscale      1.000000
specularfresnel       1.000000
envmapstrength        1.000000
envmapcharacterambientstrength 0.650000
envmapspecularstrength 1.250000
fresnel_reflection    1.000000
speculartint          { 0.990000, 0.760000, 0.440000, 0.0 }
metalness             0.850000
usepowerfrommaterialmap 1.000000
materialtype          1.000000
```

Decoded slots over the selected mask (mip 0):

| plane | value |
|---|---|
| diffuse RGB mean | (86.2, 86.8, 83.7) — dark grey |
| specular R mean | **136.95 / 255** (range 0-255) |
| power/gloss G | 54.0 |
| normal | (128, 125, 238) |

Interpretation: the program is `lppalbedocharacterwithspec`, metalness 0.85,
specular tint warm (0.99, 0.76, 0.44), powergloss 105, envmap specular strength
1.25. The visible metal colour is dominated by the specular/environment term;
the diffuse is dark grey and contributes little under the green chapter grade.
A 75 % diffuse tint is therefore expected to read as a weak colour shift, not a
solid repaint. The magenta test removes the ambiguity by making the diffuse
saturated.

## 4. Chapter

`Inner_Recesses` is **chapter 5** (the KB also records the 2,931-file
Inner_Recesses player batch as the chapter-5 load).

## 5. Magenta test

Profile: `profiles\accessories_magenta.example.json`.

- Metal source: `accessories\export\pl0000_tools_metal_c_ng_magenta.png`,
  solid (255, 0, 255), 960x480.
- `include_other_characters: true` **for this test only**, so the mask is the
  full selected 250,065 px (badge and ring included; em1300/np00xx pixels also
  become magenta).
- Leather keeps the previous tint (`pl0000_tools_c_ng_tint.png`).
- `common` + `Inner_Recesses`; clothes + damage C included.
- The metal edit exists only in Inner_Recesses, so it is installed for ch5 only.

Build (with the atlas-aligned mask fix):

| file | original -> patched size | records | patched sha256 |
|---|---|---:|---|
| `common_vmtr.pages` | 3,547,940,032 -> 3,563,636,352 (+15,696,320) | 3,041 | `8921935409b3c6988ed2e0b18446b7b890597b0d06032f6c5f94ac8cf9c43901` |
| `Inner_Recesses_vmtr.pages` | 2,628,899,840 -> 2,629,045,504 (+145,664) | 46 | `f54f4827ca539365ac0bec7dffd4b130132f2eb49aa056822bc6c251983dc256` |

Metal mask 250,065 px, excluded 0 (test override). Metal verify: inside target
27.18 dB / max 110, outside original 26.50 dB / max 114 — the low PSNR is the
hard magenta boundary, expected for the test. Neighbour own-art max remains
<= 12 (same encoder behaviour as before). Common is byte-identical to the tint
build.

Sandbox self-test: PASS — build, install, status, leftover restore temp,
locked-target refusal, uninstall, both originals restored. The ch5 reverse
delta is 2,649,880 B.

Commands (user only; live must be stock first):

```text
cd tew_texture_import
.venv\Scripts\python scripts\install_mod.py uninstall
.venv\Scripts\python scripts\install_mod.py preflight --profile profiles\accessories_magenta.example.json --game-root <GAME_ROOT>
.venv\Scripts\python scripts\install_mod.py install   --profile profiles\accessories_magenta.example.json --game-root <GAME_ROOT>
.venv\Scripts\python scripts\install_mod.py status
```

Uninstall restores `b24681fc…` and `54289fd4…`.

## 6. Installer hardening

- Every target is checked before any swap with
  `CreateFileW(GENERIC_WRITE|DELETE, share all)`: a game holding the atlas
  without `FILE_SHARE_DELETE` fails this probe (WinError 32), and the installer
  refuses up front with "close the game" before writing a temp or backup.
- Install writes all temps first, then swaps. A failure rolls back this run's
  patched files; backups are kept until the target is verified original, and
  the manifest stays `partial` so a rerun completes the job.
- Uninstall preflights all targets, skips files already original, keeps backups
  until every target is verified original, and only then deletes them. A
  leftover `.acc.restore.tmp` is reported by `status`; uninstall uses it when
  its sha is the original, otherwise it restores from the backup.
- Self-test now includes a deliberately locked target (sandbox only): the
  uninstall refuses with the "close the game" message, leaves both targets
  patched, then succeeds after release; it also seeds a leftover restore temp
  and proves status flags it and uninstall finishes.
