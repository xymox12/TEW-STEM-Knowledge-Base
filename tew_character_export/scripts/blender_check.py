"""blender_check.py -- import the rigged glb in Blender, report, pose and render.

Headless:

    blender -b --factory-startup --python scripts/blender_check.py -- \
        out/sebastian_rigged.glb renders/blender

From the GUI: open this file in the Scripting tab and run it (no arguments).
The paths then default to the configured work folder:
`out/sebastian_rigged.glb` and `renders/blender/`.  A relative argument is
tried from the current directory first, then from the work folder, so the
command below also works from the repository root.

The script

  * imports the glb into an empty scene (background mode resets to a factory
    scene; the GUI removes the objects in place, because
    `read_factory_settings` invalidates the console context);
  * reports every armature and its bone count, which armature it uses, the
    armature modifier and parent of every mesh, and how the twelve
    `*_normalmap` helper nodes arrive (empty, not bone);
  * re-derives the jaw / elbow / knee hinge axes with Blender's own pose API
    by rotating each joint about the six signed bone-local axes by 30 deg, in
    Blender's Z-up frame (character faces +X, +Y is his left).  It also
    compares the result with `rig/hinges.json`, which holds the axes derived
    from the joints' inverse bind matrices in the exporter;
  * poses jaw (18 deg), elbows and knees (60 deg) about those axes and renders
    one Workbench PNG per pose plus the bind pose and a jaw close-up.

Coordinates after import are Blender's: Z up, the character faces +X, +Y is
his left, height ~0.756 map units.  glTF Y-up directions therefore do not
apply here; e.g. jaw-open is world -Z, knee flexion moves the foot -X/+Z.
"""
import math
import os
import sys

import bpy
import mathutils

LOG = []


def say(msg):
    print(msg)
    LOG.append(str(msg))


def _repo_dir():
    """Directory of this script, if Blender knows it (file or text block)."""
    try:
        path = os.path.abspath(__file__)
        if os.path.isfile(path):
            return os.path.dirname(os.path.dirname(path))
    except NameError:
        pass
    space = getattr(bpy.context, "space_data", None)
    text = getattr(space, "text", None) if space else None
    if text is not None and text.filepath:
        return os.path.dirname(os.path.dirname(os.path.abspath(
            bpy.path.abspath(text.filepath))))
    return None


def _default_paths():
    """out/sebastian_rigged.glb and renders/blender under the work folder."""
    repo = _repo_dir()
    work = os.environ.get("TEW_WORK")
    if work:
        work = os.path.abspath(os.path.expanduser(work))
    elif repo:
        work = os.path.join(os.path.dirname(repo), "dump", "characters")
    else:
        return None
    return (os.path.join(work, "out", "sebastian_rigged.glb"),
            os.path.join(work, "renders", "blender"))


def _resolve(path):
    """Absolute path; a relative path is tried from the CWD, then the work folder."""
    if os.path.isabs(path):
        return path
    if os.path.exists(path):
        return os.path.abspath(path)
    repo = _repo_dir()
    work = os.environ.get("TEW_WORK")
    if work:
        work = os.path.abspath(os.path.expanduser(work))
    elif repo:
        work = os.path.join(os.path.dirname(repo), "dump", "characters")
    if work:
        candidate = os.path.join(work, path)
        if os.path.exists(candidate):
            return candidate
    return os.path.abspath(path)


def _arguments():
    argv = sys.argv
    if "--" in argv:
        args = argv[argv.index("--") + 1:]
    else:
        args = []
    if args:
        glb = _resolve(args[0])
        outdir = _resolve(args[1]) if len(args) > 1 else os.path.dirname(glb)
        return glb, outdir
    defaults = _default_paths()
    if defaults is None:
        raise SystemExit("blender_check.py: pass <glb> <out_dir> after '--', "
                         "or set TEW_WORK")
    return defaults


GLB, OUTDIR = _arguments()
os.makedirs(OUTDIR, exist_ok=True)

if bpy.app.background:
    bpy.ops.wm.read_factory_settings(use_empty=True)
else:
    # The GUI keeps its context across runs; clear the objects in place so a
    # repeated run does not stack a second import on top of the first one.
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

bpy.ops.import_scene.gltf(filepath=GLB)

arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
meshes = [o for o in bpy.data.objects if o.type == "MESH"]
empties = [o for o in bpy.data.objects if o.type == "EMPTY"]

say("=== import report ===")
say("file: %s" % GLB)
say("armatures: %d" % len(arms))
for a in sorted(arms, key=lambda x: -len(x.data.bones)):
    say("  armature %-20s bones %4d  dims %s"
        % (a.name, len(a.data.bones),
           " x ".join("%.3f" % v for v in a.dimensions)))
arm = max(arms, key=lambda a: len(a.data.bones)) if arms else None
say("using armature: %s (%d bones)"
    % (arm.name if arm else "-", len(arm.data.bones) if arm else 0))

# the imported pose is the bind pose; keep it so clear_pose() can restore it
BIND = {}
if arm:
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
    BIND = {pb.name: (pb.location.copy(), pb.rotation_quaternion.copy(),
                      pb.scale.copy()) for pb in arm.pose.bones}
    angles = [2.0 * math.acos(min(1.0, abs(BIND[pb.name][1].w)))
              for pb in arm.pose.bones]
    say("bind pose basis: %d/%d joints have a non-identity rotation, max %.1f deg"
        % (sum(1 for a in angles if a > 1e-4), len(angles),
           math.degrees(max(angles))))

say("meshes: %d" % len(meshes))
for m in meshes:
    arm_mods = [mo for mo in m.modifiers if mo.type == "ARMATURE"]
    target = arm_mods[0].object.name if arm_mods else None
    bound = bool(arm_mods) and m.parent is not None
    note = "" if m.name != "Icosphere" else "  (bone display shape, not model)"
    say("  %-20s verts %6d  armature modifier %-6s -> %-20s parent %-20s %s%s"
        % (m.name, len(m.data.vertices), bool(arm_mods), target,
           m.parent.name if m.parent else None,
           "BOUND" if bound else "NOT BOUND", note))

helpers = sorted(o.name for o in empties if "normalmap" in o.name.lower())
say("helper nodes (name contains 'normalmap'): %d" % len(helpers))
say("  types: %s" % sorted({o.type for o in empties if "normalmap" in o.name.lower()}))
say("  names: %s" % ", ".join(helpers))
say("  bones with 'normalmap' in the name: %d"
    % sum(1 for b in (arm.data.bones if arm else []) if "normalmap" in b.name))

# evaluated bounds: a mesh that is missing from the view layer evaluates at the
# wrong scale, so this is reported explicitly
say("mesh world bounds (evaluated, bind pose):")
depsgraph = bpy.context.evaluated_depsgraph_get()
for m in meshes:
    if m.name == "Icosphere":
        continue
    evaluated = m.evaluated_get(depsgraph)
    cos = [evaluated.matrix_world @ v.co for v in evaluated.data.vertices]
    if not cos:
        say("  %-20s no evaluated vertices" % m.name)
        continue
    say("  %-20s height %.4f  min %s  max %s  in view layer: %s"
        % (m.name,
           max(c.z for c in cos) - min(c.z for c in cos),
           tuple(round(min(c[i] for c in cos), 4) for i in range(3)),
           tuple(round(max(c[i] for c in cos), 4) for i in range(3)),
           m.name in bpy.context.view_layer.objects))

# ---------------------------------------------------------------- hinges
# Blender is Z-up after the importer: +X forward, +Y his left, +Z up.
TARGETS = {                    # joint -> (target bone, desired movement)
    "jaw": ("jaw_tip", mathutils.Vector((0.0, 0.0, -1.0))),
    "l_forearm": ("l_hand", None),
    "r_forearm": ("r_hand", None),
    "l_shin": ("l_foot", mathutils.Vector((-1.0, 0.0, 0.35))),
    "r_shin": ("r_foot", mathutils.Vector((-1.0, 0.0, 0.35))),
}
AX = {"X": mathutils.Vector((1.0, 0.0, 0.0)),
      "Y": mathutils.Vector((0.0, 1.0, 0.0)),
      "Z": mathutils.Vector((0.0, 0.0, 1.0))}
ANG = 30.0


def clear_pose():
    """Restore the imported bind pose.

    The importer stores each joint's scale (the file's 1/128 unit factor) in
    the pose bone, so resetting scale to 1 would rebuild the skeleton 128x too
    large.  Restore the values exactly as imported instead.
    """
    for pb in arm.pose.bones:
        location, quaternion, scale = BIND[pb.name]
        pb.location = location
        pb.rotation_quaternion = quaternion
        pb.scale = scale
    bpy.context.view_layer.update()


def bone_head(name):
    return (arm.matrix_world @ arm.pose.bones[name].head).copy()


def trial(joint, axis_name, sign, deg):
    clear_pose()
    arm.pose.bones[joint].rotation_quaternion = (
        BIND[joint][1] @ mathutils.Quaternion(AX[axis_name], math.radians(deg) * sign))
    bpy.context.view_layer.update()


say("")
say("=== hinge axes measured in Blender (bone-local X/Y/Z, 30 deg) ===")
best = {}
if arm:
    for joint, (target, fixed) in TARGETS.items():
        if joint not in arm.pose.bones:
            say("  %-12s skipped: joint not in armature" % joint)
            continue
        if target not in arm.pose.bones:
            say("  %-12s skipped: target %s not in armature" % (joint, target))
            continue
        if fixed is None:                       # elbow: hand toward the shoulder
            shoulder = "%s_shoulder" % joint[0]
            if shoulder not in arm.pose.bones:
                say("  %-12s skipped: %s not in armature" % (joint, shoulder))
                continue
            fixed = (bone_head(shoulder) - bone_head(target)).normalized()
        clear_pose()
        p0 = bone_head(target)
        pick = None
        for axis_name in ("X", "Y", "Z"):
            for sign in (+1, -1):
                trial(joint, axis_name, sign, ANG)
                d = bone_head(target) - p0
                along = float(d.dot(fixed))
                side = float((d - along * fixed).length)
                score = along - 0.35 * side
                if pick is None or score > pick[0]:
                    pick = (score, axis_name, sign, float(d.length),
                            tuple(round(v, 4) for v in d))
        best[joint] = pick
        say("  %-12s -> local %s%+d   moved %.4f   d=%s"
            % (joint, pick[1], pick[2], pick[3], pick[4]))
    clear_pose()

# cross-check against the exporter's hinge table (glTF local axes)
hinges_path = os.path.join(os.path.dirname(os.path.dirname(GLB)), "rig", "hinges.json")
if not os.path.isfile(hinges_path):
    repo = _repo_dir()
    if repo:
        hinges_path = os.path.join(os.path.dirname(repo), "dump", "characters",
                                   "rig", "hinges.json")
if os.path.isfile(hinges_path):
    import json
    with open(hinges_path, encoding="utf-8") as fh:
        table = json.load(fh)["joints"]
    say("")
    say("cross-check with %s:" % hinges_path)
    for joint, pick in sorted(best.items()):
        entry = table.get(joint)
        if not entry:
            say("  %-12s (not in the table)" % joint)
            continue
        local = entry.get("local", [0, 0, 0])
        k = max(range(3), key=lambda i: abs(local[i]))
        letter = "XYZ"[k]
        sign = 1 if local[k] > 0 else -1
        say("  %-12s Blender %s%+d   export table %s%+d   %s"
            % (joint, pick[1], pick[2], letter, sign,
               "MATCH" if (pick[1], pick[2]) == (letter, sign) else "DIFFERENT"))
else:
    say("")
    say("(no rig/hinges.json for the cross-check; passing the glb from out/ "
        "finds it next to the work folder)")

# ---------------------------------------------------------------- render
scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x = 900
scene.render.resolution_y = 900
scene.render.film_transparent = False
shading = scene.display.shading
shading.light = "STUDIO"
shading.color_type = "MATERIAL"
shading.show_shadows = True
shading.background_type = "VIEWPORT"
shading.background_color = (0.18, 0.19, 0.20)

camera_data = bpy.data.cameras.new("tew_check_cam")
camera = bpy.data.objects.new("tew_check_cam", camera_data)
scene.collection.objects.link(camera)
scene.camera = camera
camera_data.lens = 60


def aim(location, target):
    camera.location = location
    direction = mathutils.Vector(target) - camera.location
    camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def shot(name, location=(1.6, 0.9, 0.55), target=(0.0, 0.0, 0.38)):
    aim(location, target)
    scene.render.filepath = os.path.join(OUTDIR, name + ".png")
    bpy.ops.render.render(write_still=True)
    say("rendered %s" % scene.render.filepath)


say("")
say("=== renders (%s) ===" % OUTDIR)
shot("blender_bind")

POSES = {
    "jaw": [("jaw", 18.0)],
    "elbow": [("l_forearm", 60.0), ("r_forearm", 60.0)],
    "knee": [("l_shin", 60.0), ("r_shin", 60.0)],
}
for pose, entries in POSES.items():
    clear_pose()
    for joint, deg in entries:
        if joint not in best:
            say("  %s: skipped %s (no hinge measured)" % (pose, joint))
            continue
        axis_name, sign = best[joint][1], best[joint][2]
        arm.pose.bones[joint].rotation_quaternion = (
            BIND[joint][1] @ mathutils.Quaternion(
                AX[axis_name], math.radians(deg) * sign))
    bpy.context.view_layer.update()
    shot("blender_" + pose)
    if pose == "jaw":
        # close-up so the open jaw is unambiguous at this render size
        shot("blender_jaw_face", location=(0.85, 0.42, 0.73),
             target=(0.03, 0.0, 0.665))
clear_pose()

with open(os.path.join(OUTDIR, "blender_report.txt"), "w", encoding="utf-8") as fh:
    fh.write("\n".join(LOG) + "\n")
say("")
say("=== done ===")
