"""La pausa del recolector compartida por los hilos de las tools."""

import gc
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from LGA_NKS_Shared.LGA_NKS_GcPause import pause_gc


class GcPauseTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(gc.enable)

    def test_vuelve_cuando_terminan_los_dos_en_cualquier_orden(self):
        for order in ((0, 1), (1, 0)):
            resumes = [pause_gc(), pause_gc()]
            resumes[order[0]]()
            resumes[order[0]]()  # repetirla no suelta la del otro
            self.assertFalse(gc.isenabled())
            resumes[order[1]]()
            self.assertTrue(gc.isenabled())

    def test_si_ya_estaba_apagado_queda_apagado(self):
        gc.disable()
        pause_gc()()
        self.assertFalse(gc.isenabled())


if __name__ == "__main__":
    unittest.main()
