"""Shot Priority: la red va en un worker, con las mismas escrituras y el mismo cartel."""

import os
from pathlib import Path
import sys
import threading
import types
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_shotsync_flows as flows

SCRIPT = Path(os.environ.get("SHOT_PRIORITY_SCRIPT") or flows.S3_DIR / "LGA_NKS_Flow_ShotPriority.py")


def setUpModule():
    flows.setUpModule()


def tearDownModule():
    flows.tearDownModule()


class _Flow:
    """Servidor de Flow falso. Anota cada llamada y desde que hilo llega."""

    def __init__(self, shots, fail=()):
        self.shots, self.fail = dict(shots), set(fail)
        self.calls, self.threads = [], set()

    def __call__(self, *_args, **_kwargs):
        self._note("connect")
        return self

    def _note(self, *call):
        self.calls.append(call)
        self.threads.add(threading.get_ident())

    def find(self, entity, filters, _fields):
        self._note("find", entity)
        if entity == "Project":
            return [{"id": 10, "name": filters[0][2]}]
        code = filters[1][2]
        return [{"id": int(code), "code": code}] if code.isdigit() and int(code) in self.shots else []

    def find_one(self, _entity, filters, _fields):
        self._note("find_one", filters[0][2])
        return {"sg_prioridad": self.shots[filters[0][2]]}

    def update(self, _entity, shot_id, data):
        self._note("update", shot_id, data["sg_prioridad"])
        if shot_id in self.fail:
            raise OSError("sin red")
        self.shots[shot_id] = data["sg_prioridad"]


class _HeldPool:
    """Pool que guarda los workers, para mirar que pasa mientras trabajan."""

    def __init__(self):
        self.workers = []

    def start(self, worker):
        self.workers.append(worker)

    def run(self):
        for worker in self.workers:
            thread = threading.Thread(target=worker.run)
            thread.start()
            thread.join(20)


class ShotPriorityWorkerTest(unittest.TestCase):
    def setUp(self):
        self.pool = _HeldPool()
        self.said, self.dual, self.later = [], [], []
        self.core = types.SimpleNamespace()
        self.module = self.load()
        self.target = types.SimpleNamespace(backend="pipesync", mode="studio", certain=True, project="PROJA")

    def load(self):
        """Como el panel: el archivo se vuelve a ejecutar en cada click."""
        module = flows._load_module("shot_priority_worker", SCRIPT)
        module.hiero = types.SimpleNamespace(core=self.core)
        module.QThreadPool = types.SimpleNamespace(globalInstance=lambda: self.pool)
        timer = types.SimpleNamespace(singleShot=lambda _ms, slot: self.later.append(slot))
        module.QtCore = types.SimpleNamespace(QTimer=timer)
        module.show_info = lambda _parent, title, text: self.said.append(("info", title, text))
        module.show_warning = lambda _parent, title, text: self.said.append(("warning", title, text))
        module.is_shotsync_backend = lambda: False
        module.get_flow_credentials_secure = lambda: ("url", "login", "clave")
        module.enqueue_dual_write = lambda kind, data: self.dual.append((kind, data))
        return module

    def click(self, flow, codes, module=None):
        module = module or self.module
        module.shotgun_api3 = types.SimpleNamespace(Shotgun=flow)
        module.resolve_clips_backend = lambda _clips: self.target
        clips = [{"project_name": "PROJA", "shot_code": c, "base_name": c, "file_path": c} for c in codes]
        with mock.patch.object(module.HieroOperations, "get_selected_clips_info", lambda _self: clips):
            module.toggle_shot_priority_from_selected_clip()

    def next_event(self):
        while self.later:
            self.later.pop(0)()

    def test_worker_is_released_in_another_event_after_the_message(self):
        held = []
        self.click(_Flow({1: None}), ["1"])
        worker = self.pool.workers[0]
        self.module.show_info = lambda *_args: held.append(
            (self.core._lga_shot_priority_worker is worker, list(self.later)))
        self.pool.run()
        self.assertEqual(held, [(True, [])])  # con el cartel a la vista, nada pendiente
        self.assertIs(self.core._lga_shot_priority_worker, worker)
        self.next_event()
        self.assertIsNone(self.core._lga_shot_priority_worker)

    def test_click_does_no_network_in_the_main_thread(self):
        flow = _Flow({1: None, 2: "high"})
        self.click(flow, ["1", "2"])
        self.assertEqual((flow.calls, self.said), ([], []))
        self.pool.run()
        self.assertNotIn(threading.get_ident(), flow.threads)
        self.assertEqual(len(self.pool.workers), 1)

    def test_same_calls_and_writes_in_the_same_order(self):
        flow = _Flow({1: None, 2: "high"})
        self.click(flow, ["1", "missing", "2"])
        self.pool.run()
        self.assertEqual(flow.calls, [
            ("connect",),
            ("find", "Project"), ("find", "Shot"), ("find_one", 1), ("update", 1, "high"),
            ("find", "Project"), ("find", "Shot"),
            ("find", "Project"), ("find", "Shot"), ("find_one", 2), ("update", 2, None),
        ])
        self.assertEqual([item["shot_id"] for _kind, data in self.dual for item in data["items"]], [1, 2])
        self.assertEqual(self.said, [("warning", "Resultados", (
            "Resultados (2/3 exitosos):\n\n"
            "✓ 1: Prioridad cambiada de NORMAL a ALTA\n"
            "✗ missing: Shot 'missing' no encontrado en proyecto 'PROJA'\n"
            "✓ 2: Prioridad cambiada de ALTA a NORMAL\n"))])

    def test_messages(self):
        for shots, fail, codes, expected in (
            ({1: None}, (), ["1"], ("info", "Prioridad Cambiada", "Shot: 1\nPrioridad cambiada de NORMAL a ALTA")),
            ({1: None}, (1,), ["1"], ("warning", "Error", "Error al cambiar prioridad: sin red")),
            ({1: None, 2: None}, (), ["1", "2"], ("info", "Prioridades Cambiadas", (
                "Se cambiaron las prioridades de 2 shots:\n\n"
                "• 1: Prioridad cambiada de NORMAL a ALTA\n• 2: Prioridad cambiada de NORMAL a ALTA\n"))),
        ):
            self.pool.workers, self.said[:] = [], []
            self.click(_Flow(shots, fail), codes)
            self.pool.run()
            self.next_event()
            self.assertEqual(self.said, [expected])

    def test_second_click_while_working_writes_nothing(self):
        flow = _Flow({1: None})
        self.click(flow, ["1"])
        self.click(flow, ["1"], self.load())
        self.assertEqual(len(self.pool.workers), 1)
        self.assertIn("Todavía", self.said.pop()[2])
        self.pool.run()
        self.assertEqual([call for call in flow.calls if call[0] == "update"], [("update", 1, "high")])
        self.pool.workers = []
        self.next_event()
        self.click(flow, ["1"], self.load())  # termino: se puede de nuevo
        self.assertEqual(len(self.pool.workers), 1)

    def test_an_unexpected_error_is_shown_and_frees_the_button(self):
        def broken():
            raise RuntimeError("config rota")

        self.module.get_flow_credentials_secure = broken
        self.click(_Flow({}), ["1"])
        self.pool.run()
        self.assertEqual(self.said, [("warning", "Error", "Error al cambiar prioridad: config rota")])
        self.next_event()
        self.assertIsNone(self.core._lga_shot_priority_worker)

    def test_worker_runs_with_the_app_of_the_project(self):
        seen = []
        self.module.is_shotsync_backend = lambda: seen.append(
            sys.modules["_lga_nks_project_backend_state"].local.stack[-1]) or False
        self.click(_Flow({1: None}), ["1"])
        self.pool.run()
        self.assertTrue(seen)
        self.assertTrue(all(target is self.target for target in seen))


if __name__ == "__main__":
    unittest.main()
