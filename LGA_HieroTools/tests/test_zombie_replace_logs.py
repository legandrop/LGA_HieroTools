"""Fix Zombies y Replace Clip: el log no fuerza el disco y conserva la ultima linea si NKS se cae."""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
EDIT = ROOT / "LGA_NKS_Edit_Panel_py"
SCRIPTS = ("LGA_NKS_FixZombieClips.py", "LGA_NKS_ReplaceClip.py")


class Clip:
    """Clip falso; hace tambien de Clip, BinItem, MediaSource y track."""

    def __init__(self, name, zombie=False, crash=False):
        self._name, self.zombie, self.crash = name, zombie, crash

    def name(self):
        return self._name

    def _self(self):
        return self

    source = binItem = mediaSource = parentTrack = project = _self

    def parentBin(self):
        if self.zombie:
            raise RuntimeError("Model is null")
        return self

    def fileinfos(self):
        return [types.SimpleNamespace(filename=lambda: "C:/x/%s.exr" % self._name)]

    def isMediaPresent(self):
        return True

    def sourceIn(self):
        return 0

    sourceOut = sourceIn

    def color(self):
        return None

    def replaceClips(self, _path):
        if self.crash:
            os._exit(3)  # como una caida: sin cerrar archivos ni vaciar nada
        self.zombie = False


def load(script, log, clips=()):
    core, ui = types.ModuleType("hiero.core"), types.ModuleType("hiero.ui")
    core.EffectTrackItem = type("Effect", (), {})
    sequence = mock.MagicMock()
    sequence.name.return_value = "SEQ"
    sequence.videoTracks.return_value = [list(clips)]
    ui.activeSequence = lambda: sequence
    hiero = types.ModuleType("hiero")
    hiero.core, hiero.ui = core, ui
    messages, adapter = mock.MagicMock(), mock.MagicMock()
    fakes = {
        "hiero": hiero, "hiero.core": core, "hiero.ui": ui,
        "LGA_NKS_Shared": types.ModuleType("LGA_NKS_Shared"),
        "LGA_NKS_Shared.LGA_NKS_MessageBox": messages,
        "LGA_NKS_Shared.LGA_NKS_ReplacedClipBin": mock.MagicMock(),
        "LGA_NKS_Shared.LGA_QtAdapter_HieroTools": adapter,
    }
    with mock.patch.dict(sys.modules, fakes):
        spec = importlib.util.spec_from_file_location("zombie_log_test", str(EDIT / script))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    module.LOG_PATH = str(log)
    module.said = messages
    return module


class ZombieReplaceLogTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.log = Path(temp.name) / "tool.log"

    def test_no_line_forces_the_disk(self):
        for script in SCRIPTS:
            module = load(script, self.log)
            with mock.patch.object(os, "fsync") as fsync:
                module._abrir_log()
                for number in range(341):
                    module.debug_print("linea", number)
                module._cerrar_log()
            self.assertEqual(fsync.call_count, 0, script)
            self.assertEqual(len(self.log.read_text(encoding="utf-8").splitlines()), 342)

    def test_each_line_is_out_of_the_process_at_once(self):
        for script in SCRIPTS:
            module = load(script, self.log)
            module._abrir_log()
            module.debug_print("ultima antes de caerse")
            text = self.log.read_text(encoding="utf-8")
            module._cerrar_log()
            self.assertTrue(text.endswith("ultima antes de caerse\n"), script)

    def test_last_line_survives_a_crash_in_replace_clips(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import test_zombie_replace_logs as t; "
                "t.load(t.SCRIPTS[0], sys.argv[2], [t.Clip('A'), t.Clip('B', True, True)]).main()")
        done = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT / "tests"), str(self.log)], timeout=30)
        self.assertEqual(done.returncode, 3)
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines()[-1], "  -> replaceClips(C:/x/B.exr)")

    def test_same_lines_and_message(self):
        module = load(SCRIPTS[0], self.log, [Clip("A"), Clip("B", True)])
        module.main()
        self.assertEqual(self.log.read_text(encoding="utf-8").splitlines()[1:], [
            "Secuencia: SEQ  clips a revisar: 2", "[A] A", "[B] B", "  sin bin padre (Model is null)", "  ZOMBIE",
            "Zombies encontrados: 1", "Arreglando 'B' (B)", "  ruta: C:/x/B.exr", "  media presente: True",
            "  -> replaceClips(C:/x/B.exr)", "  'B' arreglado", "Arreglados: 1  sin arreglar: 0"])
        module.said.show_info.assert_called_once_with(
            None, "Fix Zombies", "Checked 2 clips.\nFixed 1 of 1 broken clips.")


if __name__ == "__main__":
    unittest.main()
