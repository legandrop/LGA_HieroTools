"""
scan_versions() escanea con el undo de Nuke apagado, y solo escanea. Sin Nuke.
"""

import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from LGA_NKS_Shared import LGA_NKS_VersionScan as version_scan


class Undo:
    """Como nuke.Undo: cada enable() deshace un disable()."""

    def __init__(self, depth=0):
        self.depth, self.calls = depth, []

    def disabled(self):
        return self.depth > 0

    def disable(self):
        self.depth += 1
        self.calls.append("disable")

    def enable(self):
        self.depth -= 1
        self.calls.append("enable")


class ScanUndoTest(unittest.TestCase):
    def scan(self, undo, error=None):
        """Corre scan_versions() y devuelve (resultado, undo apagado en cada escritura)."""
        seen = []

        class Scanner:
            def doScan(self, version):
                seen.append(undo.disabled())
                if error:
                    raise error
                return ["v001"]

            def getFilename(self, version):
                return "path"

            def findNewVersionsInPath(self, pattern):
                return ["VEN_v002"]

            def filterVersion(self, bin_item, path):
                return True

            def sortVersions(self, files):
                return files

            def insertVersions(self, bin_item, files):
                seen.append(undo.disabled())
                return files

        core = types.SimpleNamespace(VersionScanner=Scanner)
        modules = {
            "hiero": types.SimpleNamespace(core=core),
            "hiero.core": core,
            "nuke": types.SimpleNamespace(Undo=undo),
        }
        version = types.SimpleNamespace(parent=object)
        with mock.patch.dict(sys.modules, modules), \
             mock.patch.object(version_scan, "sibling_names", lambda path: ["pattern"]):
            return version_scan.scan_versions(version), seen

    def test_las_dos_formas_de_agregar_van_sin_undo_y_despues_vuelve(self):
        undo = Undo()
        self.assertEqual(self.scan(undo), (["v001", "VEN_v002"], [True, True]))
        self.assertEqual((undo.calls, undo.disabled()), (["disable", "enable"], False))

    def test_con_un_error_vuelve_igual(self):
        undo = Undo()
        with self.assertRaises(RuntimeError):
            self.scan(undo, RuntimeError())
        self.assertFalse(undo.disabled())

    def test_si_otro_lo_apago_no_se_toca(self):
        undo = Undo(depth=1)
        self.assertEqual(self.scan(undo)[1], [True, True])
        self.assertEqual((undo.calls, undo.depth), ([], 1))
        with self.assertRaises(RuntimeError):
            self.scan(undo, RuntimeError())
        self.assertEqual((undo.calls, undo.depth), ([], 1))


if __name__ == "__main__":
    unittest.main()
