"""Un script que se ejecuta en cada click no puede alargar sys.path cada vez."""

import ast
import contextlib
import importlib.abc
import importlib.machinery
import io
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
# No se ejecutan por click: uno se importa una sola vez, el otro es un proceso aparte.
ONCE = {"wasabi_policy_utils.py", "LGA_NKS_Flow_Push_connector.py"}


# logging también es falso: un log abierto no deja borrar la carpeta temporal.
REAL = set(sys.stdlib_module_names) - {"logging"}


def is_sys_path(node):
    return ast.unparse(node).lstrip("_") == "sys.path"


def guards(node, added):
    """El `if` pregunta por la misma carpeta que después se agrega."""
    return isinstance(node, ast.If) and any(
        isinstance(c, ast.Compare) and isinstance(c.ops[0], ast.NotIn)
        and ast.unparse(c.left) == added and is_sys_path(c.comparators[0])
        for c in ast.walk(node.test))


def path_adds(source):
    """(línea, tiene control) de cada sys.path.insert() o append()."""
    found = []

    def visit(node, above):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("insert", "append") and is_sys_path(node.func.value)):
            added = ast.unparse(node.args[-1])
            found.append((node.lineno, any(guards(up, added) for up in above)))
        for child in ast.iter_child_nodes(node):
            visit(child, above + [node])

    visit(ast.parse(source), [])
    return found


def click_scripts():
    files = list(ROOT.glob("*_py/*.py")) + list((ROOT / "LGA_NKS_Shared").glob("*.py"))
    return [f for f in sorted(files) if f.name not in ONCE]


class FakeMeta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Fake

    def __or__(cls, other):
        return cls

    def __add__(cls, other):
        return other

    def __iter__(cls):
        return iter(())


class Fake(metaclass=FakeMeta):
    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Fake()

    def __call__(self, *args, **kwargs):
        return Fake()

    def __add__(self, other):
        return other

    def __radd__(self, other):
        return other

    def __iter__(self):
        return iter(())


class FakeModule(types.ModuleType):
    __path__ = []

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Fake


class FakeImports(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Todo lo que no es de Python (hiero, Qt, el pack) se importa falso."""

    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in REAL:
            return None
        return importlib.machinery.ModuleSpec(name, self, is_package=True)

    def create_module(self, spec):
        return FakeModule(spec.name)

    def exec_module(self, module):
        pass


def path_after_each_run(script, runs=3):
    """Ejecuta una copia del script, como el panel en cada click."""
    with tempfile.TemporaryDirectory() as folder:
        pack = Path(folder) / "LGA_HieroTools"
        (pack / "LGA_NKS_Shared").mkdir(parents=True)
        copy = pack / script.parent.name / script.name
        copy.parent.mkdir(exist_ok=True)
        code = compile(script.read_text(encoding="utf-8-sig"), str(copy), "exec")
        real = [m for m in sys.modules if m.split(".")[0] in REAL]
        sizes = []
        with mock.patch.dict(sys.modules, {m: sys.modules[m] for m in real}, clear=True), \
                mock.patch.object(sys, "path", list(sys.path)), \
                mock.patch.object(sys, "meta_path", [FakeImports()] + sys.meta_path), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            for _ in range(runs):
                module = types.ModuleType(script.stem)
                module.__file__ = str(copy)
                sys.modules[script.stem] = module
                exec(code, module.__dict__)
                sizes.append(list(sys.path))
                # Pull deja abierto su log: sin cerrarlo no se puede borrar la carpeta.
                logger = vars(module).get("debug_logger")
                getattr(logger, "_lga_pull_file", Fake()).close()
        return sizes


class SysPathRepeatsTest(unittest.TestCase):
    def test_every_add_asks_first(self):
        bad = [f"{f.parent.name}/{f.name}:{line}" for f in click_scripts()
               for line, guarded in path_adds(f.read_text(encoding="utf-8-sig")) if not guarded]
        self.assertEqual(bad, [], "sys.path se agrega sin `if carpeta not in sys.path`")

    def test_running_again_does_not_grow_the_path(self):
        done = 0
        for script in click_scripts():
            if script.parent.name == "LGA_NKS_Shared":
                continue  # esos se importan una vez; los cubre la regla
            if not path_adds(script.read_text(encoding="utf-8-sig")):
                continue
            with self.subTest(script.name):
                first, *again = path_after_each_run(script)
                self.assertTrue(all(paths == first for paths in again))
                done += 1
        self.assertGreater(done, 30)

    def test_the_rule_sees_a_bare_add(self):
        self.assertEqual(path_adds("import sys\nsys.path.insert(0, a)"), [(2, False)])
        self.assertEqual(path_adds("if b not in sys.path:\n    sys.path.append(a)"), [(2, False)])
        self.assertEqual(path_adds("if a not in sys.path:\n    sys.path.append(a)"), [(2, True)])


if __name__ == "__main__":
    unittest.main()
