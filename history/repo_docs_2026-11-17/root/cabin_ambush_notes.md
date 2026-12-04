# Cabin drop-in (chapter 6, `phase00`) — investigation notes

Goal: explain how the enemies that drop through the holes in the cabin are
routed to a specific hole.

## Encounter structure (from play observation)

| Phase | Droppers | Composition |
|---|---|---|
| Downstairs, start of 2nd section | 3 | not yet identified |
| 2nd phase (later in the section) | 4 | always 1 fat, 1 woman, 2 "normal" male |

So both waves are fixed in count. If the hole mapping is also fixed, there is
no runtime "choice" to find — the drop points are just authored per enemy.

## Map entities (all `phase00_`, loaded only in the cabin box)

Six `Volume_EnemyWrap` volumes — the holes:

| Entity | Origin (x y z) |
|---|---|
| `phase00_enemy_root_1` | -43872, 24184, 1192 |
| `phase00_enemy_root_2` | -44560, 25120, 1192 |
| `phase00_enemy_root_3` | -43240, 24872, 1280 |
| `phase00_enemy_warp_1` | -43264, 24920, 1319.2 |
| `phase00_enemy_warp_2` | -42712, 24280, 1319.2 |
| `phase00_enemy_warp_3` | -42944, 24568, 1351.2 |

`Volume_EnemyWrap` layout:

```
+0x500  bool                              touch
+0x508  idShortList<idEntityPtr<idEnemyBase>>  viaEnemyList
+0x518  targetCharacter_t                 targetCharacter  (0 player, 1 partner, 2 all)
+0x520  idShortList<idEntityPtr<idVolume>> invalidAreaList
+0x530  float                             invalidTargetDist
```

At rest: `touch 0`, `viaEnemyList []`. Only `root_1` resolved a non-null
`invalidAreaList` (`phase00_enemy_root_invalid_1_1`) on one load.

Cabin actors observed in the box:

- `phase00_gd_ai_enemy_common_em0000_village_00_turret_gun_1`
- `phase00_gd_ai_enemy_ph03_em0000_village_0000_turret_1/2/4`

(Those names are the runtime enemy entities bound to the drop spawns; exact
wave membership still to be confirmed.)

## Method

Read-only live inspector: `Command_console/inspect_ambush.py`.
Filters to the cabin box so the market/gatling/jumpoff area is excluded:

```powershell
python -u Command_console\inspect_ambush.py --watch "--box=-45000,23500,1100,-42000,26500,1800" --interval 0.5 --duration 1800 *> "%LOCALAPPDATA%\Temp\opencode\ambush_cabin.log"
```

Note the `--box=` form; a leading minus otherwise parses as an option.

Watched fields per poll: hole `touch`/`viaEnemyList`/`invalidAreaList`, actor
`isAmbush`/`info.inst`, instruction-entity `activateFlag`.

The watcher now caches the matching entity pointers and polls only those at
`--interval`; a background thread re-scans to discover new entities. The old
version re-scanned the whole entity array every poll, which took ~30-40 s per
sample and missed the drops. First scan on startup still takes tens of seconds.

## Findings so far

- Selection is map/event driven, not a random AI choice: the event layer flips
  `activateFlag` on an `idTarget_EnemyInstruction`, whose `instructionInfoList`
  runs in order and is gated by `COND_TARGET_VOLUME_ON` /
  `COND_PARTNER_TARGET`.
- The four house-combat runs only activated
  `phase00_house_2nd_combat_1/2` with `ENEMY_INST_COMBAT`; those are a different
  branch, not the cabin holes.
- No cabin drop has been captured yet — the one focused run had 26 initial
  lines and 0 state changes before leaving the section.

## Capture plan

One "run" = one playthrough of the whole cabin section covering both waves
(all 7 droppers: 3 then 4).

- Run 1: establishes the enemy→hole mapping and the state changes.
- Run 2: same mapping again ⇒ strong evidence it is authored/fixed.
- Run 3: only if runs 1 and 2 disagree (rotation/randomness).

Under a uniform-random null, two identical distinct-enemy mappings happen with
p ≈ 1/6, so 2 matching runs gives ~83% confidence; 3 matching gives ~97%.

Each run must: reach the downstairs and drop all 3, then reach the phase‑2
trigger and drop all 4, without reloading a mid-section checkpoint between the
waves (that re-rolls spawn ids). A run that dies, misses a wave, or loses the
watcher is discarded.

## 2026-11-09/10 capture result: the root/warp volumes are a red herring

Three full playthroughs (multiple waves each) were captured with a 0.25 s
array-diff watcher.  Across every run:

- `phase00_enemy_root_1..3` and `phase00_enemy_warp_1..3` stayed
  `touch 0`, `viaEnemyList []` the entire time.
- No `activateFlag` ever went 1 on the cabin instruction entities.
- No drop enemy was captured by the old watcher (it sampled too slowly).

So the six `Volume_EnemyWrap` volumes are **not** the drop mechanism.

## The real cabin event: `ip058a`

`phase00_ip058a_*` is the cabin event.  Live entities:

| Entity | Class | Position |
|---|---|---|
| `phase00_ip058a_enemy_inst_1` | `idTarget_EnemyInstruction` | -43520, 24000, 1203 |
| `phase00_ip058a_enemy_warp_1` | `idTarget_Teleport` | -43848, 23720, 1184 |
| `phase00_ip058a_enemy_warp_2` | `idTarget_Teleport` | -43912, 23592, 1184 |
| `phase00_ip058a_enemy_warp_3` | `idTarget_Teleport` | -43872, 23520, 1184 |
| `phase00_ip058a_enemy_warp_4` | `idTarget_Teleport` | -43872, 23368, 1184 |
| `phase00_ip058a_enemy_warp_5` | `idTarget_Teleport` | -43872, 23296, 1184 |
| `phase00_ip058a_spawn` | `TargetSpawn` | -43648, 23744, 1203 |
| `phase00_ip058a_event_manager` | `idTarget_IngameEventManager` | -43520, 23936, 1203 |

Also present: `phase_enemy_root_target_*` (`idTarget_ViaTargetInfo`), the
waypoints used by the root/warp volumes, and
`st12_gd_ev_ip058a_*` event targets (`event_start_check`, `joseph_motion_1`,
`player_motion_1`, `event_cancel`, ...).

Hypothesis: the drops are teleport/spawn assignments in the `ip058a` event,
not an AI choice among the `enemy_root/warp` volumes.  The five teleport
targets are floor-level (`z=1184`) landing spots.

## 2026-11-10 capture: the drops are `st12_gd_a01` via-targets

The downstairs drops are authored as three hole pairs under the `st12_gd_a01`
gameplay director.  Each pair is an upper point (`z = 1383.2`) and a lower
landing point (`z ≈ 1239-1255`):

| Hole | Upper via-target | Upper pos | Lower via-target | Lower pos |
|---|---|---|---|---|
| 1 | `st12_gd_a01_gameplay_target_ai_via_target_1` | -43440, 22864, 1383 | `..._via_target_2` | -43392, 22880, 1255 |
| 2 | `st12_gd_a01_gameplay_target_ai_via_target_3` | -43552, 23056, 1383 | `..._via_target_4` | -43552, 23120, 1239 |
| 3 | `st12_gd_a01_gameplay_target_ai_via_target_5` | -43824, 22864, 1383 | `..._via_target_6` | -43904, 22864, 1239 |

Captured drops (actor origin just before the fall → landing):

| Enemy | Drop start | Landing | Hole |
|---|---|---|---|
| `phase00_house_enemy_2nd_0000_1` | -43910, 22871, 1347 | -43942, 22874, 1244 | 3 |
| `phase00_house_enemy_2nd_0010_1` | -43919, 22883, 1308 | -43925, 22900, 1209 | 3 |
| `phase00_house_enemy_2nd_0000_5` | -43509, 23110, 1312 | -43509, 23110, 1209 | 2 |
| `phase00_house_enemy_2nd_0300_2` | -43560, 23074, 1323 | -43571, 23087, 1221 | 2 |

So the drop is a fixed upper→lower via-target assignment made by the
`st12_gd_a01` director; the enemy does not choose.  The `phase00_enemy_root_*` /
`phase00_enemy_warp_*` volumes stayed `touch 0` / `viaEnemyList []` and are not
involved.

### Clean run (both waves)

Wave 1 = `phase00_house_enemy_0000_4/5/6`; wave 2 =
`phase00_house_enemy_2nd_0000_4/5`, `0010_2`, `0300_2` (2 x type 0000,
1 x 0010, 1 x 0300 = 2 males + fat + woman).

Wave 1 (one per hole):

| Enemy | Hole |
|---|---|
| `house_enemy_0000_6` | 1 |
| `house_enemy_0000_5` | 3 |
| `house_enemy_0000_4` | 2 |

Wave 2 (this run): `0000_4` -> 3, `0000_5` -> 3, `0010_2` -> 3, `0300_2` -> 2.
The previous run split the same type composition 2/2 across holes 2 and 3, and
`0000_5` used hole 2 there.  So the hole is **not** a fixed per-enemy pairing —
it varies run to run, consistent with routing/pathing toward the player.

`st12_gd_a01_gameplay_volume_vs_player_enemy_wrap_1` (touch=1, player-triggered)
recorded the dropped enemies in `viaEnemyList`
(`phase00_house_enemy_2nd_0000_5`, `..._0010_2`, plus dead handles), confirming
the wrap/via system is what moves them.

## 2026-11-10: two more runs with player position logged

Same wave-2 spawn points produced **different holes** in the two runs:

| Enemy | Spawn | Hole run A | Hole run B |
|---|---|---|---|
| `house_enemy_2nd_0000_4` | -43840, 23026 | 2 | 1 |
| `house_enemy_2nd_0000_5` | -43837.5, 22897 | 3 | 2 |
| `house_enemy_2nd_0010_2` | -43575.3, 22949 | 1 | 2 |
| `house_enemy_2nd_0300_2` | -43636.1, 22866.5 | 3 | 2 |

So the hole is **not** baked into the enemy or its spawn point.

It is also **not** simply the hole nearest to the player at drop time: the
chosen hole was sometimes the farthest of the three (e.g. a `0010` enemy took
hole 3 while the player stood nearest hole 1).  Player-to-hole `distXY` at the
drops ranged ~100-485 with no consistent minimum.

Conclusion so far: the three holes are fixed geometry; which one each enemy
takes is decided at runtime by the encounter director/nav logic and varies
between runs.  Not a per-enemy authored pairing.

## Final conclusion (confirmed with player experience)

- No player position forces a fixed hole.  Standing still still produces
  different holes per spawn; standing under a hole only makes the drop
  hesitate, it does not prevent it.
- That hesitation is the `Volume_EnemyWrap` gate: `targetCharacter =
  TARGET_PLAYER` and a non-empty `invalidAreaList`
  (`st12_gd_a01_gameplay_volume_vs_any_default_1`).  The drop is invalid while
  the player is inside that area, so the enemy waits and then proceeds once the
  check clears.
- The three holes are fixed geometry (`via_target_1..6` pairs).  Which one a
  given enemy uses is decided at runtime by the AI/nav route (auto target
  select: `defaultTarget = DETECT_TARGET_SELECT`), not by a director and not
  by the player's position.  Same spawn -> different hole across runs.

So: the encounter is not predictable from where the player stands.  The only
player-position effect is the temporary "don't drop on the player" hesitation.

## Open question

Which of the five `phase00_ip058a_enemy_warp_*` teleports each wave/enemy uses,
and whether the wave-2 composition (fat, woman, 2 males) maps to fixed
teleports.  Capture by watching the drop enemies' origins for large jumps
(the watcher now prints `JUMP` when an actor moves >100 units in one tick) and
matching the landing point to the five teleport targets.

## idDeclEntityDef data (scripted-traversal reaction gating)

Followed the live decl pointer instead of guessing at the reflection offset.

- `idNpcEnemy + 0x18` is the `idDeclEntityDef *` for the spawned entity.
- Decl layout used: `+0x00` vtable, `+0x08` `idStr` decl name,
  `+0x48` pointer to the stored entityDef text, `+0x98` `idStr` class name.
- The text at `+0x48` is the **expanded** entityDef (children contain every
  inherited key), so searching it is equivalent to searching the whole
  inheritance chain.

Cabin enemy archetypes and their decls (live):

| Entity | entityDef deck |
|---|---|
| `phase00_house_enemy_*_0000_*` | `ai/enemy/ph03/em0000_village/0000_normal` |
| `phase00_house_enemy_*_0010_*` | `ai/enemy/ph03/em0000_village/0010_normal` |
| `phase00_house_enemy_*_0300_*` | `ai/enemy/ph03/em0000_village/0003_normal` |
| `p03a_gd_np0000_stationed_resource` | `ai/enemy/common/em0000_village/00_normal` |

Result over **all 235 loaded `idDeclEntityDef` objects**:

| Key | Decls containing it |
|---|---|
| `disableDamageReactionList` | **0** |
| `enableDamageReactionList` | **0** |
| `disableHitList` | 0 |
| `disableGravityList` | 0 |
| `disableLookAtList` | 0 |
| `disableTerrainTestList` | 0 |
| `disableRotationCorrectionList` | 0 |
| `disableFacialList` | 0 |
| `disableSynchroMotionList` | 0 |
| `disableTeleportIdleList` | 0 |
| `ambushNoDamage` | 7 (all `false`) |
| `damageReceiver` | 8 |
| `cStatus` / `window = true` | 7 |

The only damage-related authored keys on these enemies are
`damageReceiver = { weaponHit = "em0000"; }` and `ambushNoDamage = false`.
So:

- There is **no decl-level damage-reaction suppression** anywhere in this
  level, for the window, the climb, the ambush, or anything else.
- `ambushNoDamage = false` confirms the ceiling-ambush jump is deliberately
  damageable — shooting it on the cusp is intended to cancel it.
- The reflection field `disableDamageReactionList` (offset `0x118`, size
  `0x10`, `idShortList<idStr>`) belongs to a **nested decl sub-struct**, not
  to `idNpcEnemy` or the decl base; reading `entity+0x118` / `decl+0x118`
  returns idStr inline bytes, which is why the earlier probe looked like
  garbage.  The authored text is the reliable source.

Practical conclusion: the window climb is **not** protected by a damage-reaction
list.  If the window leak is hard/not reproducible, the reason is the window
action's cancel/exit path (it does not drop the actor onto the ambush's
cancel -> physics fall -> generic ragdoll getup path), not damage immunity.
The dedicated reaction types `damageWindow` (window) and `damageClimb`
(climb) exist, but nothing suppresses damage during them for these enemies.

Runtime note: `damageNoReaction` (`+0x3EB`) stayed 0 through the observed
`eAct=64` window samples, consistent with the decl data.

## Window climb trace (behaviour layer)

The enemy AI is driven by a Morpheme behaviour table (`FUN_140aff620`):

```
b_StepMove      FUN_140ae9220   <- sets Window|Climb (state 100)
b_Ducking       FUN_140adbc20
b_Climb         FUN_140adc1b0   <- fence/ledge climb ("Fence : Normal")
b_Fall          FUN_140adbe40
b_Ragdoll       FUN_140ae5530
b_ReturnRagdoll FUN_140ae66c0   <- getup
b_Damage        FUN_140ad7ed0   <- generic flinch/reaction
b_AmbushAttack  FUN_140ad4300
```

`b_StepMove` (`FUN_140ae9220`) is the auto window/step traversal. It is a
self-contained step machine on `+0x2404`:

- case 3: `FUN_14095cb10(..., "StepMove", 3)` and step = 4
- case 4: `FUN_1408523a0(param_1, 100)`  (Window|Climb) + RNG
- case 5: `FUN_1408523a0(param_1, 100)` again while the climb is not finished
- case 8: step = -1 (done)

Its only behaviour parameters are `Rotscale` and `StepMove`; it reads no
damage/immunity parameter. Its resolved callee list contains only animation,
math and physics helpers — **no `b_Fall`, `b_Ragdoll` or `b_ReturnRagdoll`**.

The `EnemyAction` change handler (`FUN_140aef6e0`) has:

- `action - 0x29 < 2` (`damageClimb` / `damageFall`): clears `+0x30BD`,
  resets the physics state (`FUN_1408d8560(param_1 + 0xa0)`).
- `action == 0x26` (`damageGetUpDown`): the getup path.
- `action - 0x3f < 2` (`window` / `windowBreak`): clears the window state
  (`+0x2E07`, `+0x2E02`, `+0x2E00`) only.
- **no `action == 0x28` (`damageWindow`) case.**

The ambush has its own explicit cancel chain:
`STATE_CEILING_AMBUSHCANCEL`, `MOTNODE_AMBUSH_CANCEL`,
`BaseAnim|AmbushCancel`, which puts the actor into the fall -> ragdoll ->
getup behaviours.

So the window climb is structurally different: a hit during it does not have a
handler that routes to the ragdoll/getup behaviours; it resolves through
`b_Damage` (generic flinch) and the step machine continues/exits.  That is why
the stuck wall-run reproduces from the ceiling-ambush jump but not from the
window climb.

## Behaviour id map (for finding other triggers)

`+0x23FC` is the **behaviour id** (low bits) plus behaviour flags (high bits),
not the EnemyAction field.  `+0x23F8` is `eAct`.  The dispatcher is
`(*(&table)[id * 2])(param_1)` at the end of `FUN_140aff620`.

Extracted ids (name -> id -> handler):

| id | behaviour | handler |
|---|---|---|
| 7 | `b_Ragdoll` | `FUN_140ae5530` |
| 8 | `b_ReturnRagdoll` (getup) | `FUN_140ae66c0` |
| 20 | `b_StepMove` (auto window/step climb) | `FUN_140ae9220` |
| 27 | `b_Climb` (fence/ledge climb) | `FUN_140adc1b0` |
| 28 | `b_Door` | |
| 29 | `b_InstDoor` | |
| 30 | `b_Window` | |
| 31 | `b_InstWindow` | |
| 32 | `b_StepUp` | `FUN_140ae99a0` |
| 33 | `b_StepDown` | `FUN_140ae8d20` |
| 39 | `b_Ignition` | `FUN_140adcee0` |
| 40 | `b_Fall` | `FUN_140adbe40` |
| 41 | `b_LadderUp` | `FUN_140adef30` |
| 42 | `b_LadderDown` | `FUN_140add7e0` |
| 62 | `b_AmbushAttack` | `FUN_140ad4300` |
| 63 | `b_Damage` | `FUN_140ad7ed0` |
| 64 | `b_Lying` | `FUN_140ae0dc0` |
| 65 | `b_Collateral` | `FUN_140ad6dc0` |
| 66 | `b_Counter` | `FUN_140ad6f10` |

`FUN_140a06010` sets bit `0x8` in `+0x23FC` (turns behaviour `0` into `8`,
i.e. starts `b_ReturnRagdoll`); `FUN_140a03080` clears it again.  So the getup
is entered by an OR of bit 3, not by a direct behaviour-id write.

## `changeDamage` — the action-level damage override

Several behaviours read a behaviour parameter named **`changeDamage`** and
write it to `+0x2D20`:

- `b_Climb` (27, fence/ledge)
- `b_LadderUp` (41), `b_LadderDown` (42)
- `b_StepUp` (32), `b_StepDown` (33)
- one shared movement helper (`FUN_140aee7f0`)

`b_ReturnRagdoll` and `b_Lying` read **`getUpDamage`** instead (getup
animation selection).

This is the closest existing mechanism to "this action changes how damage is
handled".  The hole-ambush is the confirmed leak trigger; the `changeDamage`
readers are the highest-value candidates for the same outcome:

1. `b_Climb` — fence/ledge climb (matches "upstairs enemies").
2. `b_LadderUp` / `b_LadderDown`.
3. `b_StepUp` / `b_StepDown`.
4. `b_StepMove` — traced; no `changeDamage`, no ragdoll link, unlikely.
5. `b_Window` / `b_InstWindow` / `b_InstDoor` — scripted but no `changeDamage`
   reader, lower probability.

To confirm any of them in-game, log the behaviour id (`+0x23FC`) and
`changeDamage` (`+0x2D20`) alongside `eAct`; if the wall-run happens, the log
names the behaviour that was active when the actor entered the ragdoll/getup
chain.
