"""Push: el tag de XYplorer sale de la ruta del clip pusheado, sin usar Hiero en el Worker."""

import os
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_shotsync_flows as flows

SCRIPT = Path(os.environ.get("FLOW_PUSH_SCRIPT") or flows.REV_DIR / "LGA_NKS_Flow_Push.py")
SHOT = os.path.join(os.path.abspath(os.sep), "VFX-PROJA", "010", "PROJA_010_020")
NAME = "PROJA_010_020_comp_v003_%04d.exr"


# Deja sys.modules como estaba: flows saca hiero, y otras pruebas ponen el suyo
_MODULES = mock.patch.dict(sys.modules)


def setUpModule():
    _MODULES.start()
    flows.setUpModule()


def tearDownModule():
    flows.tearDownModule()
    _MODULES.stop()


def render(shot=SHOT, name=NAME):
    return os.path.join(shot, "Comp", "4_publish", name[:-9], name)


class _Item:
    """Clip falso del timeline. Cuenta cuanto se lo consulta."""

    def __init__(self, path, log):
        self.path, self.log = path, log

    def source(self):
        self.log.append(self.path)
        return self

    mediaSource = source

    def isMediaPresent(self):
        return True

    def fileinfos(self):
        return [self]

    def filename(self):
        return self.path


class PushXyplorerTagTest(unittest.TestCase):
    def setUp(self):
        self.module = flows._load_module("push_xyplorer_tag", SCRIPT)
        self.timeline_reads = []

    def tag(self, file_path, button="Corrections", timeline=()):
        items = [_Item(path, self.timeline_reads) for path in timeline]
        sequence = types.SimpleNamespace(videoTracks=lambda: [types.SimpleNamespace(items=lambda: items)])
        hiero = types.SimpleNamespace(
            core=types.SimpleNamespace(EffectTrackItem=type("Effect", (), {})),
            ui=types.SimpleNamespace(activeSequence=lambda: self.timeline_reads.append("seq") or sequence),
        )
        sent = []
        with mock.patch.object(self.module, "hiero", hiero), \
             mock.patch.object(self.module, "tag_shot_folder", lambda *args: sent.append(args)):
            worker = self.module.Worker(button, NAME[:-9], None, original_file_name=NAME, file_path=file_path)
            worker.apply_xyplorer_tag()
        return sent

    def test_tags_the_shot_folder_of_the_pushed_clip(self):
        timeline = [render(SHOT + "_otro", "otro_comp_v001_%04d.exr"), render()]
        self.assertEqual(self.tag(render(), timeline=timeline), [(SHOT, "Corrections")])

    def test_does_not_read_the_timeline(self):
        self.tag(render(), timeline=[render()] * 50)
        self.assertEqual(self.timeline_reads, [])

    def test_same_file_name_in_another_folder(self):
        copy = render(os.path.join(os.path.abspath(os.sep), "copia", "010", "PROJA_010_020"))
        self.assertEqual(self.tag(render(), timeline=[copy, render()]), [(SHOT, "Corrections")])

    def test_nothing_to_tag(self):
        self.assertEqual(self.tag(None, timeline=[render()]), [])
        self.assertEqual(self.tag("suelto.exr", timeline=["suelto.exr"]), [])
        self.assertEqual(self.tag(render(), button="Inexistente", timeline=[render()]), [])


if __name__ == "__main__":
    unittest.main()
