#!/usr/bin/env python3
"""shared_textures.py -- content-keyed caches for decoded textures.

`--all` must not decode the same atlas rect or `.bimage` once per character.
This module holds the shared folders and the small helpers the pipeline and the
decode steps use:

    <work>/_textures/vt_mip1/        vt_extract output (d/n/s), all atlases
    <work>/_textures/bimage/         decoded .bimage payloads (d/n/s/spec)
    <work>/_textures/coverage/       VT slot 0 alpha masks (see decode_vt_coverage)

Files are hard-linked into `<work>/<id>/textures/...` when possible (same
volume on Windows) and copied otherwise, so a per-character folder is still
self-contained.
"""
import hashlib
import json
import os
import shutil
from pathlib import Path

import config

ROOT = config.WORK / "_textures"
VT_DIR = ROOT / "vt_mip1"
VT_FULL = ROOT / "vt_full"
BIMAGE = ROOT / "bimage"
COVERAGE = ROOT / "coverage"
VERSION = 1


def safe(name):
    return (name or "").replace("\\", "/").strip("/").replace("/", "__")


def link_or_copy(src, dst):
    """Hard-link `src` to `dst` (copy on another volume / unsupported FS)."""
    src, dst = str(src), str(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        try:
            if os.path.samefile(src, dst):
                return dst
        except OSError:
            pass
        os.unlink(dst)
    try:
        os.link(src, dst)
    except (OSError, AttributeError):
        shutil.copyfile(src, dst)
    return dst


def file_key(path, extra=None):
    st = os.stat(path)
    h = hashlib.sha1()
    h.update(json.dumps({"v": VERSION, "path": os.path.basename(str(path)),
                         "size": st.st_size, "mtime": int(st.st_mtime),
                         "extra": extra}, sort_keys=True).encode())
    return h.hexdigest()


def package_stamp(pkg_name):
    p = config.BASE / (pkg_name + ".tangoresource")
    if not p.is_file():
        return None
    st = p.stat()
    return [st.st_size, int(st.st_mtime)]


def bimage_key(pkg_name, resource, mode):
    h = hashlib.sha1()
    h.update(json.dumps({"v": VERSION, "pkg": pkg_name,
                         "pkg_stamp": package_stamp(pkg_name),
                         "resource": resource, "mode": mode},
                        sort_keys=True).encode())
    return h.hexdigest()


def vt_dir(mip):
    return VT_FULL if int(mip) == 0 else VT_DIR
