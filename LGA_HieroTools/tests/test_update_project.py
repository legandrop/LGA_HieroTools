"""
El boton Update no descarta cambios sin guardar: cierra con close_project(), igual
que la x de la fila, y recien despues abre la version nueva.

Corre el close_project() del panel y el on_update_project_click() reales contra un
Hiero falso.
"""

import ast
import sys
import types
import unittest
from unittest import mock

import test_stop_playback as base
from test_projects_panel_row_actions import actions as row_actions

PANEL = base.PACK / "LGA_NKS_Projects_Panel.py"
HANDLER = base.PACK / "LGA_NKS_Projects_Panel_py" / "LGA_NKS_ProjectHandler.py"
VERSIONS = base.PACK / "LGA_NKS_Projects_Panel_py" / "LGA_NKS_CheckProjectVersions.py"
OLD, NEW, STALE = "T:/PROJA_v003.hrox", "T:/PROJA_v007.hrox", "T:/PROJA_v002.hrox"


class Project:
    def __init__(self, test, path):
        self.test, self._path = test, path
        self.modified, self.save_error = False, None

    def guid(self):
        return self._path

    def path(self):
        return self._path

    def name(self):
        return self._path[3:-5]

    def modifiedSinceLastSave(self):
        if isinstance(self.modified, Exception):
            raise self.modified
        return self.modified

    def save(self):
        self.test.log.append("guardar " + self.name())
        if self.save_error:
            raise self.save_error
        self.modified = False

    def close(self):
        self.test.log.append("cerrar " + self.name())
        self.test.open.remove(self)


class UpdateCase(base.Case):
    real_disk = False

    def setUp(self):
        super().setUp()
        self.log, self.questions, self.warnings = [], [], []
        self.answer, self.broken = "cancel", ()
        self.old = Project(self, OLD)
        self.open = [self.old]
        self.sequence_project = self.old
        core, ui = sys.modules["hiero.core"], sys.modules["hiero.ui"]
        core.projects = lambda: list(self.open)
        core.openProject = self.open_project
        ui.activeSequence = lambda: types.SimpleNamespace(project=lambda: self.sequence_project)

        def ask(_parent, title, text):
            self.questions.append((title, text))
            if callable(self.answer):
                return self.answer()
            return self.answer

        self.panel = types.SimpleNamespace(
            _closing_project_keys=set(),
            _has_other_open_project_target=lambda _p: len(self.open) > 1,
            _has_other_open_project_in_panel=lambda _p: len(self.open) > 1,
            _cleanup_project_ui_before_close=lambda _p, clean_all_if_last: self.log.append(
                "limpiar todo" if clean_all_if_last else "limpiar lo suyo"),
            _go_to_other_open_project=lambda _p: self.log.append("ir a otro"),
            start_scan=lambda: self.log.append("escanear"),
            begin_project_open=lambda: self.log.append("congelar"),
            end_project_open=lambda: self.log.append("descongelar"),
            after_project_open=self.after_open)
        warn = lambda _parent, _title, text: self.warnings.append(text)
        # El disco se prueba en test_save_before_close.py; aca todo guardado lo cambia.
        if not self.real_disk:
            states = iter(range(1, 1000))
            patch = mock.patch.object(row_actions, "_file_state", lambda _path: (next(states), 1, ""))
            patch.start()
            self.addCleanup(patch.stop)
        close = self.function(PANEL, "close_project", row_actions=row_actions, ask_save_discard_cancel=ask, show_warning=warn,
                              stop_all_viewers=lambda _log: self.log.append("frenar"))
        self.panel.close_project = lambda *args, **options: close(self.panel, *args, **options)
        self.update = self.function(
            HANDLER, "on_update_project_click", show_warning=warn, staticmethod=lambda f: f,
            os=types.SimpleNamespace(path=types.SimpleNamespace(
                exists=lambda path: path == NEW, basename=lambda path: path.rsplit("/", 1)[-1])))

    def function(self, source, name, **values):
        node = next(n for n in ast.walk(ast.parse(source.read_text(encoding="utf-8")))
                    if isinstance(n, ast.FunctionDef) and n.name == name)
        scope = dict(hiero=sys.modules["hiero"], debug_print=lambda *_a, **_k: None,
                     in_progress=self.change.in_progress, **values)
        exec(compile(ast.Module([node], []), str(source), "exec"), scope)
        return scope[name]

    def open_project(self, path):
        self.log.append("abrir " + path[3:-5])
        if path in self.broken:
            raise RuntimeError("roto")
        self.open.append(Project(self, path))
        return self.open[-1]

    def after_open(self, project, on_done=None):
        self.log.append("post-apertura %s" % (project.name() if project else None))
        on_done()

    def click(self, **info):
        self.log[:] = []
        return self.update(self.panel, dict({
            "proyecto_abierto": self.old, "version_nueva": "v007",
            "ruta_version_nueva": NEW, "ruta_version_actual": STALE}, **info))


CLOSE = ["frenar", "limpiar todo", "cerrar PROJA_v003"]
OPEN = ["congelar", "abrir PROJA_v007", "escanear", "post-apertura PROJA_v007"]


class UpdateTest(UpdateCase):
    def test_without_changes_it_does_not_ask(self):
        self.assertTrue(self.click())
        self.assertEqual((self.questions, self.warnings, self.log), ([], [], CLOSE + OPEN))

    def test_the_question_says_what_opens(self):
        for modified in (True, RuntimeError("no se sabe")):
            self.questions[:] = []
            self.old.modified = modified
            self.assertFalse(self.click())
            (title, text), = self.questions
            self.assertEqual(title, "Update project")
            self.assertIn("opening v007", text)
            self.assertIn("PROJA_v003", text)
            self.assertEqual((self.log, self.open), ([], [self.old]))  # cancelo

    def test_save_keeps_the_current_version_and_then_opens(self):
        self.old.modified, self.answer = True, "save"
        self.assertTrue(self.click())
        self.assertEqual(self.log, ["guardar PROJA_v003"] + CLOSE + OPEN)

    def test_dont_save_closes_and_opens(self):
        self.old.modified, self.answer = True, "discard"
        self.assertTrue(self.click())
        self.assertEqual(self.log, CLOSE + OPEN)

    def test_if_saving_fails_nothing_is_closed_or_opened(self):
        self.old.modified, self.answer, self.old.save_error = True, "save", RuntimeError("disco")
        self.assertFalse(self.click())
        self.assertEqual((self.log, self.open), (["guardar PROJA_v003"], [self.old]))
        self.assertEqual(len(self.warnings), 1)

    def test_a_project_closed_during_the_question_opens_nothing(self):
        def closed_elsewhere():
            self.open[:] = [Project(self, "T:/OTRO_v001.hrox")]
            return "discard"

        self.old.modified, self.answer = True, closed_elsewhere
        self.assertFalse(self.click())
        self.assertEqual(self.log, [])

    def test_with_another_project_open_it_does_not_go_there(self):
        self.open.append(Project(self, "T:/OTRO_v001.hrox"))
        self.assertTrue(self.click())
        self.assertEqual(self.log, ["frenar", "limpiar lo suyo", "cerrar PROJA_v003"] + OPEN)

    def test_if_the_new_one_does_not_open_the_one_it_had_comes_back(self):
        self.broken = (NEW,)
        self.assertFalse(self.click())
        self.assertEqual(self.log, CLOSE + ["congelar", "abrir PROJA_v007", "abrir PROJA_v003",
                                            "escanear", "post-apertura PROJA_v003"])
        self.assertIn("PROJA_v003.hrox is open again", self.warnings[0])

    def test_without_the_path_of_the_project_it_uses_the_scan(self):
        self.old.path = lambda: ""
        self.broken = (NEW,)
        self.click()
        self.assertIn("abrir PROJA_v002", self.log)

    def test_if_neither_opens_it_says_so_and_thaws(self):
        self.broken = (NEW, OLD)
        self.assertFalse(self.click())
        self.assertEqual(self.log[-1], "post-apertura None")
        self.assertIn("couldn't be reopened", self.warnings[0])

    def test_if_the_end_of_the_opening_fails_it_thaws(self):
        self.panel.after_project_open = mock.Mock(side_effect=RuntimeError)
        self.assertTrue(self.click())
        self.assertEqual((self.log[-1], self.warnings), ("descongelar", []))

    def test_a_missing_file_or_an_invalid_project_closes_nothing(self):
        self.assertFalse(self.click(ruta_version_nueva="T:/no_esta.hrox"))
        self.assertEqual((self.log, len(self.warnings)), ([], 1))
        self.old.path = mock.Mock(side_effect=RuntimeError)
        self.assertFalse(self.click())
        self.assertEqual((self.log, self.open), (["escanear"], [self.old]))

    def test_during_a_change_it_is_ignored(self):
        with self.change.timeline_change():
            self.assertFalse(self.click())
        self.assertEqual((self.log, self.questions), ([], []))


class CloseTest(UpdateCase):
    """La x de la fila sigue igual."""

    def close(self):
        return self.panel.close_project(self.old)

    def test_the_last_project(self):
        self.assertTrue(self.close())
        self.assertEqual(self.log, CLOSE + ["escanear"])

    def test_with_another_one_it_goes_there(self):
        self.open.append(Project(self, "T:/OTRO_v001.hrox"))
        self.assertTrue(self.close())
        self.assertEqual(self.log, ["frenar", "cerrar PROJA_v003", "ir a otro", "escanear"])

    def test_its_question_does_not_talk_about_opening(self):
        self.old.modified = True
        self.assertFalse(self.close())
        self.assertEqual(self.questions, [
            ("Close project", "PROJA_v003 has unsaved changes. Save them before closing?")])


class VersionsWindowTest(UpdateCase):
    """La ventana vieja de versiones pasa por el mismo Update."""

    def run_window(self, panel):
        navigation = types.ModuleType("LGA_NKS_Shared.LGA_NKS_ShotNavigation")
        navigation._projects_panel_instance = lambda: panel
        go = self.function(VERSIONS, "abrir_nueva_version_y_cerrar_actual",
                           os=types.SimpleNamespace(path=types.SimpleNamespace(exists=lambda _p: True)),
                           extraer_version=lambda _p: "v007")
        window = types.SimpleNamespace(
            tabla_proyectos=types.SimpleNamespace(currentRow=lambda: 0), close=mock.Mock(),
            proyectos_data=[{"proyecto": self.old, "ruta_alta": NEW, "ruta_actual": OLD}])
        with mock.patch.dict(sys.modules, {navigation.__name__: navigation}):
            go(window)
        return len(window.close.mock_calls)

    def test_it_asks_too(self):
        self.panel.on_update_project_click = lambda info: self.update(self.panel, info)
        self.old.modified = True
        self.assertEqual(self.run_window(self.panel), 0)
        self.assertEqual((len(self.questions), self.log), (1, []))
        self.old.modified = False
        self.assertEqual(self.run_window(self.panel), 1)
        self.assertEqual(self.log, CLOSE + OPEN)

    def test_without_panel_it_closes_nothing(self):
        self.assertEqual((self.run_window(None), self.log), (0, []))


if __name__ == "__main__":
    unittest.main()
