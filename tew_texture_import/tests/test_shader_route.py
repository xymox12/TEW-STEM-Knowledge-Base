"""Offline checks for scripts/shader_route.py (no game, no Windows).

    python tests/test_shader_route.py
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO))
import shader_route as S  # noqa: E402

STOCK = (b"material {\r\n\tlppalbedoprogram\tlppalbedocharacterwithspec\r\n"
         b"\tsssprogram\tssssskin\r\n\tssssstrength\t3.750000\r\n}\r\n")


def test_rewrite_decl():
    out = S.rewrite_decl(STOCK)
    assert b"lppalbedocharacterwithspec_onlyvmtrs\r\n\ttransmissionmap\t" \
           b'"characters/pl/pl0000/model/texture/pl00_clothes_tweed"\r\n' in out
    assert b"sssprogram\tssssskin" in out          # stock SSS stays
    assert S.rewrite_decl(out) == out              # idempotent
    assert b"ssssstrength\t1.500000" in S.rewrite_decl(STOCK, sss_strength=1.5)
    assert S.rewrite_decl(STOCK.replace(b"\r\n", b"\n")).count(b"\r") == 0


def test_rewrite_decl_refuses_other_programs():
    for bad in (STOCK.replace(b"withspec\r", b"withspec__tess\r"), b"nothing here\r\n"):
        try:
            S.rewrite_decl(bad)
        except SystemExit:
            continue
        raise AssertionError("expected a refusal")


def test_spec_gain():
    src = S.SHADER_SOURCE.read_text(encoding="ascii")
    assert S.apply_spec_gain(src, None) == src
    assert "SPEC_GAIN   = 0.15;" in S.apply_spec_gain(src, 0.15)


def test_payload_header():
    shipped = bytes.fromhex("deadbeef") + (3).to_bytes(4, "big") + b"DXBC"
    p = S.program_payload(shipped, b"DXBC" + b"\0" * 8)
    assert p[:4] == shipped[:4] and p[4:8] == (12).to_bytes(4, "big") and len(p) == 20
    try:
        S.program_payload(shipped, b"junk")
    except SystemExit:
        return
    raise AssertionError("non-DXBC accepted")


def test_no_game_files_in_shader_source():
    src = S.SHADER_SOURCE.read_bytes()
    assert src.isascii() and b"DXBC" not in src


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok  ", name)
