"""Pruebas unitarias de los flujos ShotSync: UI switch, Pull/OpenPath/TripleCheck, Push/Notes/Submission, Shots, Thumb/Slate, Priority, Assignee y ShowInFlow."""

import importlib.util
import os
import sqlite3
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SHARED_DIR = REPO_ROOT / "LGA_NKS_Shared"
REV_DIR = REPO_ROOT / "LGA_NKS_Flow_Rev_Panel_py"
S3_DIR = REPO_ROOT / "LGA_NKS_Flow_S3_Panel_py"
ASSIGN_DIR = REPO_ROOT / "LGA_NKS_Assignee_Panel_py"
PROJECTS_DIR = REPO_ROOT / "LGA_NKS_Projects_Panel_py"

for p in (REPO_ROOT, SHARED_DIR, REV_DIR, S3_DIR, ASSIGN_DIR, PROJECTS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import LGA_NKS_Shared.LGA_NKS_ContextProfile as ctx_profile
import LGA_NKS_Shared.LGA_NKS_TripleCheck_Core as tc_core
import LGA_NKS_Flow_Rev_Panel_py.LGA_NKS_ShotSync_Push as sp_push
import LGA_NKS_Flow_S3_Panel_py.LGA_NKS_ShotSync_Shots as sp_shots
from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import (
    ShotSyncCommandResult,
    ShotSyncSessionInfo,
)

# Stub minimo de hiero y Qt para pruebas standalone sin PySide/Hiero
_RESTORE_MODULES = {}


class _FakeSignal:
    def __init__(self, *types_sig):
        self._callbacks = []

    def connect(self, cb):
        self._callbacks.append(cb)

    def emit(self, *args):
        for cb in list(self._callbacks):
            cb(*args)


class _SignalDescriptor:
    def __init__(self, *args):
        self._args = args
        self._name = None

    def __set_name__(self, owner, name):
        self._name = f"_sig_{name}"

    def __get__(self, instance, owner):
        if instance is None:
            return self
        sig = instance.__dict__.get(self._name)
        if sig is None:
            sig = _FakeSignal()
            instance.__dict__[self._name] = sig
        return sig


class _FakeWidget:
    def __init__(self, text="", parent=None):
        self._text = text
        self._enabled = True
        self._visible = True
        self._stylesheet = ""
        self._tooltip = ""
        self._cursor = None
        self._object_name = ""
        self._attrs = {}
        self.clicked = _FakeSignal()

    def setText(self, t):
        self._text = t

    def text(self):
        return self._text

    def setEnabled(self, val):
        self._enabled = bool(val)

    def isEnabled(self):
        return self._enabled

    def setVisible(self, val):
        self._visible = bool(val)

    def isVisible(self):
        return self._visible

    def setStyleSheet(self, s):
        self._stylesheet = s

    def styleSheet(self):
        return self._stylesheet

    def setToolTip(self, t):
        self._tooltip = t

    def toolTip(self):
        return self._tooltip

    def setCursor(self, c):
        self._cursor = c

    def setObjectName(self, n):
        self._object_name = n

    def setAttribute(self, k, v=True):
        self._attrs[k] = v

    def setFlat(self, v):
        pass

    def setMinimumHeight(self, h):
        pass


class _FakeLayout:
    def __init__(self, *args):
        self._items = []

    def setContentsMargins(self, *args):
        pass

    def setSpacing(self, *args):
        pass

    def addWidget(self, w, *args):
        self._items.append(w)


class _FakeQApplication:
    def __init__(self, args=None):
        pass

    @staticmethod
    def instance():
        return None

    @staticmethod
    def processEvents():
        pass


class _FakeQRect:
    def __init__(self, *args):
        pass


def _install_qt_and_hiero_stubs():
    for name in ("hiero", "hiero.core", "hiero.ui", "LGA_NKS_Shared.LGA_QtAdapter_HieroTools"):
        if name not in _RESTORE_MODULES:
            _RESTORE_MODULES[name] = sys.modules.get(name)

    if "hiero" not in sys.modules:
        hiero_mod = types.ModuleType("hiero")
        hiero_mod.core = types.ModuleType("hiero.core")
        hiero_mod.ui = types.ModuleType("hiero.ui")
        sys.modules["hiero"] = hiero_mod
        sys.modules["hiero.core"] = hiero_mod.core
        sys.modules["hiero.ui"] = hiero_mod.ui

    try:
        import PySide6  # noqa: F401
        return
    except ImportError:
        pass

    qt_adapter = types.ModuleType("LGA_NKS_Shared.LGA_QtAdapter_HieroTools")
    class _FakeNamespace:
        def __init__(self, **entries):
            self.__dict__.update(entries)

        def __getattr__(self, name):
            return _FakeWidget

    qt_widgets = _FakeNamespace(
        QWidget=_FakeWidget,
        QPushButton=_FakeWidget,
        QLabel=_FakeWidget,
        QFrame=_FakeWidget,
        QDialog=_FakeWidget,
        QMessageBox=_FakeWidget,
        QCheckBox=_FakeWidget,
        QComboBox=_FakeWidget,
        QLineEdit=_FakeWidget,
        QTextEdit=_FakeWidget,
        QScrollArea=_FakeWidget,
        QMainWindow=_FakeWidget,
        QSizePolicy=types.SimpleNamespace(Expanding=0, Preferred=0, Minimum=0),
        QHBoxLayout=_FakeLayout,
        QVBoxLayout=_FakeLayout,
        QGridLayout=_FakeLayout,
        QApplication=_FakeQApplication,
    )
    qt_gui = _FakeNamespace(
        QFont=_FakeWidget,
        QPixmap=_FakeWidget,
        QColor=_FakeWidget,
        QIcon=_FakeWidget,
        QKeySequence=lambda x: x,
        QCursor=lambda *a: None,
        QDoubleValidator=_FakeWidget,
    )
    class _FakeRunnable:
        def setAutoDelete(self, val):
            self._auto_delete = bool(val)

    qt_core = _FakeNamespace(
        QObject=object,
        QRunnable=_FakeRunnable,
        QRect=_FakeQRect,
        QSize=_FakeQRect,
        QPoint=_FakeQRect,
        Signal=_SignalDescriptor,
        Slot=lambda *a, **k: (lambda fn: fn),
        QThreadPool=types.SimpleNamespace(globalInstance=lambda: types.SimpleNamespace(start=lambda w: w.run())),
        QTimer=types.SimpleNamespace(singleShot=lambda ms, fn: fn()),
        QEvent=types.SimpleNamespace(Enter=10, Leave=11),
        Qt=types.SimpleNamespace(
            PointingHandCursor=13,
            ArrowCursor=0,
            WA_StyledBackground=1,
            WA_AlwaysShowToolTips=2,
            AlignLeft=1,
            AlignVCenter=2,
            AlignCenter=3,
            AlignTop=4,
            ScrollBarAlwaysOff=1,
            RichText=1,
        ),
    )
    qt_adapter.QtWidgets = qt_widgets
    qt_adapter.QtGui = qt_gui
    qt_adapter.QtCore = qt_core
    qt_adapter.Qt = qt_core.Qt
    qt_adapter.QShortcut = _FakeWidget
    qt_adapter.QApplication = _FakeQApplication
    qt_adapter.primary_screen_geometry = lambda *a, **k: _FakeQRect(0, 0, 1920, 1080)
    qt_adapter.is_widget_alive = lambda w: w is not None
    qt_adapter.iter_live_widgets = lambda: []
    qt_adapter.safe_widget_call = lambda w, fn, *a, **k: fn(*a, **k) if (w is not None and callable(fn)) else None
    qt_adapter.horizontal_advance = lambda fm, text: len(str(text)) * 7
    sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"] = qt_adapter


def setUpModule():
    _install_qt_and_hiero_stubs()


def tearDownModule():
    for name, mod in _RESTORE_MODULES.items():
        if mod is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = mod


_install_qt_and_hiero_stubs()


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ShotSyncPushFlowTests(unittest.TestCase):
    def _sample_project_inspect(self):
        return {
            "project": {"id": 10, "name": "PROJA", "code": "PROJA"},
            "sequences": [{"id": 20, "code": "101"}],
            "shots": [
                {
                    "id": 300,
                    "project_id": 10,
                    "sequence_id": 20,
                    "code": "PROJA_101_010_WAN",
                    "status": "progre",
                    "priority": 0,
                    "description": "desc shot",
                }
            ],
            "tasks": [
                {
                    "id": 400,
                    "project_id": 10,
                    "shot_id": 300,
                    "content": "Comp",
                    "step_code": "comp",
                    "status": "revleg",
                }
            ],
            "task_people": [
                {"task_id": 400, "person_id": 55, "relation": "responsible"},
                {"task_id": 400, "person_id": 7, "relation": "reviewer"},
            ],
            "people": [
                {"id": 55, "name": "Ana Artista", "login": "ana@wanka.tv"},
                {"id": 7, "name": "Lega Pugliese", "login": "lega@wanka.tv"},
            ],
        }

    def test_execute_full_push_updates_task_version_and_creates_note_with_attachment(self):
        commands_called = []
        uploaded_files = []

        def fake_run_command(action, payload=None, context="studio", **kwargs):
            commands_called.append((action, dict(payload or {})))
            if action == "project.list":
                return ShotSyncCommandResult(ok=True, action=action, data={"projects": [{"id": 10, "name": "PROJA", "code": "PROJA"}]})
            if action == "project.inspect":
                return ShotSyncCommandResult(ok=True, action=action, data=self._sample_project_inspect())
            if action == "version.list_for_task":
                return ShotSyncCommandResult(
                    ok=True,
                    action=action,
                    data={
                        "versions": [
                            {
                                "id": 901,
                                "code": "PROJA_101_010_WAN_comp_v005",
                                "created_by_person_id": 55,
                                "created_at": "2026-12-01T12:00:00Z",
                            }
                        ]
                    },
                )
            return ShotSyncCommandResult(ok=True, action=action, data={"id": 777})

        def fake_upload(file_path, upload_kind, payload=None, context="studio", **kwargs):
            uploaded_files.append((file_path, upload_kind, dict(payload or {})))
            return {"ok": True, "upload_kind": upload_kind, "data": {"r2_key": "attachments/10/rev_0042.jpg"}}

        with tempfile.TemporaryDirectory() as tmp:
            rev_img = Path(tmp) / "PROJA_101_010_WAN_comp_v005_0042.jpg"
            rev_img.write_bytes(b"img")

            with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=fake_run_command), \
                 mock.patch.object(sp_push, "sp_run_command", side_effect=fake_run_command), \
                 mock.patch.object(sp_push, "sp_upload_file", side_effect=fake_upload):
                res = sp_push.execute_shotsync_push_operation(
                    "execute_full_push",
                    context="studio",
                    button_name="Corrections",
                    base_name="PROJA_101_010_WAN_comp_v005",
                    message="Arreglar borde",
                    review_images=[str(rev_img)],
                    file_path=r"T:\VFX-PROJA\101\PROJA_101_010_WAN\PROJA_101_010_WAN_comp_v005.exr",
                )

        self.assertTrue(res["success"], res)
        self.assertEqual(res["images_attached"], 1)
        self.assertTrue(res["applied"]["task_status"])
        self.assertTrue(res["applied"]["version_status"])
        self.assertEqual(res["applied"]["version_status_value"], "vwd")
        self.assertTrue(res["applied"]["note"])

        actions = [a for a, _ in commands_called]
        self.assertIn("task.set_status", actions)
        self.assertIn("version.update", actions)
        self.assertIn("note.create", actions)
        note_payload = dict(commands_called)[("note.create")]
        self.assertEqual(note_payload["content"], "Arreglar borde")
        self.assertEqual(note_payload["attachments"][0]["r2_key"], "attachments/10/rev_0042.jpg")
        self.assertEqual(note_payload["attachments"][0]["frame_number"], 42)
        self.assertIn(55, note_payload["recipient_ids"])

    def test_execute_full_push_image_only_note_empty_message_v0812(self):
        commands_called = []

        def fake_run_command(action, payload=None, context="studio", **kwargs):
            commands_called.append((action, dict(payload or {})))
            if action == "project.list":
                return ShotSyncCommandResult(ok=True, action=action, data={"projects": [{"id": 10, "name": "PROJA", "code": "PROJA"}]})
            if action == "project.inspect":
                return ShotSyncCommandResult(ok=True, action=action, data=self._sample_project_inspect())
            if action == "version.list_for_task":
                return ShotSyncCommandResult(
                    ok=True,
                    action=action,
                    data={"versions": [{"id": 901, "code": "PROJA_101_010_WAN_comp_v005", "created_by_person_id": 55}]},
                )
            return ShotSyncCommandResult(ok=True, action=action, data={"id": 778})

        def fake_upload(file_path, upload_kind, payload=None, context="studio", **kwargs):
            return {"ok": True, "upload_kind": upload_kind, "data": {"r2_key": "attachments/10/rev_0042.jpg"}}

        with tempfile.TemporaryDirectory() as tmp:
            rev_img = Path(tmp) / "PROJA_101_010_WAN_comp_v005_0042.jpg"
            rev_img.write_bytes(b"img")

            with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=fake_run_command), \
                 mock.patch.object(sp_push, "sp_run_command", side_effect=fake_run_command), \
                 mock.patch.object(sp_push, "sp_upload_file", side_effect=fake_upload):
                res = sp_push.execute_shotsync_push_operation(
                    "execute_full_push",
                    context="studio",
                    button_name="Corrections",
                    base_name="PROJA_101_010_WAN_comp_v005",
                    message="",
                    review_images=[str(rev_img)],
                    file_path=r"T:\VFX-PROJA\101\PROJA_101_010_WAN\PROJA_101_010_WAN_comp_v005.exr",
                )

        self.assertTrue(res["success"], res)
        self.assertTrue(res["applied"]["note"])
        self.assertEqual(res["images_attached"], 1)
        self.assertEqual(res["warnings"], [])
        note_calls = [p for a, p in commands_called if a == "note.create"]
        self.assertEqual(len(note_calls), 1)
        self.assertEqual(note_calls[0]["content"], "")
        self.assertEqual(len(note_calls[0]["attachments"]), 1)

    def test_execute_full_push_image_only_note_legacy_400_fallback(self):
        commands_called = []

        def fake_run_command(action, payload=None, context="studio", **kwargs):
            commands_called.append((action, dict(payload or {})))
            if action == "project.list":
                return ShotSyncCommandResult(ok=True, action=action, data={"projects": [{"id": 10, "name": "PROJA", "code": "PROJA"}]})
            if action == "project.inspect":
                return ShotSyncCommandResult(ok=True, action=action, data=self._sample_project_inspect())
            if action == "version.list_for_task":
                return ShotSyncCommandResult(
                    ok=True,
                    action=action,
                    data={"versions": [{"id": 901, "code": "PROJA_101_010_WAN_comp_v005", "created_by_person_id": 55}]},
                )
            if action == "note.create" and not str((payload or {}).get("content") or "").strip():
                raise sp_push.ShotSyncCliError(
                    "content required",
                    action="note.create",
                    http_status=400,
                    error_code="empty_note",
                )
            return ShotSyncCommandResult(ok=True, action=action, data={"id": 779})

        def fake_upload(file_path, upload_kind, payload=None, context="studio", **kwargs):
            return {"ok": True, "upload_kind": upload_kind, "data": {"r2_key": "attachments/10/rev_0042.jpg"}}

        with tempfile.TemporaryDirectory() as tmp:
            rev_img = Path(tmp) / "PROJA_101_010_WAN_comp_v005_0042.jpg"
            rev_img.write_bytes(b"img")

            with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=fake_run_command), \
                 mock.patch.object(sp_push, "sp_run_command", side_effect=fake_run_command), \
                 mock.patch.object(sp_push, "sp_upload_file", side_effect=fake_upload):
                res = sp_push.execute_shotsync_push_operation(
                    "execute_full_push",
                    context="studio",
                    button_name="Corrections",
                    base_name="PROJA_101_010_WAN_comp_v005",
                    message="",
                    review_images=[str(rev_img)],
                    file_path=r"T:\VFX-PROJA\101\PROJA_101_010_WAN\PROJA_101_010_WAN_comp_v005.exr",
                )

        self.assertTrue(res["success"], res)
        self.assertTrue(res["applied"]["note"])
        self.assertEqual(res["images_attached"], 1)
        self.assertEqual(res["warnings"], [])
        note_calls = [p for a, p in commands_called if a == "note.create"]
        self.assertEqual(len(note_calls), 2)
        self.assertEqual(note_calls[0]["content"], "")
        self.assertEqual(note_calls[1]["content"], "[Attachment]")

    def test_read_submission_and_list_versions_for_task(self):
        def fake_run_command(action, payload=None, context="studio", **kwargs):
            if action == "project.list":
                return ShotSyncCommandResult(ok=True, action=action, data={"projects": [{"id": 10, "name": "PROJA", "code": "PROJA"}]})
            if action == "project.inspect":
                return ShotSyncCommandResult(ok=True, action=action, data=self._sample_project_inspect())
            if action == "version.list_for_task":
                return ShotSyncCommandResult(
                    ok=True,
                    action=action,
                    data={
                        "versions": [
                            {
                                "id": 901,
                                "code": "PROJA_101_010_WAN_comp_v005",
                                "submitting_for": "Director",
                                "media_color": "ACEScg",
                                "submission_note": "Listo para rev",
                                "created_by_name": "Ana",
                                "created_at": "2026-12-01",
                            }
                        ]
                    },
                )
            return ShotSyncCommandResult(ok=True, action=action, data={})

        with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=fake_run_command), \
             mock.patch.object(sp_push, "sp_run_command", side_effect=fake_run_command):
            lv = sp_push.execute_shotsync_push_operation(
                "list_versions_for_task",
                base_name="PROJA_101_010_WAN_comp_v005",
                file_path=r"T:\VFX-PROJA\101\PROJA_101_010_WAN\PROJA_101_010_WAN_comp_v005.exr",
            )
            sub = sp_push.execute_shotsync_push_operation(
                "read_submission",
                base_name="PROJA_101_010_WAN_comp_v005",
                file_path=r"T:\VFX-PROJA\101\PROJA_101_010_WAN\PROJA_101_010_WAN_comp_v005.exr",
            )
        self.assertTrue(lv["success"])
        self.assertEqual(lv["versions"][0]["version_label"], "v005")
        self.assertTrue(sub["success"])
        self.assertEqual(sub["fields"]["sg_submitting_for"], "Director")
        self.assertEqual(sub["fields"]["sg_media_color"], "ACEScg")
        self.assertEqual(sub["fields"]["sg_submission_note"], "Listo para rev")

    def test_push_reverse_meta_note_applied_flags_and_task_only_candidate(self):
        # 1) task_only y submission_only y estado no note_capable -> note_applied=False;
        #    note.create exitoso -> note_applied=True; fallo en note.create -> note_applied=False
        inspect_data = self._sample_project_inspect()

        def make_runner(*, versions, fail_note=False):
            def _run(action, payload=None, context="studio", **kwargs):
                if action == "project.list":
                    return ShotSyncCommandResult(ok=True, action=action, data={"projects": [{"id": 10, "name": "PROJA"}]})
                if action == "project.inspect":
                    return ShotSyncCommandResult(ok=True, action=action, data=inspect_data)
                if action == "version.list_for_task":
                    return ShotSyncCommandResult(ok=True, action=action, data={"versions": list(versions)})
                if action == "note.create" and fail_note:
                    raise sp_push.ShotSyncCliError("boom", http_status=500)
                return ShotSyncCommandResult(ok=True, action=action, data={"id": 1})

            return _run

        v5 = [{"id": 901, "code": "PROJA_101_010_WAN_comp_v005", "created_by_person_id": 2}]
        base_kwargs = dict(
            base_name="PROJA_101_010_WAN_comp_v005",
            file_path=r"T:\VFX-PROJA\101\PROJA_101_010_WAN\PROJA_101_010_WAN_comp_v005.exr",
        )

        # Sin versiones + allow_task_only=False -> mensaje detectable por _is_task_only_candidate
        run_no_ver = make_runner(versions=[])
        with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=run_no_ver), \
             mock.patch.object(sp_push, "sp_run_command", side_effect=run_no_ver):
            res_err = sp_push.execute_shotsync_push_operation(
                "execute_full_push", button_name="Corrections", message="hola", **base_kwargs
            )
            self.assertFalse(res_err["success"])
            self.assertIn("ShotSync", res_err["error"])

            res_task_only = sp_push.execute_shotsync_push_operation(
                "execute_full_push",
                button_name="Corrections",
                message="hola",
                allow_task_only=True,
                **base_kwargs,
            )
            self.assertTrue(res_task_only["success"])
            self.assertFalse(res_task_only["reverse_meta"]["note_applied"])

        # Verificar _is_task_only_candidate en LGA_NKS_Flow_Push.py (sin depender de Hiero)
        import ast
        push_src = (REPO_ROOT / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Push.py").read_text(encoding="utf-8-sig")
        tree = ast.parse(push_src)
        worker_cls = next(
            n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Worker"
        )
        fn_node = next(
            n for n in worker_cls.body
            if isinstance(n, ast.FunctionDef) and n.name == "_is_task_only_candidate"
        )
        ns = {}
        exec(compile(ast.Module(body=[fn_node], type_ignores=[]), "Flow_Push.py", "exec"), ns)
        checker = ns["_is_task_only_candidate"]
        self.assertTrue(checker(None, res_err["error"]))
        self.assertTrue(checker(None, "No se encontró ninguna versión en Flow para shot X"))
        self.assertFalse(checker(None, "Error de conexion generico"))

        # note.create falla -> note_applied=False
        run_fail_note = make_runner(versions=v5, fail_note=True)
        with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=run_fail_note), \
             mock.patch.object(sp_push, "sp_run_command", side_effect=run_fail_note):
            res_fail = sp_push.execute_shotsync_push_operation(
                "execute_full_push", button_name="Corrections", message="nota que falla", **base_kwargs
            )
            self.assertTrue(res_fail["success"])
            self.assertFalse(res_fail["applied"]["note"])
            self.assertFalse(res_fail["reverse_meta"]["note_applied"])

        # submission_only -> note_applied=False; estado no note_capable (Review Sup -> rev_su) -> note_applied=False
        run_ok = make_runner(versions=v5)
        with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=run_ok), \
             mock.patch.object(sp_push, "sp_run_command", side_effect=run_ok):
            res_sub = sp_push.execute_shotsync_push_operation(
                "execute_full_push",
                button_name="Corrections",
                submission={"sg_submitting_for": "Dir", "sg_media_color": "ACES", "sg_submission_note": "ok"},
                submission_only=True,
                **base_kwargs,
            )
            self.assertTrue(res_sub["success"])
            self.assertFalse(res_sub["reverse_meta"]["note_applied"])

            res_non_note = sp_push.execute_shotsync_push_operation(
                "execute_full_push",
                button_name="Rev Sebas",
                message="no deberia crear nota",
                **base_kwargs,
            )
            self.assertTrue(res_non_note["success"])
            self.assertFalse(res_non_note["reverse_meta"]["note_applied"])

            res_with_note = sp_push.execute_shotsync_push_operation(
                "execute_full_push",
                button_name="Corrections",
                message="si crea nota",
                **base_kwargs,
            )
            self.assertTrue(res_with_note["success"])
            self.assertTrue(res_with_note["reverse_meta"]["note_applied"])

    def test_version_matching_last_vN_aliases_no_cross_stream_and_code_check(self):
        self.assertEqual(sp_push._extract_version_number("PROJA_v01_101_010_comp_v007"), 7)
        # _cmp_ y _compo_ son reconocidos para comp
        raw = [
            {"id": 1, "code": "PROJA_101_010_cmp_v002"},
            {"id": 2, "code": "PROJA_101_010_compo_v003"},
            {"id": 3, "code": "PROJA_101_010_roto_v004"},
        ]
        filtered_comp = sp_push._filter_versions(raw, "comp")
        self.assertEqual([v["id"] for v in filtered_comp], [1, 2])

        # No saltar al listado sin filtrar cuando el stream lighting tiene versiones
        cg_versions = [
            {"id": 10, "code": "PROJA_101_010_lighting_v001"},
            {"id": 11, "code": "PROJA_101_010_lighting_v002"},
            {"id": 12, "code": "PROJA_101_010_layout_v003"},
        ]
        chosen, _num, _warn = sp_push._pick_version(
            cg_versions, 3, "lighting", expected_code="PROJA_101_010_lighting_v003"
        )
        self.assertIsNone(chosen)

        # Caso valido con extension .mov no emite warning
        v_mov = [{"id": 20, "code": "PROJA_101_010_comp_v003.mov"}]
        chosen_mov, num_mov, warn_mov = sp_push._pick_version(
            v_mov, 3, "comp", expected_code="PROJA_101_010_comp_v003"
        )
        self.assertEqual(chosen_mov["id"], 20)
        self.assertEqual(num_mov, "003")
        self.assertIsNone(warn_mov)

        # Coincidencia unica con codigo/prefijo distinto emite warning (protege submission)
        v_other = [{"id": 21, "code": "PROJA_101_010_comp_slap_v003"}]
        chosen_other, _num_other, warn_other = sp_push._pick_version(
            v_other, 3, "comp", expected_code="PROJA_101_010_comp_v003"
        )
        self.assertEqual(chosen_other["id"], 21)
        self.assertIsNotNone(warn_other)


class ShotSyncCreateModifyShotsTests(unittest.TestCase):
    def test_create_shot_and_update_fields_via_shotsync_cli(self):
        commands = []
        uploads = []

        inspect_payload = {
            "project": {"id": 10, "name": "PROJA"},
            "sequences": [{"id": 20, "code": "101"}],
            "shots": [],
            "tasks": [],
            "task_people": [],
            "project_vendors": [{"vendor_id": 5, "token": "WAN"}],
            "people": [{"id": 7, "name": "Lega Pugliese", "login": "lega@wanka.tv"}],
        }

        def fake_run(action, payload=None, context="studio", **kwargs):
            commands.append((action, dict(payload or {})))
            if action == "project.list":
                return ShotSyncCommandResult(ok=True, action=action, data={"projects": [{"id": 10, "name": "PROJA"}]})
            if action == "project.inspect":
                return ShotSyncCommandResult(ok=True, action=action, data=inspect_payload)
            if action == "shot.create":
                inspect_payload["shots"].append(
                    {"id": 301, "project_id": 10, "sequence_id": 20, "code": "PROJA_101_010_WAN", "status": "ready", "priority": 1}
                )
                return ShotSyncCommandResult(ok=True, action=action, data={"id": 301})
            if action == "task.create":
                return ShotSyncCommandResult(ok=True, action=action, data={"id": 401})
            return ShotSyncCommandResult(ok=True, action=action, data={})

        def fake_upload(file_path, upload_kind, payload=None, context="studio", **kwargs):
            uploads.append((upload_kind, dict(payload or {})))
            return {"ok": True, "upload_kind": upload_kind, "data": {}}

        with tempfile.TemporaryDirectory() as tmp:
            thumb = Path(tmp) / "thumb.jpg"
            thumb.write_bytes(b"thumb")
            with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=fake_run), \
                 mock.patch.object(sp_shots, "sp_run_command", side_effect=fake_run), \
                 mock.patch.object(sp_shots, "sp_upload_file", side_effect=fake_upload):
                mgr = sp_shots.ShotSyncShotManager(context_mode="studio")
                created = mgr.create_shot(
                    10,
                    "PROJA_101_010_WAN",
                    {
                        "sequence_name": "101",
                        "shot_status": "ready",
                        "high_priority": True,
                        "description": "nota del shot",
                        "_vendor_token": "WAN",
                        "tasks": {
                            "Comp": {
                                "enabled": True,
                                "task_status": "noread",
                                "copy_description": True,
                                "estimated_days": 2.0,
                                "reviewers": {"lega_pugliese": True},
                            }
                        },
                    },
                    thumbnail_path=str(thumb),
                )
                mgr.update_shot_description(301, "nueva desc")
                mgr.update_shot_priority(301, "normal")
                mgr.update_shot_status(301, "pubsh")
                mgr.update_task_status(401, "corr")
                inspect_payload["tasks"].append({"id": 401, "shot_id": 301, "content": "Comp"})
                mgr._inspect_cache[10] = inspect_payload
                self.assertTrue(mgr.update_task_reviewers(401, {"lega_pugliese": True}))
                self.assertEqual(mgr.last_resolved_reviewer_ids, [7])
                self.assertTrue(mgr.update_task_reviewers(401, {"lega_pugliese": False}))
                self.assertEqual(mgr.last_resolved_reviewer_ids, [])

        self.assertEqual(created["id"], 301)
        self.assertEqual(uploads, [("thumb", {"shot_id": 301})])
        actions = [a for a, _ in commands]
        self.assertIn("shot.create", actions)
        self.assertIn("task.create", actions)
        self.assertIn("task.set_people", actions)
        self.assertIn("bid.import", actions)
        self.assertIn("shot.set_priority", actions)
        self.assertIn("shot.set_status", actions)
        self.assertIn("task.set_status", actions)

    def test_create_shot_task_reviewers_failure_folders_and_prewrite_error(self):
        inspect_payload = {
            "project": {"id": 10, "name": "PROJA"},
            "sequences": [{"id": 20, "code": "101"}],
            "shots": [],
            "tasks": [],
            "task_people": [],
            "project_vendors": [],
            "people": [{"id": 7, "name": "Lega Pugliese", "login": "lega@wanka.tv"}],
        }

        def fake_run(action, payload=None, context="studio", **kwargs):
            if action == "project.inspect":
                if getattr(fake_run, "fail_post_inspect", False):
                    raise sp_shots.ShotSyncCliError("post inspect down")
                return ShotSyncCommandResult(ok=True, action=action, data=inspect_payload)
            if action == "shot.create":
                fake_run.fail_post_inspect = True
                return ShotSyncCommandResult(ok=True, action=action, data={"id": 302})
            if action == "task.create":
                return ShotSyncCommandResult(ok=True, action=action, data={"id": 402})
            if action == "task.set_people":
                raise sp_shots.ShotSyncCliError("reviewers failed")
            return ShotSyncCommandResult(ok=True, action=action, data={})

        # 1) Pre-write error (sin sequence) debe reportar status='error', no 'partial'
        mgr_err = sp_shots.ShotSyncShotManager(context_mode="studio")
        res_none = mgr_err.create_shot(10, "PROJA_101_010", {})
        self.assertIsNone(res_none)
        self.assertEqual(mgr_err.last_create_result["status"], "error")

        # 2) task.set_people falla tras task.create + folder failed + post-inspect falla:
        #    NO pierde el shot ni la task, marca status='partial' con ambos errores
        fake_run.fail_post_inspect = False
        with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=fake_run), \
             mock.patch.object(sp_shots, "sp_run_command", side_effect=fake_run), \
             mock.patch.object(sp_shots, "calculate_shot_base_path", return_value=None):
            mgr = sp_shots.ShotSyncShotManager(context_mode="studio")
            created = mgr.create_shot(
                10,
                "PROJA_101_020",
                {
                    "sequence_name": "101",
                    "tasks": {
                        "Comp": {
                            "enabled": True,
                            "reviewers": {"lega_pugliese": True},
                        }
                    },
                },
                file_path=r"T:\VFX-PROJA\101\PROJA_101_020\plate.exr",
            )
        self.assertIsNotNone(created)
        self.assertEqual(created["id"], 302)
        self.assertEqual(mgr.last_create_result["status"], "partial")
        joined_errors = " ".join(mgr.last_create_result["errors"])
        self.assertIn("reviewers", joined_errors)
        self.assertIn("ruta base", joined_errors)
        self.assertEqual(len(mgr._last_created_tasks), 1)


class ShotSyncOtherModulesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ini_path = Path(self.tmp.name) / "LGA_HieroTools_context.ini"
        self.ini_path.write_text("[Context]\nmode = studio\n[Backend]\nprovider = ShotSync\n", encoding="utf-8")
        self.env_patch = mock.patch.dict(
            os.environ,
            {ctx_profile.ENV_CONTEXT_INI: str(self.ini_path), ctx_profile.ENV_BACKEND: ""},
            clear=False,
        )
        self.env_patch.start()
        self.db_patch = mock.patch.object(
            ctx_profile, "_has_local_shotsync_db", return_value=False
        )
        self.db_patch.start()

    def tearDown(self):
        self.db_patch.stop()
        self.env_patch.stop()
        self.tmp.cleanup()

    def test_show_in_flow_builds_shotreview_urls_without_shotgun(self):
        mod = _load_module("show_in_flow_sp", S3_DIR / "LGA_NKS_Flow_ShowInFlow.py")
        mgr = mod.ShotSyncManager(context_mode="studio")
        with mock.patch(
            "LGA_NKS_Shared.LGA_NKS_ShotSyncCli.get_session_info",
            return_value=ShotSyncSessionInfo(backend_url="https://shotsync.wanka.tv"),
        ):
            self.assertEqual(mgr.get_task_url(42), "https://shotsync.wanka.tv/tasks/42")
            self.assertEqual(mgr.get_shot_url(9), "https://shotsync.wanka.tv/shots/9")

    def test_shot_priority_manager_toggles_high_and_normal(self):
        mod = _load_module("shot_prio_sp", S3_DIR / "LGA_NKS_Flow_ShotPriority.py")
        sent = []

        def fake_cmd(action, payload=None, context="studio", **kwargs):
            sent.append((action, dict(payload or {})))
            return ShotSyncCommandResult(ok=True, action=action, data={})

        mgr = mod.ShotSyncPriorityManager(context_mode="studio")
        with mock.patch.object(
            mod,
            "sp_find_shot_and_tasks",
            return_value=({"id": 10}, {"id": 301, "code": "PROJA_101_010", "sg_prioridad": None}, [], {}),
        ), mock.patch.object(mod, "sp_run_command", side_effect=fake_cmd):
            shot = mgr.find_shot("PROJA", "PROJA_101_010")
            self.assertIsNotNone(shot)
            p1, m1 = mgr.toggle_shot_priority(301)
            self.assertEqual(p1, "high")
            self.assertIn("ALTA", m1)
            p2, m2 = mgr.toggle_shot_priority(301)
            self.assertIsNone(p2)
            self.assertIn("NORMAL", m2)
        self.assertEqual(sent[0], ("shot.set_priority", {"shot_id": 301, "priority": 1}))
        self.assertEqual(sent[1], ("shot.set_priority", {"shot_id": 301, "priority": 0}))

    def test_shot_priority_manager_caches_project_and_catches_cli_error(self):
        mod = _load_module("shot_prio_cache_sp", S3_DIR / "LGA_NKS_Flow_ShotPriority.py")
        find_calls = {"n": 0}
        inspect_data = {
            "sequences": [{"id": 20, "code": "101"}],
            "shots": [
                {"id": 301, "code": "PROJA_101_010", "sequence_id": 20, "priority": 0},
                {"id": 302, "code": "PROJA_101_020", "sequence_id": 20, "priority": 1},
            ],
        }

        def fake_find(proj_name, shot_code, context="studio"):
            find_calls["n"] += 1
            if proj_name == "BROKEN":
                raise mod.ShotSyncCliError("network down")
            return (
                {"id": 10, "name": proj_name},
                {"id": 301, "code": "PROJA_101_010", "sg_prioridad": None},
                [],
                inspect_data,
            )

        mgr = mod.ShotSyncPriorityManager(context_mode="studio")
        with mock.patch.object(mod, "sp_find_shot_and_tasks", side_effect=fake_find):
            s1 = mgr.find_shot("PROJA", "PROJA_101_010")
            s2 = mgr.find_shot("PROJA", "PROJA_101_020")
            s_err = mgr.find_shot("BROKEN", "BROKEN_101_010")
        self.assertEqual(s1["id"], 301)
        self.assertEqual(s2["id"], 302)
        self.assertEqual(s2["sg_prioridad"], "high")
        self.assertEqual(find_calls["n"], 2)  # 1 para PROJA (cacheado para s2), 1 para BROKEN
        self.assertIsNone(s_err)
        self.assertIn("network down", mgr.last_find_error)

    def test_triple_check_propagates_inspect_error_for_sequences(self):
        from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import ShotSyncCliError

        def fake_run(action, payload=None, context="studio", **kwargs):
            if action == "project.list":
                return ShotSyncCommandResult(ok=True, action=action, data={"projects": [{"id": 10, "name": "PROJA"}]})
            if action == "project.triple_check_snapshot":
                return ShotSyncCommandResult(
                    ok=True,
                    action=action,
                    data={
                        "project": {"id": 10, "name": "PROJA"},
                        "shots": [{"id": 301, "code": "PROJA_101_010", "sequence_id": 20, "status": "progre"}],
                        "tasks": [],
                        "versions": [],
                    },
                )
            if action == "project.inspect":
                raise ShotSyncCliError("inspect timeout")
            return ShotSyncCommandResult(ok=True, action=action, data={})

        with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=fake_run):
            with self.assertRaises(ShotSyncCliError):
                tc_core.fetch_shotsync_project("PROJA", lambda c: "comp")

    def test_update_thumb_workers_use_download_media_and_upload_file(self):
        mod = _load_module("update_thumb_sp", S3_DIR / "LGA_NKS_Flow_UpdateThumb.py")
        loaded_events = []
        uploaded_events = []

        with tempfile.TemporaryDirectory() as tmp:
            snap = Path(tmp) / "snap.jpg"
            snap.write_bytes(b"newjpg")

            def fake_dl(url, out_path, context="studio", **kwargs):
                Path(out_path).write_bytes(b"curjpg")
                return {"ok": True, "out": out_path, "bytes": 6}

            with mock.patch.object(
                mod,
                "sp_find_shot_and_tasks",
                return_value=({"id": 10}, {"id": 301, "code": "PROJA_101_010", "slate_frame_url": "/m/slate"}, [], {}),
            ), mock.patch.object(mod, "sp_download_media", side_effect=fake_dl):
                worker = mod.LoadShotWorker("PROJA", "PROJA_101_010", target=mod.TARGET_SLATE_FRAME)
                worker.signals.loaded.connect(lambda data: loaded_events.append(data))
                worker.run()

            self.assertEqual(len(loaded_events), 1)
            cur_path = loaded_events[0]["current_thumb_path"]
            self.assertTrue(cur_path and os.path.isfile(cur_path))
            os.remove(cur_path)

            upload_calls = []

            def fake_up(path, kind, payload=None, context="studio", **kwargs):
                upload_calls.append((path, kind, dict(payload or {})))
                return {"ok": True, "upload_kind": kind}

            with mock.patch.object(mod, "sp_upload_file", side_effect=fake_up):
                up_worker = mod.UploadThumbWorker(301, str(snap), target=mod.TARGET_SLATE_FRAME)
                up_worker.signals.finished.connect(lambda ok, msg: uploaded_events.append((ok, msg)))
                up_worker.run()

            self.assertEqual(uploaded_events, [(True, mod.TARGETS[mod.TARGET_SLATE_FRAME]["done"])])
            self.assertEqual(upload_calls, [(str(snap), "slate_frame", {"shot_id": 301})])

    def test_triple_check_fetch_shotsync_project(self):
        def fake_run(action, payload=None, context="studio", **kwargs):
            if action == "project.list":
                return ShotSyncCommandResult(ok=True, action=action, data={"projects": [{"id": 10, "name": "PROJA"}]})
            if action == "project.triple_check_snapshot":
                return ShotSyncCommandResult(
                    ok=True,
                    action=action,
                    data={
                        "project": {"id": 10, "name": "PROJA"},
                        "shots": [{"id": 301, "code": "PROJA_101_010_WAN", "sequence_id": 20, "status": "progre"}],
                        "tasks": [{"id": 401, "shot_id": 301, "content": "Comp", "status": "revleg"}],
                        "versions": [{"id": 901, "shot_id": 301, "task_id": 401, "code": "PROJA_101_010_WAN_comp_v004", "status": "vwd", "created_at": "2026-12-01"}],
                    },
                )
            if action == "project.inspect":
                return ShotSyncCommandResult(ok=True, action=action, data={"sequences": [{"id": 20, "code": "101"}]})
            return ShotSyncCommandResult(ok=True, action=action, data={})

        with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=fake_run):
            found, shots, stats = tc_core.fetch_shotsync_project(
                "PROJA", lambda c: "comp" if (c or "").lower() == "comp" else None
            )
        self.assertTrue(found)
        self.assertEqual(shots["proja_101_010_wan"]["sequence"], "101")
        self.assertEqual(shots["proja_101_010_wan"]["tasks"]["comp"]["versions"][0]["code"], "PROJA_101_010_WAN_comp_v004")
        self.assertEqual(stats["versions"], 1)

    def test_open_path_uses_shotsync_binary(self):
        mod = _load_module("open_path_sp", S3_DIR / "LGA_NKS_PipeSync_OpenPath.py")
        with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.find_shotsync_binary", return_value=r"C:\Portable\LGA_ShotSync\ShotSync.exe"):
            cmd = mod.build_pipesync_cmd(r"T:\VFX-PROJA\101\PROJA_101_010_WAN")
        self.assertEqual(
            cmd,
            [
                r"C:\Portable\LGA_ShotSync\ShotSync.exe",
                "--path",
                r"T:\VFX-PROJA\101\PROJA_101_010_WAN",
                "--context",
                "studio",
            ],
        )

    def test_assign_and_clear_assignees_shotsync(self):
        assign_mod = _load_module("assign_sp", ASSIGN_DIR / "LGA_NKS_Flow_Assign_Assignee.py")
        sent = []

        def fake_cmd(action, payload=None, context="studio", **kwargs):
            sent.append((action, dict(payload or {})))
            if action == "people.list":
                return ShotSyncCommandResult(ok=True, action=action, data={"people": [{"id": 55, "name": "Ana Artista", "project_ids": [10]}]})
            return ShotSyncCommandResult(ok=True, action=action, data={})

        with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command", side_effect=fake_cmd), \
             mock.patch.object(assign_mod, "sp_run_command", side_effect=fake_cmd):
            mgr = assign_mod.ShotSyncAssignManager(context_mode="studio")
            user = mgr.find_user_by_name("Ana Artista")
            self.assertEqual(user["id"], 55)
            ok, _msg, new_list = mgr.add_assignee_to_task(400, [], user)
            self.assertTrue(ok)
            self.assertEqual(len(new_list), 1)
        self.assertIn(("task.set_people", {"task_id": 400, "responsible_ids": [55]}), sent)


class ProjectsPanelBackendSwitchTests(unittest.TestCase):
    def setUp(self):
        from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets

        self.QtWidgets = QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.tmp = tempfile.TemporaryDirectory()
        self.ini_path = Path(self.tmp.name) / "LGA_HieroTools_context.ini"
        self.ini_path.write_text("[Context]\nmode = studio\n", encoding="utf-8")
        self.env_patch = mock.patch.dict(
            os.environ,
            {ctx_profile.ENV_CONTEXT_INI: str(self.ini_path), ctx_profile.ENV_BACKEND: ""},
            clear=False,
        )
        self.env_patch.start()
        # Una PC con PipeSync y sin la base de ShotSync, sea cual sea esta maquina.
        self.db_patch = mock.patch.multiple(
            ctx_profile,
            _has_local_shotsync_db=lambda *_a, **_k: False,
            _has_local_pipesync_db=lambda *_a, **_k: True,
        )
        self.db_patch.start()

    def tearDown(self):
        self.db_patch.stop()
        self.env_patch.stop()
        self.tmp.cleanup()

    def test_backend_toggle_persists_shotsync_and_locks_on_client(self):
        import ast
        import copy

        ui_mod = _load_module("ui_mgr_mod", PROJECTS_DIR / "LGA_NKS_UIManager.py")
        panel_path = REPO_ROOT / "LGA_NKS_Projects_Panel.py"
        tree = ast.parse(panel_path.read_text(encoding="utf-8-sig"))
        panel_class = next(
            node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "ProjectsPanel"
        )
        ns = {
            "os": os,
            "Path": Path,
            "Style": ui_mod.Style,
            "QtCore": sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtCore,
            "is_widget_alive": sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].is_widget_alive,
            "BACKEND_PIPESYNC": ctx_profile.BACKEND_PIPESYNC,
            "BACKEND_SHOTSYNC": ctx_profile.BACKEND_SHOTSYNC,
            "can_choose_backend": ctx_profile.can_choose_backend,
            "get_backend_mode": ctx_profile.get_backend_mode,
            "get_context_mode": ctx_profile.get_context_mode,
            "normalize_backend_mode": ctx_profile.normalize_backend_mode,
            "write_backend_mode": ctx_profile.write_backend_mode,
            "invalidate_session_cache": lambda: None,
            "refresh_color_management_cache": lambda: None,
            "refresh_vendors_cache": lambda: None,
            "load_project_colors": lambda: None,
            "notify_backend_change": lambda b: None,
            "show_warning": lambda *a, **k: None,
            "debug_print": lambda *a, **k: None,
            "set_custom_tooltip": lambda widget, text, *a, **k: widget.setToolTip(text),
            "TOOLTIPS": {
                "ctx_client": "Client",
                "ctx_studio": "Studio",
                "backend_pipesync": "Usar PipeSync (Flow / ShotGrid)",
                "backend_shotsync": "Usar ShotSync (ShotReview)",
            },
        }
        for method_name in (
            "_refresh_context_toggle",
            "_refresh_backend_toggle",
            "_write_backend_mode",
            "set_backend_mode",
        ):
            fn = copy.deepcopy(
                next(
                    n for n in panel_class.body
                    if isinstance(n, ast.FunctionDef) and n.name == method_name
                )
            )
            exec(compile(ast.Module(body=[fn], type_ignores=[]), str(panel_path), "exec"), ns)

        class DummyPanel:
            debug_print = staticmethod(lambda *a, **k: None)

            def _get_context_ini_path(self):
                return Path(os.environ[ctx_profile.ENV_CONTEXT_INI])

            def start_scan(self):
                self.scans = getattr(self, "scans", 0) + 1

            def _reload_after_context_switch(self):
                self.start_scan()

        for method_name in (
            "_refresh_context_toggle",
            "_refresh_backend_toggle",
            "_write_backend_mode",
            "set_backend_mode",
        ):
            setattr(DummyPanel, method_name, ns[method_name])

        p = DummyPanel()
        with mock.patch.object(ui_mod, "SWITCH_ALLOWED_LOGIN", "lega@wanka.tv"), \
             mock.patch.object(ui_mod, "GET_NORMAL_PIPESYNC_LOGIN", lambda: "lega@wanka.tv"):
            ctx_w = ui_mod.UIManager._build_context_toggle(p)
            be_w = ui_mod.UIManager._build_backend_toggle(p)
        self.assertIsNotNone(ctx_w)
        self.assertIsNotNone(be_w)
        self.assertTrue(p.backend_shotsync_btn.isEnabled())
        # Con una sola app en la PC no hay nada que elegir
        self.assertFalse(p.backend_toggle_widget.isVisible())

        # Cambiar a ShotSync en studio
        p.set_backend_mode("shotsync")
        self.assertEqual(ctx_profile.get_backend_mode(), "shotsync")
        self.assertIn("ShotSync", self.ini_path.read_text(encoding="utf-8"))

        # Al cambiar contexto a client, se fuerza PipeSync y se oculta el toggle sin textos de Client
        self.ini_path.write_text("[Context]\nmode = client\n[Backend]\nprovider = ShotSync\n", encoding="utf-8")
        p._refresh_context_toggle()
        self.assertEqual(ctx_profile.get_backend_mode(), "pipesync")
        self.assertFalse(p.backend_toggle_widget.isVisible())
        self.assertFalse(p.backend_pipesync_btn.isEnabled())
        self.assertFalse(p.backend_shotsync_btn.isEnabled())
        self.assertNotIn("#555555", p.backend_shotsync_btn.styleSheet())
        self.assertNotIn("Client", p.backend_shotsync_btn.toolTip())

        # Al volver a studio, el toggle vuelve a mostrarse con tooltips propios
        self.ini_path.write_text("[Context]\nmode = studio\n[Backend]\nprovider = ShotSync\n", encoding="utf-8")
        p._refresh_context_toggle()
        self.assertTrue(p.backend_toggle_widget.isVisible())
        self.assertTrue(p.backend_shotsync_btn.isEnabled())
        self.assertIn("ShotSync", p.backend_shotsync_btn.toolTip())

        # Con las dos apps se elige, aunque la elegida sea PipeSync
        self.ini_path.write_text("[Context]\nmode = studio\n[Backend]\nprovider = PipeSync\n", encoding="utf-8")
        with mock.patch.object(ctx_profile, "_has_local_shotsync_db", return_value=True):
            p._refresh_context_toggle()
            self.assertTrue(p.backend_toggle_widget.isVisible())

        # Tambien cuando GET_NORMAL_PIPESYNC_LOGIN no es Lega, PipeSync|ShotSync sigue visible en studio
        p2 = DummyPanel()
        with mock.patch.object(ui_mod, "GET_NORMAL_PIPESYNC_LOGIN", lambda: "artista@wanka.tv"):
            ctx_w2 = ui_mod.UIManager._build_context_toggle(p2)
            be_w2 = ui_mod.UIManager._build_backend_toggle(p2)
        self.assertIsNone(ctx_w2)
        self.assertIsNotNone(be_w2)

    def test_shot_info_refresh_worker_alignment_cancel_and_refresh_error(self):
        import json as _json

        mod = _load_module("shot_info_refresh_sp", REV_DIR / "LGA_NKS_Flow_Shot_info.py")
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "pipesync.db"
            conn = sqlite3.connect(str(db_path))
            conn.execute(
                "CREATE TABLE version_notes (id INTEGER PRIMARY KEY, note_sg_id INTEGER, attachment_info TEXT)"
            )
            conn.execute(
                "INSERT INTO version_notes VALUES (1, 100, ?)",
                (
                    _json.dumps(
                        [
                            {"name": "annot_0010.jpg", "url": "/m/fail"},
                            {"name": "annot_0020.jpg", "url": "/m/ok"},
                        ]
                    ),
                ),
            )
            conn.execute("INSERT INTO version_notes VALUES (2, 200, '')")
            conn.commit()
            conn.close()

            # 1) Primer attachment falla (vacio/error), segundo ok -> updated_info alineado 1:1 con downloaded_paths
            results = []
            errors = []

            def fake_dl(url, dest, context="studio"):
                if url == "/m/ok":
                    Path(dest).write_bytes(b"jpgbytes")
                else:
                    Path(dest).write_bytes(b"")  # 0 bytes -> debe contar como fallido

            with mock.patch(
                "LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command",
                return_value=ShotSyncCommandResult(ok=True, action="media.refresh_passes", data={}),
            ), mock.patch(
                "LGA_NKS_Shared.LGA_NKS_ShotSyncCli.download_media",
                side_effect=fake_dl,
            ):
                w = mod.ShotSyncRefreshNoteAttachmentsWorker(1, str(db_path), cache_dir=tmp)
                w.signals.result_ready.connect(lambda r: results.append(r))
                w.signals.error.connect(lambda e, nid: errors.append((e, nid)))
                w.run()
            self.assertEqual(errors, [])
            self.assertEqual(len(results), 1)
            self.assertEqual(results[0]["status"], "partial")
            self.assertEqual(results[0]["failed_count"], 1)
            self.assertEqual(len(results[0]["local_attachment_paths"]), 1)
            self.assertEqual(len(results[0]["attachment_info"]), 1)
            self.assertEqual(results[0]["attachment_info"][0]["name"], "annot_0020.jpg")

            # 2) Sin attachments locales y media.refresh_passes falla -> emite error (NO no_attachments)
            results.clear()
            errors.clear()
            with mock.patch(
                "LGA_NKS_Shared.LGA_NKS_ShotSyncCli.run_command",
                side_effect=RuntimeError("server 503"),
            ):
                w2 = mod.ShotSyncRefreshNoteAttachmentsWorker(2, str(db_path), cache_dir=tmp)
                w2.signals.result_ready.connect(lambda r: results.append(r))
                w2.signals.error.connect(lambda e, nid: errors.append((e, nid)))
                w2.run()
            self.assertEqual(results, [])
            self.assertEqual(len(errors), 1)
            self.assertIn("503", errors[0][0])

            # 3) Cancelado antes de correr -> no emite ni result ni error
            results.clear()
            errors.clear()
            w3 = mod.ShotSyncRefreshNoteAttachmentsWorker(1, str(db_path), cache_dir=tmp)
            w3.cancel()
            w3.signals.result_ready.connect(lambda r: results.append(r))
            w3.signals.error.connect(lambda e, nid: errors.append((e, nid)))
            w3.run()
            self.assertEqual(results, [])
            self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
