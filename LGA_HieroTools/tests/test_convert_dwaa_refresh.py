"""Convert to DWAA: mismos clips releidos que antes, con un solo recorrido del bin."""

import importlib.util
import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "LGA_NKS_Edit_Panel_py" / "LGA_NKS_ConvertToDWAA.py"


class Signal:
    def __init__(self, *args):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def disconnect(self, slot):
        self.slots.remove(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            slot(*args)


class QObject:
    def __init__(self, parent=None):
        pass


class Clip:
    def __init__(self, path, broken=False):
        self.path, self.broken, self.rescans = path, broken, 0

    def name(self):
        return os.path.basename(self.path or "sin media")

    def mediaSource(self):
        return self

    def fileinfos(self):
        return [types.SimpleNamespace(filename=lambda: self.path)] if self.path else []

    def rescan(self):
        if self.broken:
            raise RuntimeError("no se pudo releer")
        self.rescans += 1


class Project:
    def __init__(self, clips, broken=False):
        self.clips, self.broken = clips, broken

    def name(self):
        return "PROJA"


class Manager:
    def __init__(self):
        self.sequence_done, self.job_cancelled = Signal(), Signal()


class ConvertRefreshTest(unittest.TestCase):
    def setUp(self):
        self.projects, self.walks = [], 0
        hiero, core, ui = (types.ModuleType(n) for n in ("hiero", "hiero.core", "hiero.ui"))
        hiero.core, hiero.ui, core.Clip = core, ui, Clip
        core.projects = lambda: list(self.projects)
        core.findItemsInProject = self.walk
        qtcore = types.SimpleNamespace(QObject=QObject, QRunnable=QObject, Signal=Signal)
        package = types.ModuleType("LGA_NKS_Shared")
        package.__path__ = []
        fakes = {
            "hiero": hiero, "hiero.core": core, "hiero.ui": ui, "LGA_NKS_Shared": package,
            "LGA_NKS_Shared.LGA_QtAdapter_HieroTools": types.SimpleNamespace(QtCore=qtcore),
            "LGA_NKS_Shared.LGA_NKS_MessageBox": types.SimpleNamespace(show_info=lambda *a: None),
        }
        patcher = mock.patch.dict(sys.modules, fakes)
        patcher.start()
        self.addCleanup(patcher.stop)
        # El script abre su log al cargarse: sin archivo en las pruebas.
        log = mock.patch("logging.FileHandler", lambda *a, **k: __import__("logging").NullHandler())
        log.start()
        self.addCleanup(log.stop)
        spec = importlib.util.spec_from_file_location("convert_dwaa_test", str(SCRIPT))
        self.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.mod)
        self.mod.debug_print = lambda *a: None
        self.manager = Manager()
        self.coordinator = self.mod.ConvertCoordinator(self.manager, {})
        self.coordinator._rejected_before_scan = []

    def walk(self, project, kind):
        self.walks += 1
        if project.broken:
            raise RuntimeError("proyecto cerrado")
        return project.clips

    def original(self, folder):
        """refresh_clips_for_folder de v1.05, sin cambios de logica."""
        key = os.path.normcase(os.path.normpath(folder))
        refreshed = 0
        for project in list(self.projects):
            try:
                clips = self.walk(project, Clip)
            except Exception:
                continue
            for clip in clips:
                try:
                    filename = clip.mediaSource().fileinfos()[0].filename()
                    if os.path.normcase(os.path.normpath(os.path.dirname(filename))) != key:
                        continue
                    clip.rescan()
                    refreshed += 1
                except Exception:
                    pass
        return refreshed

    def fill(self):
        """Dos proyectos sanos y uno roto; carpetas repetidas, un clip roto y uno sin media."""
        paths = ["C:/x/%s/%s_1001.exr" % (n, n) for n in "abcdef"]
        self.projects = [
            Project([Clip(paths[0], broken=True), Clip(None)] + [Clip(p) for p in paths]),
            Project([], broken=True),
            Project([Clip("C:\\x\\B\\b_1001.exr"), Clip("C:/x/a/sub/z_1001.exr"), Clip(paths[2])]),
        ]
        return ["C:/x/a", "C:\\x\\b\\", "C:/x/c", "C:/x/sin_clips"]

    def rescans(self):
        return [[clip.rescans for clip in p.clips] for p in self.projects]

    def test_already_dwaa_same_clips_one_walk(self):
        folders = self.fill()
        for folder in folders:
            self.original(folder)
        before, walks_before = self.rescans(), self.walks
        self.fill()
        self.walks = 0
        self.coordinator._on_scan_done([], [], folders)
        self.assertEqual(self.rescans(), before)
        self.assertEqual((walks_before, self.walks), (4 * 3, 3))

    def test_count_matches(self):
        folders = self.fill()
        self.assertEqual(self.mod.refresh_clips_for_folders(folders),
                         sum(self.original(f) for f in folders))

    def test_nothing_already_dwaa_no_walk(self):
        self.fill()
        self.coordinator._on_scan_done([], [], [])
        self.assertEqual(self.walks, 0)

    def test_each_job_refreshes_at_once_ok_or_failed(self):
        self.fill()
        self.coordinator.pending.update({1: "C:/x/d", 2: "C:/x/e", 3: "C:/x/f"})
        window = self.mod.WINDOW_ID
        self.manager.sequence_done.emit(window, 1, True, {})
        self.assertEqual(self.rescans()[0], [0, 0, 0, 0, 0, 1, 0, 0])
        self.manager.job_cancelled.emit(window, 2, {})
        self.manager.sequence_done.emit(window, 3, False, {})
        self.assertEqual(self.rescans()[0], [0, 0, 0, 0, 0, 1, 0, 1])
        self.assertEqual(self.coordinator.pending, {})
        self.manager.sequence_done.emit("import_shot", 3, True, {})
        self.assertEqual(self.walks, 6)


if __name__ == "__main__":
    unittest.main()
