"""
Save antes de cerrar, de Update o de Upload: project.save() puede fallar sin avisar,
y solo vale como guardado si Nuke no marca cambios y el archivo del disco cambio.
"""

import os
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import test_update_project as base

STAMP = 1_700_000_000_000_000_000


class SaveCase(base.UpdateCase):
    real_disk = True

    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "PROJA_v003.hrox"
        self.write("viejo")
        self.old.path = lambda: str(self.file)
        self.old.name = lambda: "PROJA_v003"
        self.old.modified, self.answer = True, "save"
        self.after, self.writes = False, "nuevo"
        self.old.save = self.save

    def write(self, text):
        """Con la misma fecha siempre, como un disco que la redondea."""
        self.file.write_text(text)
        os.utime(self.file, ns=(STAMP, STAMP))

    def save(self):
        self.log.append("guardar")
        if self.writes is not None:
            self.write(self.writes)
        self.old.modified = self.after

    def silent_failures(self):
        """(como queda modifiedSinceLastSave(), que se escribe)."""
        return [(True, None), (False, None), (RuntimeError("x"), None), (RuntimeError("x"), "nuevo"),
                (True, "nuevo"), (False, "")]


class CloseTest(SaveCase):
    def close(self, **options):
        self.log[:], self.warnings[:] = [], []
        return self.panel.close_project(self.old, **options)

    def test_a_silent_failure_closes_nothing_and_warns_once(self):
        for opening in ("", "v007"):
            for self.after, self.writes in self.silent_failures():
                with self.subTest(after=self.after, writes=self.writes, opening=opening):
                    self.write("viejo")
                    self.old.modified = True
                    self.assertFalse(self.close(opening=opening))
                    self.assertEqual((self.log, self.open), (["guardar"], [self.old]))
                    self.assertEqual(self.warnings, [
                        "PROJA_v003 is still open, nothing was closed: the file wasn't saved."])

    def test_a_good_save_closes(self):
        for self.writes in ("nuevo", "vieja", "mas largo"):  # "vieja": misma fecha y tamano
            self.write("viejo")
            self.old.modified, self.open[:] = True, [self.old]
            self.assertTrue(self.close())
            self.assertEqual((self.log, self.warnings), (["guardar"] + base.CLOSE + ["escanear"], []))

    def test_a_new_date_is_enough(self):
        self.old.save = lambda: (os.utime(self.file, ns=(STAMP + 100, STAMP + 100)),
                                 setattr(self.old, "modified", False))
        self.assertTrue(self.close())

    def test_a_file_that_was_gone_is_written_again(self):
        self.file.unlink()
        self.assertTrue(self.close())

    def test_a_file_that_is_still_gone_is_not_saved(self):
        self.file.unlink()
        self.writes = None
        self.assertFalse(self.close())

    def test_a_project_never_saved_stays_open(self):
        self.old.path = lambda: ""
        self.assertFalse(self.close())
        self.assertEqual((self.log, self.open), ([], [self.old]))
        self.assertIn("never been saved", self.warnings[0])

    def test_an_exception_closes_nothing(self):
        self.old.save = mock.Mock(side_effect=RuntimeError("disco"))
        self.assertFalse(self.close())
        self.assertEqual((self.log, len(self.warnings)), ([], 1))
        self.assertIn("disco", self.warnings[0])

    def test_dont_save_does_not_look_at_the_disk(self):
        self.answer, self.writes = "discard", None
        self.assertTrue(self.close())

    def test_update_opens_nothing(self):
        self.after, self.writes = False, None
        self.assertFalse(self.click())
        self.assertEqual((self.log, self.open, len(self.warnings)), (["guardar"], [self.old], 1))


class UploadTest(SaveCase):
    def upload(self):
        self.started = []
        run = self.function(
            base.PANEL, "upload_project", row_actions=base.row_actions, os=os, STATE_BUSY="busy",
            STATE_ERROR="error", time=types.SimpleNamespace(time=lambda: 0), FILEMANAGERS3_SCRIPT_DIR="",
            show_warning=lambda _p, _t, text: self.warnings.append(text),
            ask_save_discard_cancel=lambda *_a, **_k: self.answer,
            subprocess=types.SimpleNamespace(Popen=lambda *_a, **_k: self.started.append(True)))
        launcher = types.ModuleType("launcher")
        launcher.build_filemanagers3_command = lambda *_a, **_k: []
        launcher.resolve_context_mode = lambda: "studio"
        panel = mock.MagicMock(_uploads={})
        with mock.patch.dict("sys.modules", {"LGA_NKS_Shared.LGA_NKS_FileManagerS3Launcher": launcher}), \
                mock.patch.object(base.row_actions, "get_notify_dir", lambda: str(self.file.parent)):
            run(panel, self.old, types.SimpleNamespace(project_key=lambda: "k"))
        return len(self.started)

    def test_a_silent_failure_uploads_nothing(self):
        for self.after, self.writes in self.silent_failures():
            self.write("viejo")
            self.old.modified, self.warnings[:] = True, []
            self.assertEqual(self.upload(), 0)
            self.assertEqual(self.warnings, ["PROJA_v003 wasn't uploaded: the file wasn't saved."])

    def test_an_exception_uploads_nothing(self):
        self.old.save = mock.Mock(side_effect=RuntimeError("disco"))
        self.assertEqual((self.upload(), len(self.warnings)), (0, 1))

    def test_a_good_save_uploads(self):
        self.assertEqual((self.upload(), self.warnings), (1, []))


if __name__ == "__main__":
    unittest.main()
