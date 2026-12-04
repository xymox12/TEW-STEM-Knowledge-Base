# Player mesh-kit triggers (pl0000): when `bodydamage` / `headdamage` / `dismembered` / `armless_lr` are set — 2026-11-22

Static only (capstone on `EvilWithin.exe`, image base 0x140000000). Nothing installed, no game, KB or repo files changed.
Helpers in this folder: `ann.py` (annotated disasm), `vt.py` / `rtti_vt.py` (vtable + RTTI), `callers_setter.py`
(all callers of a function + kit string), `evnums.py` / `evsw.py` (idEventDef numbering + player event switch),
`re_pe.py` / `re_near.py` (copied from offatlas_2026-11-22). Disasm dumps: `86c350.asm` (idPlayer::Damage),
`917290.asm` (Killed), `872db0.asm` (death-motion chooser), `fdd0.asm`, `f870.asm`, `f400.asm`, `a39620.asm`.
`decldamage_fields.txt` = idDeclDamage reflection table (key -> offset). `extracted/` = decls read from packages.

## 0. Short answer

* **`bodydamage` is the cut-in-half death kit, not a "damaged clothes while alive" state.** Its one and only caller
  is the death-motion chooser, which runs only from `idPlayer::Killed`. The setter also looks up joints `spine_00`
  and `spine_01` and calls a joint op on them (the split). That explains your test: hits 1-2 did nothing, hit 3 was
  lethal and you were cut in half. PROVEN.
* `headdamage`, `dismembered`, `armless_lr` are also death-only. They are fired by the player anim events
  `ae_cutNeckAndDrop`, `ae_crushBodyForLauraHand`, `ae_crushArms` and by grab/QTE-fail death code. PROVEN for the
  event mapping (static event numbering, see s.2). INFERRED that all the QTE callers are death paths (their strings
  are `QTE_Dead`, `qte_failed`, `SP_Damage_Killed_By_em0600`, ...).
* **Retail has no console route that puts a player kit on while alive.** There is no `spawn`, no `script` (stub),
  no kit cvar, and `God` zeroes the damage before death is checked. Shipped `idTarget_ChangeMeshKit` entities only
  change their own fixed targets (props). No shipped anim or cutscene sets a pl0000 damage kit. PROVEN.
* The only way to get it while alive is a **data mod** of `pl0000.md6.decl` (s.6, option A). It has to be installed
  by the user. Not done here.

## 1. Where bodydamage is set: the full condition chain (Q1)

Call chain (all PROVEN, direct `call` xrefs, single callers):
`idPlayer::Damage` = `FUN_14086c350` (idPlayer vtable 0x1416b1c98 slot +0x280; also idDlcBoxman2Player)
 -> `0x14086d755 call FUN_140917290` (Killed: sets `[ent+0x56] |= 0x80`, then starts a 3000 ms game-over timer
 `0x14099d550`) -> `0x14091735b call FUN_140872db0` (death-motion chooser; returns a delay in ms)
 -> `0x1408732e3 call FUN_14083fdd0` (bodydamage). `calls_to(FUN_14083fdd0)` = {0x1408732e3} only; there is no vtable
pointer to it.

idDeclDamage offsets (from the reflection table, `decldamage_fields.txt`): 0xa0 `damageTypes` (bitmask),
0xb0 `playerDamageScale`, 0xc4 `ignoreGodMode`, 0xc5 `ignorePlayer`, 0xcf `instantRagdoll`, 0xd0 `ragdollOnDeath`,
0xd3 `ignoreNeverDeadInAkumu`, 0x3f0 `playerDeadMotionIndex`, 0x400 `deceaseMenuDelayTime`.
The bit order is in KB character_rig.md s.13: 2 FIRE, 4 EXPLOSION, 5 PLAYER_KILL, 12 DEAD_RAGDOLL, 13 CUTTING,
20 CRITICAL_TOHEAD, 21 NEVER_DEAD, 27 ACID_TRAP.

### 1a. idPlayer::Damage (FUN_14086c350): when does it reach Killed?
```
14086c3a3 test r9,r9 / je ret ; cmp [r9+0xc5],0 / jne ret       ; no decl or ignorePlayer -> return
14086c3bd call [vt+0x260] / je ret                                ; can't take damage -> return
14086c3d3 mov r12d,[r13+0xa0]  ; test r12b,0x20 (PLAYER_KILL) -> force=1 ([rbp+0x218])
           else cmp [r15+0x1119],0 / jne ret
14086c406 dmg = GetDamage(decl) * scale * decl.playerDamageScale
14086c468 bt r12d,0x14 (CRITICAL_TOHEAD) + joint "head" -> dmg = big, force=1
14086c57e game vt+0x570 >= 3 (INFERRED difficulty/Akumu) & player vt+0x570 & (!NEVER_DEAD || decl[0xd3]) -> dmg=big, force=1
14086c5f3 if !force:  ...  call [vt+0x748] (IsGodMode) ; cmp [r13+0xc4],0 (ignoreGodMode) ; jne
14086c6a1           mov [rsp+0x40],0                    ; GOD -> damage = 0
14086cd31 if !force: GetHealth()<=0 || dmg<=0 -> jbe 14086d78f (return: no death processing)
14086cec4 health = (dmg >= health) ? 0 : health - dmg   (vt+0x2c0 GetHealth = [ent+0x8c4], vt+0x2c8 SetHealth)
14086d5e9 cmp [rbp+0x218],1 (force) / je Killed ; call [vt+0x398] (IsDead = health<=0) / jne Killed
14086d613   else -> hurt reaction (FUN_1408e9190), no kit
14086d755 call FUN_140917290   ; Killed
```
`IsGodMode` = `0x140916340`: `test [player+0x8ce8],2` or global int `[0x149c76eb8]` (= `g_permaGodMode` value; the cvar
object is at 0x149c76e90 and is named in `0x141491f20`). The `God` console handler `0x140BEF360` toggles bit 2 of
`[player+0x8ce8]` and prints `godmode %s`. So **with God on, every non-forced hit (decl without `ignoreGodMode`)
is zeroed and returns before death.** That means no kit. PROVEN.

### 1b. Death-motion chooser FUN_140872db0 (r15 = decl, r14 = damageTypes, ebp = decl.deceaseMenuDelayTime)
```
140872eaf if [pl+0x1117]==0 && (types & (FIRE|EXPLOSION)) == EXPLOSION -> explosion death, return   (no kit)
140872f63 found = pl[0x1908] in list pl+0x1470
140872fa1 if found || decl.playerDeadMotionIndex != -1 -> bl=1 (scripted death motion, jump table 14087317a)
140872fab else bl=0; if [pl+0x480]>0 && !state(pl[0x1bb0]) && !state(pl[0x1bb2]) -> return (no kit)
140872fe8           if types & FIRE -> bl=1 (fire death)
14087300b if [pl+0x1117]==1: ... EXPLOSION -> vt+0x8b0 (FUN_14083f460 'dismembered')
1408730ce if state(pl[0x1ba2]) -> types |= DEAD_RAGDOLL
140873123 cmp bl,1 / jne 1408732cf
1408732cf bt r14d,0xd ; jae ...           ; CUTTING?
1408732d6 mov r8b,1 ; lea rdx,[0x149cbad48] ; mov rcx,rdi
1408732e3 call 0x14083fdd0                ; -> "bodydamage"
1408732e8 mov ebp,0xdac                   ; 3500 ms before the game-over menu
```
In FUN_14083fdd0:
```
14083fdfa call FUN_1408243b0 / je skip   ; dismember inhibited: g_showForceGore==0 && (g_inhibitDismembering || game[0x8ea1a])
14083fe0e call FUN_1408243e0 / je skip   ; japanese-mode inhibited: g_showForceGore==0 && (g_inhibitJapaneseMode || game[0x8ea1c])
14083fe1b lea rdx,"spine_00" ; find joint ; lea rdx,"spine_01" ; find joint ; call 0x1408d5840 (joint op = split)
14083fe60 gore FX (blood) unless FUN_140824350 (g_inhibit... at 0x149c59338)
14083ff8e lea rdx,"bodydamage" ; call 0x1401a5770 (md6 SetMeshKit) ; call 0x1409a6060
14083ffb4 call [vt+0x7a8] (death ragdoll/physics)
```
**So `bodydamage` is applied iff:** the hit kills (health reaches 0, or the decl/force path kills) AND
`damageTypes` has CUTTING AND not (EXPLOSION without FIRE) AND no FIRE AND `playerDeadMotionIndex` is unset (-1) AND
the player is not in a scripted-death state (the 0x1470 list; `[pl+0x480]` int / states 0x1bb0/0x1bb2; meaning
unknown) AND gore is not inhibited. Not attacker-specific. Difficulty only matters through damage scaling. At 14086c57e, when game vt+0x570 >= 3 (INFERRED: the Akumu
difficulty), every hit is forced lethal. PROVEN for the code. The field meanings 0x480/0x1117/0x1908
are INFERRED / unknown.

## 2. All callers (Q2)

| function | kit | callers (direct) | reached from |
|---|---|---|---|
| `FUN_14083fdd0` | bodydamage (+spine split) | `0x1408732e3` only | Killed -> death chooser, CUTTING (s.1) |
| `FUN_14083f870` | headdamage (+head prop pl/pl0016.md6, sets `[pl+0x13db]=1`) | 17: `0x14086336f` (event handler, below); QTE/grab code `0x140aebd47`, `0x140b7ffe0`, `0x140b807b7`/`0x140b8082c` (`QTE_Dead`, `qte_failed`, Ironclaw), `0x140bf1bc8` (`fatal`, `hammer`), `0x140c26e01`, `0x140ceb9cc`, `0x141038585` (`Crush`), `0x1410afd58` (idGimmick_LongBlade +0x570), `0x1411333bc`, `0x14114da1a`/`0x14114ddf0` (`SP_Damage_Killed_By_em0600`), `0x14116de05` (`crash_finish`), `0x141171e91` (`Tentacle_Crisis`), `0x1411d7285` (`QTE_Fail`), `0x1412776ec` | grab/QTE deaths + anim event |
| `FUN_14083f400` | armless_lr | `0x14086326b` (event handler) | anim event |
| `FUN_14083f460` | dismembered | no direct call; it is idPlayer/idDlcBoxman2Player vtable slot +0x8b0. It is called via `[vt+0x8b0]` from the death chooser (`0x14087305b`, EXPLOSION while `[pl+0x1117]==1`), from Damage (`0x14086d247`, EXPLOSION and IsDead) and from the event handler `FUN_140863280` | death/explosion + anim event |
| `FUN_140a39620` | dismembered (pl1130) | idDlcKidPlayer vtable +0x8b0 only | DLC Kid player |
| `FUN_1401a5770` | generic md6 SetMeshKit(md6, name, x) | 160+ sites (list from `callers_setter.py`) | — |

Player event dispatcher `FUN_140e3dee0` (switch on `idEventDef.num`, `[rdx+0x2c]`). Event numbers come from static
idEventDef ctor order (`FUN_14088be70`, numbers deduplicated by name; `evnums.py`):
* 462 `ae_cutNeckAndDrop` -> `FUN_140863320` -> `FUN_14083f870` **headdamage**
* 463 `ae_crushBodyForLauraHand` -> `FUN_140863280` -> if not dead, kill (`FUN_1408c9280`); then (gore allowed) vt+0x8b0 **dismembered**
* 489 `ae_crushArms` -> `FUN_140863260` -> `FUN_14083f400` **armless_lr**
`ae_cutNeckAndDrop` occurs once in `pl0000.md6.decl` (a death anim). The numbering is PROVEN as a static model: the
3 names fit the 3 handlers exactly.

Generic routes:
* `ae_setMeshKit` (idEventDef at 0x149d1cae0, args `anim;head;gear`, ctor `0x1414c4cf0`): handler
  `FUN_140906250` -> setter. 0 of 16,474 pl0000 anim payloads use it with a player kit (`scan_anim_kits.log`).
  pl0000.md6.decl has only `ae_setWeaponMeshKit` (14x). PROVEN.
* `idTarget_ChangeMeshKit` (vtable 0x141a26728): `Activate` = vt+0x460 `0x1411ae6e0`. For each entry of its
  own target list (`[this+0x60]`, count `[this+0x68]`) it calls `SetMeshKit(target md6, [this+0x3e8], 0)`. Kit and
  targets come from spawnargs. The 15 shipped instances set `broken01`, `normal`, `fine`, `died`, `died_foot`,
  `broken_0..2`, ... on props (`../inventory/change_mesh_kit_entities.json`). None of them targets the player.
  `trigger <name>` would only fire these. PROVEN.
* Cutscene `MeshKit` events (`idDeclCutsceneEv::MeshKit`): 72 `name =` values in shipped cutscenes. Only `Body:normal`,
  `Body:headless`, `Body:*_cutscene`, `Body:clothheadless`, `Body:kizu_headless`, npc `:normal/:headless`.
  **No bodydamage/headdamage/dismembered/armless.** PROVEN (`../scan_cutscene_meshkit.log`).
* Player respawn/restore: idPlayer vt+0x7d0 `FUN_14086f620` sets `"normal"` at `0x140871d63`. INFERRED to be the
  respawn path (morpheme reset strings, `root/phase/work/p00_asylum`).
* Console: no command reaches any of these. `Spawn`, `Give`, `setGameFlag` are removed in retail. `script` and
  `restartmaphere` are an empty stub (0x140A2B800). `playCutscene` only plays shipped cutscene decls (none has a
  player damage kit). The `morphemeTester_*` commands need an idMorphemeTester entity.

## 3. Shipped data (Q3)

* CUTTING damage decls (KB character_rig.md s.13 counts 13): `damage/zwei/enemy/em1100_chainsaw/normal_cutter`
  (`HEALTH DEAD_RAGDOLL CUTTING`, 25/25, no `playerDeadMotionIndex`, read here), `damage/zwei/trap/saw`
  (`HEALTH CUTTING`, 500 = one-shot, read here), `em8801_alpha1_cave/fatal`, and 10 dlc_box_2 decls.
  `em1100_chainsaw/neck_cutter` is NOT cutting (`HEALTH ELECTRIC PLAYER_KILL NO_DAMAGE_MOTION`, 1000).
* No anim, cutscene or ChangeMeshKit data sets `bodydamage` on pl0000 (s.2). In normal play you see it only when
  you die:
  - Ch.3 `claws_of_the_horde` (and ch.6 `losing_grip_on_ourselves`): the Sadist's (em1100) chainsaw kills you with
    `normal_cutter`, and you are cut in half.
  - Ch.10 `the_craftsmans_tools`, `st07_bsmtmz`: 16 `idTrapSaw`. A saw trap kills in one hit (500 CUTTING).
  - The corpse stays on screen for `deceaseMenuDelayTime`, which the chooser sets to 0xdac = 3.5 s; then the
    game-over/reload flow starts.

## 4. Forcing it while alive (Q4) — ranked

| # | what | confidence | evidence |
|---|---|---|---|
| A | **Data mod**: in `generated/decls/md6def/pl/pl0000.md6.decl`, `meshKits { Heads 8 { ... } }`, replace the `"normal"` value with the `"bodydamage"` list. Safer alive look: the bodydamage list without `m_bpdy_damage__bd` (the waist stump cap). Repack with the existing decl package-patch pipeline. "normal" is what spawn/respawn apply (`0x140871d63`), so it persists. | high that the kit shows (same mechanism the game uses); medium on the look (no split joint op, so no cut) | s.2; kit lists in `extracted/generated__decls__md6def__pl__pl0000.md6.decl` l.62189 |
| B | Data mod: add `event "ae_setMeshKit" { ... string "bodydamage" string "" }` to a player anim that plays often (equip/idle) | medium (exact event-arg syntax in md6 decls not verified) | handler FUN_140906250; event format `anim;head;gear` |
| C | Look at the real thing in game: `toggledebugcamera` before the lethal hit, then `damage <player> damage/zwei/trap/saw` (one shot; or `normal_cutter` until death). You get ~3.5 s of cut-in-half corpse. Try `freeze 20` right after death (it froze everything in your test, but the camera may also freeze; untested). | high that bodydamage appears; it is a corpse | s.1, s.3 |
| D | `God` + cutting damage | **will not work** | 14086c6a1: damage set to 0 before death check |
| E | `trigger <..._change_mesh_kit_N>` / `playCutscene` / `spawn` / cvar | **will not work** | s.2 |

`g_showForceGore 1` (refused from console, launch-line only) only matters if gore is inhibited (German/Japanese
builds). On your build the kit already shows (you saw the split).

## 5. Persistence (Q5)

The kit is set on the md6 instance at death and never reverted by the death code. Killed starts the game-over timer
(`0x14099d550`, 3000 ms) and the chooser returns 3500 ms. On checkpoint reload the player is rebuilt or restored, and
the restore path sets `"normal"` (`0x140871d63`). So it lasts only until the reload. PROVEN for the "normal" call
site; INFERRED that this vt+0x7d0 is the reload path.

## 6. PROVEN vs INFERRED

PROVEN (disasm cited): single caller chain Damage->Killed->chooser->bodydamage; CUTTING bit test; God zeroes damage
unless `ignoreGodMode`; Killed only when forced or health<=0; gore gates (cvar names from ctor strings);
idTarget_ChangeMeshKit::Activate semantics; ae_setMeshKit arg format; no shipped data sets player damage kits;
idDeclDamage field offsets.
INFERRED: `FUN_1408d5840` on spine_00/spine_01 = the split; meaning of player fields 0x480/0x1117/0x1908/0x1470;
vt+0x7d0 = respawn; event-number model (static, but consistent with the 3 handlers); 17 headdamage callers all
being death paths.
