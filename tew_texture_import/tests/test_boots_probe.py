"""Pure checks for scripts/boots_probe.py (no game, no Windows).  Run: python tests\\test_boots_probe.py"""
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(HERE))
import boots_probe as BP  # noqa: E402


class PureTests(unittest.TestCase):
    def fake_model(self):
        buf = bytearray(0x1B80E9 + 60)
        for off in BP.BOOT_OFFSETS:
            buf[off:off + 52] = BP.OLD_MAT
        return bytes(buf)

    def test_model_swaps_exactly_five_strings(self):
        before = self.fake_model()
        after = BP.boots_model(before)
        self.assertEqual(len(after), len(before))
        for off in BP.BOOT_OFFSETS:
            self.assertEqual(after[off:off + 52], BP.NEW_MAT)
        self.assertEqual(after.count(BP.OLD_MAT), 0)

    def test_model_refuses_wrong_offset(self):
        bad = bytearray(self.fake_model())
        bad[BP.BOOT_OFFSETS[2]:BP.BOOT_OFFSETS[2] + 52] = b"x" * 52
        with self.assertRaises(SystemExit):
            BP.boots_model(bytes(bad))

    def test_decl_changes_program_only(self):
        stock = (b"lppalbedoprogram  lppalbedocharacterwithspec\r\n"
                 b"diffusemap \"characters/pl/pl0000/model/texture/pl0000_tools_C_NG\"\r\n"
                 b"usevirtualmapping 1\r\n")
        out = BP.boots_decl(stock)
        self.assertIn(b"lppalbedoprogram  lppalbedocharacterwithspec_onlyvmtrs\r\n", out)
        self.assertEqual(out.replace(b"_onlyvmtrs", b""), stock)

    def test_decl_refuses_sss(self):
        with self.assertRaises(SystemExit):
            BP.boots_decl(b"lppalbedoprogram lppalbedocharacterwithspec\nsssprogram ssssskin\n")

    def test_shader_source_is_single_output(self):
        src = BP.shader_source("magenta").decode("ascii")
        self.assertIn("SV_Target0", src)
        self.assertNotIn("SV_Target1", src)
        self.assertIn("float4(1.0, 0.0, 1.0, 1.0)", src)


if __name__ == "__main__":
    unittest.main()
