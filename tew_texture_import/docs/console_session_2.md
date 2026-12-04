# Console session 2: clothes `.bimage` names and decoder ground truth

This is the console addendum for the `.bimage` writer stage. It does **not**
edit the material decl and does not test the de-virtualised material yet; that
is the next stage. The two goals here are:

1. see whether the engine ever asks for the unshipped `pl0000_Clothes_*` /
   `pl00_Clothes_*` image names, and
2. get one `writeImage` ground-truth TGA for a shipped plain `.bimage`, so the
   offline decoder can be checked against the game.

Run this in the sandbox, with the same save as the stage-1 session. Back up
the profile folders first (`docs/sandbox.md` section 3a).

## 1. Inventory

Start the game, load the save, open the console (`~`), then:

```
listImages files
```

Copy the whole output to the log/session folder. Search it for:

```
clothes
pl0000_Clothes
pl00_Clothes
pl0000_Clothes_C_NG
pl0000_Clothes_N_NG
pl0000_Clothes_S_NG
pl0000_Clothes_P_ng
pl00_Clothes_N2
pl00_Clothes_N3
```

Then ask the material system directly:

```
findImageInMaterial characters/pl/pl0000/model/texture/pl0000_Clothes_C_NG
findImageInMaterial characters/pl/pl0000/model/texture/pl0000_Clothes_N_NG
findImageInMaterial characters/pl/pl0000/model/texture/pl0000_Clothes_S_NG
findImageInMaterial characters/pl/pl0000/model/texture/pl0000_Clothes_P_ng
findImageInMaterial characters/pl/pl0000/model/texture/pl00_Clothes_N2
findImageInMaterial characters/pl/pl0000/model/texture/pl00_Clothes_N3
```

Expected if the material is still virtual-textured: either `Image not found.`
or a material list that points at the VT-backed names, not at a `.bimage`
resource. Record the exact spelling the console prints.

## 2. `writeImage` ground truth

Pick one shipped plain texture that the offline decoder already reads. Good
choices are the hair or the head specular:

```
writeImage texture_dump\pl0010_hair_c_ng.tga characters/pl/pl0010/model/texture/pl0010_hair_c_ng
writeImage texture_dump\pl0010_hair_n_ng.tga characters/pl/pl0010/model/texture/pl0010_hair_n_ng
writeImage texture_dump\pl0000_head_s_ng.tga characters/pl/pl0000/model/texture/pl0000_head_s_ng
```

The second argument is the **image name**, not a program. If `listImages`
shows a different spelling, use the spelling from `listImages`. The handler
prints `Writing <w>x<h> image to <file>` on success.

Create `<sandbox>\texture_dump` first if it does not exist. Quit after the
writes and send:

* `texture_dump\*.tga`;
* `qconsole.log`;
* the exact `listImages` and `findImageInMaterial` output.

The offline comparison is in `scripts/validate_bimage.py` and the decoded
reference images under `<work>/survey/`; the TGAs let us confirm the decoder's
channel order and alpha against the game's own readback.

## 3. Optional loose-file placement (next stage, not this one)

The built assets are under:

```
<work>\clothes\loose\generated\textures\characters\pl\pl0000\model\texture\
<work>\clothes\tinted\generated\textures\characters\pl\pl0000\model\texture\
```

When the decl is switched to `usevirtualmapping 0`, the loose root is:

```
<sandbox>\base\generated\textures\characters\pl\pl0000\model\texture\
```

Copy the six files from `loose\` there for the normal test, or the six from
`tinted\` for the unmistakable red test. Do not copy both sets at the same
time. Keep the file names exactly as built (the decl's mixed case is fine on
Windows).

Expected after the decl edit: the clothes show the modded diffuse, normal,
specular and power; the tinted set turns the clothes strongly red. If the
material falls back to a default image, check `qconsole.log` for the missing
`pl0000_Clothes_*` name and send the log.

## 4. What to send back

* `listImages files` output (or the relevant grep);
* the six `findImageInMaterial` outputs;
* the `writeImage` lines and TGAs;
* `qconsole.log`;
* if the optional loose test is run: a before/after screenshot and the log.

No decl edit, no package patch, and no VT atlas write belongs to this sheet.
