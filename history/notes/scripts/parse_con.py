#!/usr/bin/env python3
"""Build the con__* registry parts from Command_console (read-only).

Usage: python3 -I parse_con.py <CC_dir> <KB_dir>
Reads  <CC>/console_cmds.md  and  <CC>/cvars.md
Writes <KB>/registries/_parts/con__console_commands.csv
       <KB>/registries/_parts/con__cvars.csv
       <KB>/registries/_parts/con__exe_addresses.csv
       <KB>/registries/_parts/con__open_items.csv
The exe-address and open-item rows are hand-curated below, each with its source.
"""
import csv
import os
import re
import sys
from collections import Counter

CC, KB = sys.argv[1], sys.argv[2]
PARTS = os.path.join(KB, "registries", "_parts")
os.makedirs(PARTS, exist_ok=True)


def read_lines(path):
    with open(path, encoding="utf-8") as f:
        return f.read().splitlines()


def sections(lines):
    """Map each '## ' heading to the lines under it (### kept inside)."""
    out, cur = {}, None
    for ln in lines:
        if ln.startswith("## "):
            cur = ln
            out[cur] = []
        elif cur is not None:
            out[cur].append(ln)
    return out


def find_section(secs, prefix):
    hits = [k for k in secs if k.startswith(prefix)]
    assert len(hits) == 1, (prefix, hits)
    return secs[hits[0]]


def clean(cell):
    return cell.strip().strip("`").strip()


ROW_2COL = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*(.*?)\s*\|\s*$")
ROW_3COL = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*([^|]*?)\s*\|\s*(.*?)\s*\|\s*$")
ROW_HANDLER = re.compile(r"^\|\s*`([^`]+)`\s*\|\s*([^|]*?)\s*\|\s*(.*?)\s*\|\s*$")
HEX = re.compile(r"^0x[0-9A-Fa-f]+$")

# ---------------------------------------------------------------- console commands
csecs = sections(read_lines(os.path.join(CC, "console_cmds.md")))

func_rows = []
for ln in find_section(csecs, "## Functional console commands"):
    m = ROW_HANDLER.match(ln)
    if m:
        func_rows.append((m.group(1), clean(m.group(2)), m.group(3)))

syntax = {}
for ln in find_section(csecs, "## Command syntax and arguments"):
    m = ROW_3COL.match(ln)
    if m:
        syntax[m.group(1)] = clean(m.group(2))

stub_rows = []
for ln in find_section(csecs, "## Registered no-op stubs"):
    m = ROW_HANDLER.match(ln)
    if m:
        stub_rows.append((m.group(1), clean(m.group(2)), m.group(3)))

removed_rows = []
for ln in find_section(csecs, "## Removed in the shipping retail build"):
    m = ROW_2COL.match(ln)
    if m:
        removed_rows.append((m.group(1), m.group(2)))

# C0 (console_tools_check.md, 2026-11-17) handler addresses to compare against console_cmds.md
C0_HANDLERS = {
    "listImages": "0x140237890",
    "findImageInMaterial": "0x1402373B0",
    "writeImage": "0x140238CD0",
    "testImage": "0x140285440",
    "reloadNonVirtualMaterials": "0x140238700",
    "find": "0x140042600",
}

DESC_DASH = {"", "—", "-"}
SRC_FUNC = "console_cmds.md §Functional"
SRC_STUB = "console_cmds.md §no-op stubs"
SRC_REM = "console_cmds.md §Removed"
C0_SRC = "tew_texture_import/docs/console_tools_check.md (C0, 2026-11-17)"

cmd_out = []
seen = Counter()


def add_cmd(name, handler, status, result, source, gated="no", tested="no"):
    seen[name.lower()] += 1
    cmd_out.append({
        "name": name, "handler_addr": handler, "status": status,
        "gated": gated, "tested_in_game": tested, "result": result,
        "source": source,
    })


def extra(name, desc):
    parts = []
    if name in syntax:
        parts.append("syntax: " + syntax[name])
    if desc not in DESC_DASH:
        parts.append("desc: " + desc)
    return (" | " + " | ".join(parts)) if parts else ""


for name, handler, desc in func_rows:
    if not HEX.match(handler):
        status, res_h = "unknown", "handler not given in console_cmds.md"
    else:
        status, res_h = "works", "static only: real handler registered; not run in game"
    res = res_h + extra(name, desc)
    src = SRC_FUNC
    if name in C0_HANDLERS and handler.upper() != C0_HANDLERS[name].upper():
        print("HANDLER MISMATCH", name, handler, C0_HANDLERS[name])
    add_cmd(name, handler, status, res, src)

for name, handler, desc in stub_rows:
    res = "static: handler is an empty return (prints nothing); accepted, no action" + extra(name, desc)
    add_cmd(name, handler, "stub", res, SRC_STUB)

for name, desc in removed_rows:
    res = ("static: prints 'CONSOLE COMMAND REMOVED IN SHIPPING RETAIL'; no action; "
           "no gate to re-enable (C0 §1c)")
    if desc not in DESC_DASH:
        res += " | original desc: " + desc
    add_cmd(name, "", "removed", res, SRC_REM)

# Corrections from C0 (newer, 2026-11-17) and from the uncommitted working copy
for row in cmd_out:
    if row["name"] == "vt_setSource":
        row["handler_addr"] = "0x1402D4C00"
        row["status"] = "works"
        row["result"] = ("static (C0, 2026-11-17): live command, handler FUN_1402D4C00 builds "
                         "../virtualtextures/<name>_vmtr.pages and calls idVirtualTexture::SetSource; "
                         "fatal if missing. ~~stub at 0x140A2B800 (console_cmds.md, 2026-11-06)~~ "
                         "-> live (2026-11-17). Open item CON-05")
        row["source"] = C0_SRC + "; " + SRC_STUB
    if row["name"] in C0_HANDLERS and row["name"] != "find":
        row["result"] += " | C0 handler verified in FUN_1402377C0 registration; dispatch ungated (C0 §1c)"
        row["source"] = C0_SRC
    if row["name"] == "find":
        row["result"] += " | C0 cross-check: handler 0x140042600 agrees"

dups = [n for n, c in seen.items() if c > 1]
print("console: functional", len(func_rows), "stub", len(stub_rows), "removed", len(removed_rows),
      "total rows", len(cmd_out), "dups", dups)
print("status counts", Counter(r["status"] for r in cmd_out))

# ---------------------------------------------------------------- cvars
vsecs = sections(read_lines(os.path.join(CC, "cvars.md")))
full = find_section(vsecs, "## Full list")
ROW_CVAR = None
cv_rows = []
for ln in full:
    s = ln.strip()
    if not s.startswith("| `"):
        continue
    parts = s[1:-1].split("|")  # drop the outer pipes
    name = parts[0].strip().strip("`")
    default = parts[1].strip().strip("`").strip()
    fl = parts[2].strip()
    flags_blank = not re.match(r"^0x[0-9A-Fa-f]+$", fl)
    flags = 0 if flags_blank else int(fl, 16)
    rf = parts[3].strip()
    refs_blank = not rf.isdigit()
    refs = 0 if refs_blank else int(rf)
    desc = "|".join(parts[4:]).strip()
    cv_rows.append((name, default, flags, refs, desc, flags_blank or refs_blank))

cv_names = [r[0] for r in cv_rows]
cv_dups = [n for n, c in Counter(cv_names).items() if c > 1]
print("cvars parsed", len(cv_rows), "dups", cv_dups)


def runtime_flags(f):
    # C0 §1 registration rule
    if (f & 0x1C010) == 0:
        return f | 0x8
    return (f & ~0x8) | 0x10


def settable(r):
    # C0 §1 set gate (productionMode is 3, so 3 < productionMode is false)
    if r & 0x4000:
        return "refused: command line only (0x4000)"
    if r & 0x8000:
        return "refused: read only (0x8000)"
    if r & 0x10:
        return "console set OK (0x10)"
    return "refused silently from console (no 0x10); launch line unproven"


OBJ = {
    "com_production": "0x149C9D440",
    "com_forcePreproduction": "0x1422588E0",
    "com_productionTestBuild": "0x142257340",
}
PLAN_NOTE = {
    "resource_loadLooseFiles": "C0 read site 0x140084D9F; the loose-first wrapper, default 1",
    "resource_showLoads": "C0: 8 read sites 0x1400806F1..0x140081CB3",
    "resource_showLoadFileFromPackage": "C0: 2 sites 0x1400867A2, 0x14008695A",
    "resourceLoader_verbose": "C0: 2 sites 0x1400822FC, 0x1400826F6 (gates 'ResourceLoader: call load')",
    "fs_debug": "C0: 11 sites 0x140D53AA9..0x140D7D3EB",
    "fs_reportReads": "C0: 1 site 0x140D7CE8C",
    "image_allowreloads": "C0: 1 site 0x14022CAE0 (FUN_14022cac0); cached 0x14294D518",
    "resource_packageStaysResident": "C0: 1 site 0x1400878B9",
    "vt_filePath": "C0: 0 read sites; written by VT init with force=1; dead for override",
    "vt_filePathVmtrOverride": "C0: 0 read sites; dead for override",
    "vt_loadDevlopmentVMTRPages": "C0: 3 sites 0x140087404, 0x1401CF94F, 0x1402D57C2",
    "vt_allowDevelopmentPages": "C0: 3 sites 0x1401CF949, 0x1402D5598, 0x1402D57B9",
    "vt_genMissingPages": "C0: 7 sites; writes page files; do not use",
    "com_production": "C0: cached 0x149C9D468 has no xrefs",
    "com_forcePreproduction": "C0: cached 0x142258908 has no xrefs",
    "com_productionTestBuild": "C0: only read FUN_14003fde0 (other vtable)",
    "resource_dumpfiles": "C0: cached 0x1428CD458; opposite direction (package -> loose)",
    "fs_basepath": "C0 §1b: refused from console; proves startup uses force setter",
    "fs_savepath": "C0 §1b: refused from console",
    "fs_installpath": "C0 §1b: refused from console",
    "fs_generatedPath": "C0 §1b: refused from console",
    "com_allowConsole": "console_session_1 §3: default.cfg sets 1 (config overrides default 0)",
}

cvar_out = []
for name, default, flags, refs, desc, flags_blank in cv_rows:
    r = runtime_flags(flags)
    notes = []
    if desc:
        notes.append(desc)
    if refs == 0:
        notes.append("no reads found in cvars.md (inert per cvars.md)")
    if flags_blank:
        notes.append("cvars.md flags/refs cell blank (—); treated as 0")
    if name in PLAN_NOTE:
        notes.append(PLAN_NOTE[name])
    cvar_out.append({
        "name": name,
        "object_addr": OBJ.get(name, ""),
        "default": default,
        "flags": ("—" if flags_blank else "%#x" % flags) + "->%#x" % r,
        "settable_via": settable(r),
        "evidence": "static: cvars.md row (refs=%d); runtime flags by C0 §1 rule" % refs,
        "notes": " | ".join(notes),
        "source": "Command_console/cvars.md (Full list)",
    })

# ---------------------------------------------------------------- exe addresses (hand-curated)
GE = "tew_texture_import/docs/console_tools_check.md"
EXE = [
    # address, kind, name_or_role, meaning, evidence, source
    ("EvilWithin.exe", "build", "retail build fingerprint",
     "sha256 6310988039db58fc...14db, 39,395,328 B; all addresses below assume it",
     "static (sandbox.md §1: matches tew_map_export README)", "tew_texture_import/docs/sandbox.md"),
    ("0x149C9EE40", "VA (RVA 0x9C9EE40)", "productionMode (DAT_149c9ee40)",
     "global read by 194 sites; runtime value expected 3 (not read in game yet)",
     "static (gate_scan.txt: 3 writers)", GE + " §1a, §1d; ce_session_1.md §1"),
    ("0x140086060", "VA", "FUN_140086060 idLib::SetProduction (idResourceManagerLocal init, vtable 0x141565248 slot 0x08)",
     "chooses PROD_DEVELOPMENT (0) or PROD_PRODUCTION (4 then 3)", "static", GE + " §1a"),
    ("0x140087D60", "VA", "FUN_140087D60 (via [vtable+0x58]=0x1415652A0)",
     "always takes production branch; only return is return 1", "static", GE + " §1a"),
    ("0x140086151", "VA", "productionMode writer = 0", "dead branch in this build", "static (gate_scan)", GE + " §1d"),
    ("0x14008617A", "VA", "productionMode writer = 4", "production branch", "static (gate_scan)", GE + " §1d"),
    ("0x140086195", "VA", "productionMode writer = 3", "production branch, final value", "static (gate_scan)", GE + " §1d"),
    ("0x140084D90", "VA", "FUN_140084D90 loose-file open wrapper", "loose-first only when loadLooseFiles != 0 and productionMode <= 2", "static", GE + " §3"),
    ("0x140084D9F", "VA", "read site resource_loadLooseFiles", "cmp [0x1428CD4D8],0", "static", GE + " §3"),
    ("0x140084DAB", "VA", "cmp productionMode, 3", "productionMode >= 3 check", "static", "tew_texture_import/docs/ce_session_1.md §2"),
    ("0x140084DB2", "VA (EvilWithin.exe+84DB2)", "jge gate, patch A site", "bytes 7D 74 -> 90 90 disables gate (memory only; not run)",
     "static; patch NOT applied (CE session not run)", "tew_texture_import/docs/ce_session_1.md §2"),
    ("0x1428CD4D8", "VA", "cached resource_loadLooseFiles", "written only via cvar object; expected 1", "static", GE + " §1d"),
    ("0x1428CD458", "VA", "cached resource_dumpfiles", "0 writers outside cvar object", "static", GE + " §1d"),
    ("0x14294D518", "VA (EvilWithin.exe+294D518)", "cached image_allowreloads", "expected 0; CE §5 would set 1", "static", GE + " §1d; ce_session_1.md §1,§5"),
    ("0x14022CAE0", "VA", "image_allowreloads read site (FUN_14022cac0)", "reload gate when productionMode != 0", "static", GE + " §2"),
    ("0x149C9D440", "VA", "com_production cvar object", "flags 0x2; reads 0", "static", GE + " §1a"),
    ("0x149C9D468", "VA", "cached com_production", "no xrefs", "static", GE + " §1a"),
    ("0x1422588E0", "VA", "com_forcePreproduction cvar object", "flags 0x4001 (command line only); reads 0", "static", GE + " §1a"),
    ("0x142258908", "VA", "cached com_forcePreproduction", "no xrefs", "static", GE + " §1a"),
    ("0x142257340", "VA", "com_productionTestBuild cvar object", "flags 0x1; only read FUN_14003fde0", "static", GE + " §1a"),
    ("0x14003FDE0", "VA", "FUN_14003fde0 (return cvar != 0)", "slot in other vtable 0x141552478; not on SetProduction path", "static", GE + " §1a"),
    ("0x140D4D320", "VA", "console set handler", "gate: 0x4000, 0x8000, then (3<productionMode) or 0x10; else silent return", "static", GE + " §1"),
    ("0x140D4D4A0", "VA", "console toggle handler", "same gate as set", "static", GE + " §1"),
    ("0x140D4C1A0", "VA", "FUN_140d4c1a0 public cvar setter", "cvar vtable 0x1417B3768 slot 0x28; calls FUN_140d4bd00(cvar,val,force=1)", "static", GE + " §1b"),
    ("0x140D4BD00", "VA", "FUN_140d4bd00 cvar value apply", "applies 0x4000/0x8000/production checks only when force==0", "static", GE + " §1b"),
    ("0x140D4A150", "VA", "FUN_140d4a150 bare 'name value' fallback", "cvar vtable slot 0x68; force=0 (gated)", "static", GE + " §1b"),
    ("0x140D495C0", "VA", "FUN_140d495c0 cvar registration", "calls FUN_140d4aab0", "static", GE + " §1"),
    ("0x140D4AAB0", "VA", "FUN_140d4aab0 flag store", "stores flags at obj+0x48 after 0x1c010 adjustment", "static", GE + " §1"),
    ("0x140D5AFB0", "VA", "FUN_140d5afb0 command dispatcher", "walks command list, case-insensitive, no production or cheat check", "static", GE + " §1c"),
    ("0x140A2B800", "VA", "empty stub handler", "body is 'return'; used by 10 no-op stubs", "static (console_cmds.md)", "console_cmds.md §stubs"),
    ("0x141550388", "VA", "removed-notice format string", "CONSOLE COMMAND REMOVED IN SHIPPING RETAIL: %s %s", "static", GE + " §2"),
    ("0x1402377C0", "VA", "FUN_1402377C0 image command registration", "registers listImages, findImageInMaterial, writeImage, testImage, reloadNonVirtualMaterials", "static", GE + " §2"),
    ("0x140237890", "VA", "listImages handler", "modes: unloaded scratch files cubes covers isolated block active sorted touched classify oversized", "static", GE + " §2"),
    ("0x1402373B0", "VA", "findImageInMaterial handler", "1 arg (image name)", "static", GE + " §2"),
    ("0x140238CD0", "VA", "writeImage handler", "writeImage <destFile> <imageName>; writes TGA", "static", GE + " §2"),
    ("0x140285440", "VA", "testImage handler", "displays image on screen", "static", GE + " §2"),
    ("0x140238700", "VA", "reloadNonVirtualMaterials handler", "re-checks image file times via FUN_14022cac0", "static", GE + " §2"),
    ("0x1402D4C00", "VA", "FUN_1402D4C00 (vt_setSource handler per C0 §2)", "ALSO named as the VT init that writes vt_filePath; see CON-06", "static, role conflict in C0 doc", GE + " §2, §4"),
    ("0x140042600", "VA", "find handler", "finds console entries containing the search string", "static", "console_cmds.md; " + GE + " §2"),
    ("0x140D4F4C0", "VA", "dir handler", "directory listing (replaces removed List)", "static", GE + " §2"),
    ("0x140D4F280", "VA", "dirtree handler", "directory tree listing", "static", GE + " §2"),
    ("0x1415CAFF0", "VA", "SHGetKnownFolderPath helper for Saved Games", "saves/config/log location resolved via Saved Games known folder", "static", "tew_texture_import/docs/sandbox.md §3a"),
    ("0x1417B3768", "VA", "cvar system vtable", "slot 0x28 = FUN_140d4c1a0 (force setter)", "static", GE + " §1b"),
    ("0x141565248", "VA", "idResourceManagerLocal vtable", "slot 0x08 = SetProduction path", "static", GE + " §1a"),
    ("0x141552478", "VA", "other vtable containing FUN_14003fde0", "not the SetProduction virtual", "static", GE + " §1a"),
    ("0x140065C6D", "VA", "idConsoleLocal::Init call that registers print sink", "only caller of RegisterPrintListener", "static (layer_logging.md)", "layer_logging.md"),
    ("0x140D47F00", "VA", "RegisterPrintListener", "log writer never registered (layer_logging.md)", "static", "layer_logging.md"),
    ("0x140041B89", "VA", "idCommonLocal::Shutdown call to writer Close", "Close runs at shutdown; no open file if writer unlinked", "static", "layer_logging.md"),
    ("EvilWithin.exe+0x2258C68", "RVA", "idCommonLocal idLogFileWriter", "writer object; vtable 0x1552188 (layer_logging.md)", "static", "layer_logging.md"),
    ("EvilWithin.exe+0x226BF78", "RVA", "logFile cvar cached value", "patched value 2 (write and flush)", "static (layer_logging.md)", "layer_logging.md"),
    ("EvilWithin.exe+0x226BFF8", "RVA", "logFile_SystemRunning cached value", "patched value 1", "static (layer_logging.md)", "layer_logging.md"),
    ("0x1400822FC", "VA", "resourceLoader_verbose read site", "gates 'ResourceLoader: call load [%s]'", "static", GE + " §2"),
    ("0x1400826F6", "VA", "resourceLoader_verbose read site", "gates 'ResourceLoader: call delete [%s]'", "static", GE + " §2"),
    ("0x1400806F1..0x140081CB3", "VA", "resource_showLoads read sites (8)", "value 2 prints idResourceList::Load", "static", GE + " §2"),
    ("0x1400867A2, 0x14008695A", "VA", "resource_showLoadFileFromPackage read sites", "prints per-file package name", "static", GE + " §2"),
    ("0x1400878B9", "VA", "resource_packageStaysResident read site", "keeps packages in memory", "static", GE + " §2"),
    ("0x140D7CE8C", "VA", "fs_reportReads read site", "gates Read(%s,%i) prints", "static", GE + " §2"),
    ("0x140D53AA9..0x140D7D3EB", "VA", "fs_debug read sites (11)", "filesystem debug prints", "static", GE + " §2"),
    ("0x140087404, 0x1401CF94F, 0x1402D57C2", "VA", "vt_loadDevlopmentVMTRPages read sites", "vmtr/page table parse and development pages", "static", GE + " §2"),
    ("0x1401CF949, 0x1402D5598, 0x1402D57B9", "VA", "vt_allowDevelopmentPages read sites", "production: forces vt_packPageFiles=1 when 0", "static", GE + " §2"),
    ("0x1402CE120", "VA", "FUN_1402CE120 page-file writer", "used by vt_genMissingPages; magic 0x77339904", "static", GE + " §2"),
    ("0x14007E106..0x14085B3DA", "VA", "vt_genMissingPages read sites (7)", "writes missing pages", "static", GE + " §2"),
    ("0x140B5ABB0", "VA", "PLACEHOLDER", "", "", ""),
]
EXE = [e for e in EXE if e[2] != "PLACEHOLDER"]

# ---------------------------------------------------------------- open items (hand-curated)
OPEN = [
    # id, area, item, status, where_seen, next_step, source
    ("CON-01", "launch", "Launch-line '+set <cvar> <value>' for ordinary cvars is unproven (no literal '+set' or tokenizer found in exe)",
     "open - not run", "console_tools_check §1b; console_session_1 §2; addendum", "Run the §2 probe: '+set resourceLoader_verbose 1' then grep qconsole.log for 'ResourceLoader: call load'", "tew_texture_import/docs/console_session_1.md"),
    ("CON-02", "runtime", "productionMode = 3 is static only (never read in game)",
     "open - not run", "console_tools_check §1a/§1d; ce_session_1 §1", "Read EvilWithin.exe+9C9EE40 at main menu with CE (expected 3)", "tew_texture_import/docs/ce_session_1.md"),
    ("CON-03", "logging", "Contradiction: C0 says the engine writes base\\qconsole.log by default (logFile=1); layer_logging.md says qconsole.log is never created unless the writer is linked at runtime",
     "open - contradiction", "console_tools_check §5; console_session_1 §0 (relies on it); layer_logging.md (writer inert)",
     "Run one unpatched launch (no ew_layer_log) and check Saved Games base\\ for qconsole.log. Until then treat default logging as unproven", "layer_logging.md; console_tools_check.md"),
    ("CON-04", "logging", "Rename target of the log on clean exit: layer_logging.md says Saved Games\\...\\logs\\qconsole.log; the dated files are in the install folder logs\\ (e.g. 'Wed Nov 11 11.50.34 2026.log' whose header reads \"log file 'qconsole.log' opened\")",
     "open - contradiction", "<GAME_ROOT>\\logs\\ (2 files: Thu Nov 05, Wed Nov 11 2026)",
     "List Saved Games\\...\\The Evil Within (Epic)\\logs\\ (not mounted here) and compare with install logs\\", "layer_logging.md; mount TheEvilWithin/logs"),
    ("CON-05", "console", "vt_setSource: console_cmds.md (2026-11-06) says no-op stub at 0x140A2B800; C0 (2026-11-17) says live handler FUN_1402D4C00. Newer C0 used in registry",
     "open - static conflict", "console_cmds.md stubs table; console_tools_check §2",
     "Disassemble 0x140A2B800 and 0x1402D4C00 in Ghidra to confirm which is the vt_setSource handler", GE),
    ("CON-06", "console", "FUN_1402D4C00 is named both as the vt_setSource handler and as the VT init that writes vt_filePath",
     "open - static conflict", "console_tools_check §2 and §4", "Confirm one function or two (different address)", GE),
    ("CON-07", "docs", "console_cmds.md has uncommitted working-copy edits (+10 lines: teleportCam note; 'no console-to-file command' note that conflicts with CON-03)",
     "open - uncommitted", "git status in Command_console", "Decide whether to commit; re-check the logFile note after CON-03 is settled", "Command_console/console_cmds.md (git diff)"),
    ("CON-08", "sandbox", "Sandbox game has never been launched (copy + manifest + verify 0/0/0 done)",
     "not run", "sandbox.md §3, §6; checkpoint2; dump/texture_import/sandbox/verify_baseline.log",
     "Launch <sandbox>\\EvilWithin.exe directly; if EOS refuses, see sandbox.md §6", "tew_texture_import/docs/sandbox.md"),
    ("CON-09", "console-session-1", "Console session 1 status unclear: session/pl0010_hair_c_ng.tga exists (2048x2048 32-bpp TGA, 2026-11-17 13:20), but no baseline.log, screenshots, texture_dump folder or post-run qconsole copy",
     "unknown - partial evidence", "dump/texture_import/session/", "Confirm with user what was run and where the TGA came from; then re-run §1-§4 as needed", "tew_texture_import/docs/console_session_1.md"),
    ("CON-10", "console-session-2", "Console session 2 (clothes names + writeImage ground truth) not run: no plain-texture TGAs beyond pl0010_hair_c_ng",
     "not run", "console_session_2.md", "Run after CON-08 launch test", "tew_texture_import/docs/console_session_2.md"),
    ("CON-11", "ce", "Cheat Engine session 1 (productionMode/loadLooseFiles reads, patch A, patch B, hot reload) not run",
     "not run", "ce_session_1.md; no CE output in dump/", "Run only after CON-08; record the three value reads first", "tew_texture_import/docs/ce_session_1.md"),
    ("CON-12", "backup", "Profile backup (Saved Games, LocalAppData cache, registry) not found in dump/texture_import/session/; required before first sandbox launch",
     "not run", "sandbox.md §3a; console_session_1 §0", "Run the robocopy/reg export backup before any launch", "tew_texture_import/docs/sandbox.md"),
    ("CON-13", "swap", "Hair swap attempts 1 (loose base\\generated\\...) and 2 (magenta, base\\textures\\...) not run; donor files built 2026-11-17 10:26",
     "not run", "dump/texture_import/session/swap/ (swap_manifest.json)", "After CON-08, CON-12 and CON-02/CON-03 are settled", "tew_texture_import/docs/console_session_1.md §4-§5"),
    ("CON-14", "hot-reload", "reloadNonVirtualMaterials hot reload untested; needs image_allowreloads=1 which is launch-line unproven (CON-01)",
     "open - not run", "console_session_1 §6; ce_session_1 §5", "Test only if CON-01 passes or via CE patch", "tew_texture_import/docs/console_session_1.md §6"),
    ("CON-15", "live-cvar", "set_cvar_live.py writes the object value at +0x28 (flags +0x48, name +0x30); whether that is the same cell readers use (vs cached globals like 0x1428CD4D8) is untested. No run recorded",
     "open - not run", "Command_console/set_cvar_live.py docstring and body", "Read-back test on one harmless cvar (e.g. com_allowConsole) before relying on it", "Command_console/set_cvar_live.py"),
    ("CON-16", "config", "com_allowConsole default is 0 in cvars.md but default.cfg sets 1 (console_session_1 §3); base/default.cfg not in sources",
     "open - unverified", "cvars.md row; console_session_1 §3", "Read base/default.cfg from the install and record the effective value", "cvars.md; console_session_1.md"),
    ("CON-17", "paths", "Two Command_console copies: TheEvilWithin_old\\Command_console (workspace) and TheEvilWithin\\Command_console (also a git repo)",
     "open - unclear canonical copy", "mount: games/Epic/TheEvilWithin/Command_console", "Confirm which is canonical; registry rows here cite the _old copy", "paths.md"),
    ("CON-19", "cache", "FileCache000.bin (1 GiB, %LOCALAPPDATA%) could serve stale or old file data after a loose or package edit; untested",
     "open - not run", "sandbox.md §3a (cache 'regenerated'); console_session_1 §0",
     "After a test swap, check whether the game reads the loose file (log lines) with the cache present, then with the cache removed (backup first)",
     "tew_texture_import/docs/sandbox.md"),
    ("CON-18", "console", "Console dispatch 'not gated' rests on C0 reading FUN_140d5afb0 and five image handlers; not tested in game",
     "open - static only", "console_tools_check §1c", "Run listImages in game (CON-10 path) and record output", "tew_texture_import/docs/console_tools_check.md"),
]

# ---------------------------------------------------------------- write
def write(name, header, rows):
    path = os.path.join(PARTS, name)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            w.writerow(r)
    return path, len(rows)

CMD_HDR = ["name", "handler_addr", "status", "gated", "tested_in_game", "result", "source"]
CV_HDR = ["name", "object_addr", "default", "flags", "settable_via", "evidence", "notes", "source"]
EX_HDR = ["address", "kind", "name_or_role", "meaning", "evidence", "source"]
OI_HDR = ["id", "area", "item", "status", "where_seen", "next_step", "source"]

p1, n1 = write("con__console_commands.csv", CMD_HDR,
               [[r["name"], r["handler_addr"], r["status"], r["gated"], r["tested_in_game"], r["result"], r["source"]] for r in cmd_out])
p2, n2 = write("con__cvars.csv", CV_HDR,
               [[r["name"], r["object_addr"], r["default"], r["flags"], r["settable_via"], r["evidence"], r["notes"], r["source"]] for r in cvar_out])
p3, n3 = write("con__exe_addresses.csv", EX_HDR, EXE)
p4, n4 = write("con__open_items.csv", OI_HDR, OPEN)
for p, n in ((p1, n1), (p2, n2), (p3, n3), (p4, n4)):
    print("wrote", p, n, "rows")
settable_counts = Counter(r["settable_via"] for r in cvar_out)
print("cvar settable counts", dict(settable_counts))
