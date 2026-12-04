"""Pure checks for boots_route (no game needed).

    .venv\\Scripts\\python tests\\test_boots_route.py
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import boots_route as BR  # noqa: E402

STOCK = (b"material\r\n{\r\n"
         b"lppalbedoprogram lppalbedocharacterwithspec\r\n"
         b'diffusemap "characters/pl/pl0000/model/texture/pl0000_tools_C_NG"\r\n}\r\n')


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    return cond


def main():
    out = BR.decl_with_sheet(STOCK)
    ok = True
    ok &= check("program is the plain _onlyvmtrs program",
                b"lppalbedoprogram lppalbedocharacterwithspec_onlyvmtrs\r\n" in out)
    ok &= check("transmissionmap names the sheet, right after the program line",
                b'lppalbedocharacterwithspec_onlyvmtrs\r\ntransmissionmap '
                b'"characters/pl/pl0000/model/texture/pl0000_shoes"\r\n' in out)
    ok &= check("one line added, CRLF kept", out.count(b"\r\n") == STOCK.count(b"\r\n") + 1
                and b"\n" not in out.replace(b"\r\n", b""))
    ok &= check("no sssprogram added", b"sssprogram" not in out)
    print("ALL PASS" if ok else "SOME FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
