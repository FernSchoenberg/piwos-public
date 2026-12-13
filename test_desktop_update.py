import unittest
from desktop_update import select_release, checksum_for, version_tuple

class UpdateTests(unittest.TestCase):
    def test_selection(self):
        def release(tag, asset, draft=False):
            return dict(tag_name=tag,draft=draft,assets=[{"name":asset},{"name":"SHA256SUMS.txt"}])
        name="PIWOS-macOS-arm64.dmg"
        releases=[release("windows-v9.0.0-beta",name),release("macos-v1.0.0-beta","PIWOS-macOS-x86_64.dmg"),
                  release("macos-v0.2.0-beta",name),release("macos-v0.9.0-beta",name,True),
                  release("macos-v0.10.0-beta",name),release("macos-v0.1.0-beta",name)]
        self.assertEqual(select_release(releases,"macos",name,"0.1.1")["version"],"0.10.0")
        self.assertIsNone(select_release(releases,"macos",name,"0.10.0"))
    def test_combined_release(self):
        windows = "PIWOS-Windows-x64.exe"
        arm = "PIWOS-macOS-arm64.dmg"
        intel = "PIWOS-macOS-x86_64.dmg"
        def release(tag, names):
            return dict(tag_name=tag, draft=False, assets=[{"name":n} for n in names])
        all_assets = [windows, arm, intel, "SHA256SUMS.txt"]
        releases = [release("desktop-v0.2.0-beta", all_assets),
                    release("windows-v0.2.0-beta", [windows, "SHA256SUMS.txt"]),
                    release("macos-v0.2.0-beta", [arm, intel, "SHA256SUMS.txt"]),
                    release("desktop-v9.0.0-beta", [windows, arm, intel])]
        for family, name in (("windows", windows), ("macos", arm), ("macos", intel)):
            self.assertEqual(select_release(releases, family, name, "0.1.5")["tag"], "desktop-v0.2.0-beta")
            self.assertIsNone(select_release(releases, family, name, "0.2.0"))
        self.assertIsNone(select_release([release("desktop-v9.0.0-beta", [windows, "SHA256SUMS.txt"])], "macos", arm, "0.1.5"))
    def test_checksum(self):
        digest="a"*64
        self.assertEqual(checksum_for(digest+"  file.dmg\n","file.dmg"),digest)
        for text in ("",digest+"  other.dmg",digest+"  file.dmg\n"+digest+"  file.dmg"):
            with self.assertRaises(ValueError):
                checksum_for(text,"file.dmg")
    def test_version(self):
        self.assertGreater(version_tuple("0.10.0"),version_tuple("0.9.0"))
        with self.assertRaises(ValueError):
            version_tuple("0.1")
