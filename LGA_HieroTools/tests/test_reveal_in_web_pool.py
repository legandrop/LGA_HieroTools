"""Reveal in Web: pool propio de 2 hilos, sin tocar el pool global de Qt."""

import ast
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "LGA_NKS_Flow_S3_Panel_py" / "LGA_NKS_Flow_ShowInFlow.py"


class _Pool:
    created = []
    shared = None

    def __init__(self, parent=None):
        self.parent, self.max, self.started = parent, 32, []
        _Pool.created.append(self)

    @classmethod
    def globalInstance(cls):
        return cls.shared

    def setMaxThreadCount(self, count):
        self.max = count

    def start(self, worker):
        self.started.append(worker)


class _Clip:
    def __init__(self, path):
        self.path = path

    def name(self):
        return self.path

    def source(self):
        return self

    mediaSource = source

    def fileinfos(self):
        return [types.SimpleNamespace(filename=lambda: self.path)]


APP = object()


def _modules(clips):
    """Modulos falsos que pide el script. hiero.core es el mismo entre recargas."""
    signal = lambda *a: types.SimpleNamespace(connect=lambda cb: None, emit=lambda *x: None)
    qtcore = types.SimpleNamespace(
        QThreadPool=_Pool, QRunnable=type("QRunnable", (), {}), QObject=type("QObject", (), {}),
        Signal=signal, Slot=lambda *a: (lambda f: f),
        QCoreApplication=types.SimpleNamespace(instance=lambda: APP))
    widgets = mock.MagicMock()
    widgets.QDialog = type("QDialog", (), {})
    core = types.ModuleType("hiero.core")
    hiero = types.ModuleType("hiero")
    ui = types.ModuleType("hiero.ui")
    hiero.core, hiero.ui = core, ui
    adapter = mock.MagicMock(QtCore=qtcore, QtWidgets=widgets)
    ident = lambda f: f
    fakes = {
        "hiero": hiero, "hiero.core": core, "hiero.ui": ui, "shotgun_api3": mock.MagicMock(),
        "SecureConfig_Reader": mock.MagicMock(),
        "LGA_NKS_Shared.LGA_QtAdapter_HieroTools": adapter,
        "LGA_NKS_Shared.LGA_NKS_MessageBox": mock.MagicMock(),
        "LGA_NKS_Shared.LGA_NKS_ContextProfile": mock.MagicMock(),
        "LGA_NKS_Shared.LGA_NKS_ProjectBackend": mock.MagicMock(in_project_scope=ident),
        "LGA_NKS_Shared.LGA_NKS_ShotSyncCli": mock.MagicMock(ShotSyncCliError=RuntimeError),
        "LGA_NKS_Flow_NamingUtils": mock.MagicMock(),
    }
    getclip = mock.MagicMock()
    getclip.get_clips_to_process = lambda **k: clips
    for name in ("LGA_NKS_GetClip", "LGA_NKS_Shared.LGA_NKS_GetClip"):
        fakes[name] = getclip
    return fakes


def _click(func):
    """Lo que hace el panel: ejecutar el archivo de nuevo y llamar a la funcion."""
    spec = importlib.util.spec_from_file_location("LGA_NKS_Flow_ShowInFlow", str(SCRIPT))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    getattr(module, func)()
    return module


def _global_limit_changes(source):
    """Lineas que cambian el tope de QThreadPool.globalInstance(), directo o por una variable."""
    tree = ast.parse(source)
    functions = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)

    def nodes(scope):
        """Los nodos de un ambito, sin entrar en las funciones de adentro."""
        pending = list(ast.iter_child_nodes(scope))
        while pending:
            node = pending.pop()
            yield node
            if not isinstance(node, functions):
                pending.extend(ast.iter_child_nodes(node))

    def is_global(value, known):
        return ast.unparse(value) in known or any(
            isinstance(n, ast.Attribute) and n.attr == "globalInstance" for n in ast.walk(value))

    def names(scope_nodes, known):
        known = set(known)
        before = -1
        while before != len(known):
            before = len(known)
            for node in scope_nodes:
                value = getattr(node, "value", None)
                if isinstance(node, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and value is not None:
                    if is_global(value, known):
                        targets = getattr(node, "targets", None) or [node.target]
                        known.update(ast.unparse(target) for target in targets)
        return known

    # Los atributos (self.pool) valen en todo el archivo; un nombre, en su ambito
    attributes = {name for name in names(list(ast.walk(tree)), ()) if "." in name}
    lines = set()

    def visit(scope, inherited):
        scope_nodes = list(nodes(scope))
        own = {ast.unparse(t) for n in scope_nodes if isinstance(n, ast.Assign) for t in n.targets}
        known = names(scope_nodes, (inherited - own) | attributes)
        for node in scope_nodes:
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == "setMaxThreadCount" and is_global(node.func.value, known)):
                lines.add(node.lineno)
            if isinstance(node, functions):
                visit(node, known)

    visit(tree, set())
    return sorted(lines)


class RevealPoolTest(unittest.TestCase):
    def setUp(self):
        _Pool.shared = _Pool()
        _Pool.created = []
        self.clips = [_Clip("C:/x/PROJA_010_%03d_comp_v001_1001.exr" % i) for i in range(5)]
        self.fakes = _modules(self.clips)
        path = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), path))
        sys.path.insert(0, str(ROOT))
        patcher = mock.patch.dict(sys.modules, self.fakes)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_global_untouched_and_one_pool_across_reloads(self):
        _click("show_in_flow_from_selected_clip")
        _click("show_shot_in_flow_from_selected_clip")
        _click("show_in_flow_from_selected_clip")
        self.assertEqual(_Pool.shared.max, 32)
        self.assertEqual(_Pool.shared.started, [])
        self.assertEqual(len(_Pool.created), 1)
        pool = _Pool.created[0]
        self.assertEqual(pool.max, 2)
        self.assertEqual([w.clip_info[0] for w in pool.started], [c.path for c in self.clips] * 3)

    def test_pool_outlives_the_module(self):
        _click("show_in_flow_from_selected_clip")
        pool = _Pool.created[0]
        self.assertIs(self.fakes["hiero.core"]._lga_reveal_in_web_pool, pool)
        self.assertIs(pool.parent, APP)

    def test_nobody_changes_the_global_limit(self):
        """Un pool propio puede tener tope; el global de Qt, que es de todos, no."""
        found = []
        for path in ROOT.rglob("*.py"):
            rel = path.relative_to(ROOT).as_posix()
            if rel.startswith("tests/") or "/OIIO_Win/" in rel:
                continue
            source = path.read_text(encoding="utf-8-sig", errors="replace")
            if "setMaxThreadCount" in source:
                found += ["%s:%d" % (rel, line) for line in _global_limit_changes(source)]
        self.assertEqual(found, [])

    def test_the_check_sees_the_global_pool(self):
        """La prueba de arriba falla con el tope puesto directo o por una variable."""
        bad = {
            "directo": "QThreadPool.globalInstance().setMaxThreadCount(2)",
            "variable": "def f():\n    p = QtCore.QThreadPool.globalInstance()\n"
                        "    p.setMaxThreadCount(2)",
            "variable del modulo": "p = QThreadPool.globalInstance()\ndef f():\n"
                                   "    p.setMaxThreadCount(2)",
            "dos variables": "def f():\n    a = QThreadPool.globalInstance()\n    b = a\n"
                             "    b.setMaxThreadCount(2)",
            "atributo": "class A:\n    def f(self):\n"
                        "        self.p = QThreadPool.globalInstance()\n"
                        "    def g(self):\n        self.p.setMaxThreadCount(2)",
        }
        good = {
            "pool propio": "def f():\n    p = QThreadPool(app)\n    p.setMaxThreadCount(4)",
            "global sin tope": "def f():\n    p = QThreadPool.globalInstance()\n    p.start(w)",
            "mismo nombre en otra funcion": "def f():\n    p = QThreadPool.globalInstance()\n"
                                            "def g():\n    p = QThreadPool(app)\n"
                                            "    p.setMaxThreadCount(4)",
        }
        for name, source in bad.items():
            with self.subTest(name):
                self.assertEqual(len(_global_limit_changes(source)), 1)
        for name, source in good.items():
            with self.subTest(name):
                self.assertEqual(_global_limit_changes(source), [])


if __name__ == "__main__":
    unittest.main()
