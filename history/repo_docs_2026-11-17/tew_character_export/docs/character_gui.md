# Characters tab (`export_gui.py`)

The Tkinter front end now has two tabs: **Chapters** (the original chapter
exporter) and **Characters**.  The character tab calls the one command in the
sibling `tew_character_export` repository, so the CLI, the GUI and the batch use
the same table, cache and status rule.

![Characters tab](images/character_tab.png)

## Single character

* Search, family, spawned-only and chapter filters; click a heading to sort.
* Columns: id, name, spawning entity class, entityDef, chapters, spawns, status
  (`not exported`, `up to date`, `stale (reason)`, `failed`).
* Details: meshes/variants/LODs, materials and placeholders, assemblies,
  attachments, helper status, last export and a disk estimate.
* Preview: the latest `renders/contact_sheet.png`.
* Options: assembly picker (`default` plus every recorded assembly with its
  record count and chapters), attachments, variants, LODs, textures
  off/half/full, rigged, force.
* Actions: Export selected, Cancel (after the current step), Open folder,
  Viewer, Report.

The ch6 Haunted assembly selected in the picker:

![Haunted ch6 assembly](images/character_haunted_assembly.png)

## Viewer

**Viewer** copies the current `viewer/index.html` into
`<work>/viewer/`, starts the same local server as the chapter tab, and opens

    /dump/characters/viewer/index.html?glb=../<id>/out/<id>_rigged.glb&title=...

The viewer has orbit/zoom, camera presets, a turntable, a skeleton toggle, the
bind pose and joint-axis sliders.  It is the existing Sebastian turntable,
extended with the `?glb=` and `?title=` parameters; `serve.bat` is unchanged.

![Character viewer](images/character_viewer.png)

## Batch

**Export all…** confirms the filtered id count, the disk estimate (0.06 GB per
id at half textures, 0.18 at full) and the time estimate before it starts.  It
runs `export_character.py --all --resume` with the current filters, streams the
per-id log, and stops between ids on Cancel.  A cancelled run is left in a
resumable state; the next click skips the completed steps and continues.

![Batch finished](images/character_batch.png)

Cancel mid-run (captured before the GUI got its dark theme):

![Cancel](images/character_cancel.png)

## Tested

* Export Kidman (`pl1000`), the ch6 Haunted assembly
  (`np00xx__0053_0150_0250`) and the Sadist (`em1100`) from the tab.
* Open the Sadist in the viewer.
* Cancel a zombie export after the first steps (`manifest.status =
  cancelled`, completed steps kept) and resume it; the second run skipped the
  completed steps and finished with validation OK.
* Export all filtered `em0600*` ids (3 completed, 0 failed).
* The last choices are remembered in `<work>/_gui.json`.

## Notes

* The GUI never runs `EvilWithin.exe`; the page decoder is the same emulated
  decoder the CLI uses.
* Screenshots show the local game install path only; they contain no user
  name or profile path.
