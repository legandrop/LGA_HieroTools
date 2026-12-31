"""Los paneles con PipeSync Client y ShotSync en la misma PC.

PROJA es de PipeSync Client (Flow) y PROJB de ShotSync. Se simula lo de mas
abajo, el proceso que se lanza, y se mira a que servidor salio cada cosa. Los ids se
repiten en las dos bases a proposito: un cambio que tome el id de una base y el
servidor de la otra le cae a un plano ajeno.
"""

import datetime
import json
import os
import platform
import sqlite3
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from client_pc import PIPESYNC, SHOTSYNC, ClientPC
import test_shotsync_flows as flows

import LGA_NKS_PipeSyncEvents as events_plain
import LGA_NKS_Shared.LGA_NKS_ContextProfile as ctx
import LGA_NKS_Shared.LGA_NKS_PipeSyncEvents as events
import LGA_NKS_Shared.LGA_NKS_ProjectBackend as pb
import LGA_NKS_Shared.LGA_NKS_ShotSyncCli as cli

sys.modules.setdefault("nuke", types.ModuleType("nuke"))
platform.system()  # la primera vez lanza un proceso, y aca subprocess.run se reemplaza


class Anything:
    """Sirve de cualquier cosa de Qt que un modulo use al cargarse."""

    def __init__(self, *_args, **_kwargs):
        pass

    def __getattr__(self, _name):
        return Anything()

    def __call__(self, *_args, **_kwargs):
        return Anything()


def load_with_loose_qt(name, path):
    """Carga un modulo que usa mas Qt que el que traen los stubs de los otros tests."""
    adapter = sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"]
    with mock.patch.object(adapter.QtGui, "QColor", Anything), \
         mock.patch.dict(vars(adapter), {
             "__getattr__": lambda _name: Anything, "iter_live_widgets": lambda **_kw: [],
         }):
        return flows._load_module(name, path)

FLOW_CONFIG = {
    "Flow": {"Url": "https://flow.test", "Login": "x@y.z", "Password": "p"}
}


def clip(project, version="v005"):
    shot = project + "_010_020"
    name = "%s_comp_%s" % (shot, version)
    path = "N:/VFX-%s/010/%s/Comp/4_publish/%s/%s_%%04d.exr" % (project, shot, name, name)
    return {"base_name": name, "original_file_name": name + "_%04d.exr", "file_path": path}


class FakeProcesses:
    """Reemplaza subprocess.run: anota que se lanzo y contesta que todo salio bien."""

    def __init__(self):
        self.calls = []  # (servidor, accion, lado, exe)
        self.only_side = ""  # una ShotSync que trabaja siempre del mismo lado
        self.old_shotsync = False  # hasta la 1.10 solo --session-info dice su lado

    def _side(self, cmd, env):
        """El lado con el que trabaja una ShotSync instalada: hasta la 1.10 no mira `--context`."""
        by_name = "client" if "client" in Path(cmd[0]).name.lower() else "studio"
        return self.only_side or (env or os.environ).get("SHOTSYNC_CONTEXT") or by_name

    def __call__(self, cmd, **kwargs):
        if str(cmd[1]).endswith("LGA_NKS_Flow_Push_connector.py"):
            self.calls.append(("flow", cmd[2], "", cmd[0]))
            answer = {
                "success": True,
                "applied": {
                    "task_status": True, "version_status": True, "version_status_value": "vwd",
                    "note": True,
                },
                "flow_ids": {"task_id": 400},
            }
            return types.SimpleNamespace(returncode=0, stdout=json.dumps(answer), stderr="")
        action = cmd[cmd.index("--cmd") + 1] if "--cmd" in cmd else "session_info"
        side = self._side(cmd, kwargs.get("env"))
        self.calls.append(("shotsync", action, side, cmd[0]))
        answer = {"ok": True, "action": action, "context": side, "data": self._data(action)}
        if self.old_shotsync and action != "session_info":
            del answer["context"]
        return types.SimpleNamespace(
            returncode=0, stdout=json.dumps(answer).encode("utf-8"), stderr=b""
        )

    @staticmethod
    def _data(action):
        if action == "project.list":
            return {"projects": [{"id": 10, "name": "PROJB", "code": "PROJB"}]}
        if action == "project.inspect":
            return {
                "project": {"id": 10, "name": "PROJB", "code": "PROJB"},
                "sequences": [{"id": 20, "code": "010"}],
                "shots": [{"id": 300, "sequence_id": 20, "code": "PROJB_010_020"}],
                "tasks": [{"id": 400, "shot_id": 300, "content": "Comp", "status": "revleg"}],
                "task_people": [{"task_id": 400, "person_id": 55, "relation": "responsible"}],
                "people": [{"id": 55, "name": "Ana Artista", "login": "ana@test"}],
            }
        if action == "version.list_for_task":
            return {"versions": [{"id": 900, "code": "PROJB_010_020_comp_v005"}]}
        return {"id": 777}

    def servers(self):
        return {call[0] for call in self.calls}


class TwoAppsTest(unittest.TestCase):
    def setUp(self):
        self.pc = ClientPC()
        self.pc.__enter__()
        self.addCleanup(self.pc.__exit__, None, None, None)
        self.pc.install(PIPESYNC, projects=["PROJA"], config=dict(FLOW_CONFIG))
        self.pc.install(SHOTSYNC, projects=["PROJB"])
        for app, shot in ((PIPESYNC, "PROJA_010_020"), (SHOTSYNC, "PROJB_010_020")):
            self.pc.add_shot(app, shot, versions=[(5, shot + "_comp_v005", "2026-12-01")])
        self.processes = FakeProcesses()
        self.channels = []
        cli.invalidate_session_cache()

        def send(name, data):
            self.channels.append((name, json.loads(data)["context"]))
            return True, ""

        for patch in (
            mock.patch("subprocess.run", self.processes),
            mock.patch.object(events, "_send_windows", send),
            mock.patch.object(events_plain, "_send_windows", send),
            mock.patch.object(events, "_send_unix", send),
            mock.patch.object(events_plain, "_send_unix", send),
        ):
            patch.start()
            self.addCleanup(patch.stop)


class Push(TwoAppsTest):
    def setUp(self):
        super().setUp()
        self.push = flows._load_module("push_client", flows.REV_DIR / "LGA_NKS_Flow_Push.py")
        self.warnings = []
        for patch in (
            mock.patch.object(self.push.Worker, "apply_xyplorer_tag"),
            mock.patch.object(
                self.push, "show_warning", lambda _p, title, text: self.warnings.append(text)
            ),
            mock.patch.object(self.push, "enqueue_dual_write"),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def run_worker(self, project):
        worker = self.push.Worker("Corrections", message="nota", **clip(project))
        errors = []
        worker.signals.error.connect(errors.append)
        worker.run()
        self.assertEqual(errors, [])

    def test_un_proyecto_de_shotsync_va_entero_a_shotsync_client(self):
        self.run_worker("PROJB")
        self.assertEqual(self.processes.servers(), {"shotsync"})
        actions = [call[1] for call in self.processes.calls]
        for action in ("task.set_status", "version.update", "note.create"):
            self.assertIn(action, actions)
        for _server, action, side, exe in self.processes.calls:
            self.assertEqual(side, "client", action)
            self.assertEqual(Path(exe), self.pc.folder(SHOTSYNC) / "ShotSync.exe")
        self.assertEqual(self.pc.task_status(SHOTSYNC, "PROJB_010_020"), "corr")
        self.assertEqual(self.pc.task_status(PIPESYNC, "PROJA_010_020"), "old")
        self.assertEqual(self.channels, [("ShotSync_Events_Client", "client")])

    def test_un_proyecto_de_pipesync_va_entero_a_flow(self):
        self.run_worker("PROJA")
        self.assertEqual(self.processes.servers(), {"flow"})
        self.assertEqual(self.pc.task_status(PIPESYNC, "PROJA_010_020"), "corr")
        self.assertEqual(self.pc.task_status(SHOTSYNC, "PROJB_010_020"), "old")
        self.assertEqual(self.channels, [("PipeSync_Events_Client", "client")])

    def test_la_nota_queda_en_la_version_del_clip_y_no_en_la_ultima(self):
        for project, app in (("PROJA", PIPESYNC), ("PROJB", SHOTSYNC)):
            shot = project + "_010_020"
            con = sqlite3.connect(str(self.pc.db_path(app)))
            con.execute(
                "INSERT INTO versions (task_id, version_number, version_sg_id, version_code, status)"
                " SELECT task_id, 6, 901, ?, 'old' FROM versions WHERE version_code = ?",
                (shot + "_comp_v006", shot + "_comp_v005"),
            )
            con.commit()
            con.close()
            self.run_worker(project)
            self.assertEqual(self.pc.notes(app), [(5, "vwd", "nota")])

    def note_numbers(self, app):
        con = sqlite3.connect(str(self.pc.db_path(app)))
        numbers = [row[0] for row in con.execute("SELECT note_sg_id FROM version_notes")]
        con.close()
        return numbers

    def test_la_nota_local_de_shotsync_lleva_el_numero_del_servidor(self):
        # El sync de ShotSync reconoce una nota por ese numero: sin el, la agrega otra vez.
        self.run_worker("PROJB")
        self.assertEqual(self.note_numbers(SHOTSYNC), [777])
        # PipeSync borra y vuelve a escribir las notas de la version en cada sync.
        self.run_worker("PROJA")
        self.assertEqual(self.note_numbers(PIPESYNC), [None])

    def test_si_el_sync_ya_trajo_la_nota_no_se_repite(self):
        con = sqlite3.connect(str(self.pc.db_path(SHOTSYNC)))
        con.execute("INSERT INTO version_notes (version_id, note_sg_id, content) VALUES (1, 777, 'nota')")
        con.commit()
        con.close()
        self.run_worker("PROJB")
        self.assertEqual(self.note_numbers(SHOTSYNC), [777])

    def test_si_no_se_sabe_de_quien_es_no_sale_nada(self):
        self.assertFalse(self.push.Push_Task_Status("Corrections", **clip("PROJZ")))
        self.assertIn("Nothing was changed", self.warnings[0])
        worker = self.push.Worker("Corrections", message="nota", **clip("PROJZ"))
        errors = []
        worker.signals.error.connect(errors.append)
        worker.run()
        self.assertIn("PROJZ is not in ShotSync or in PipeSync Client on this computer", errors[0])
        self.assertEqual(self.processes.calls, [])

    def test_una_escritura_que_se_olvido_del_proyecto_no_sale(self):
        answer = self.push.call_flow_connector("execute_full_push", **clip("PROJB"))
        self.assertFalse(answer["success"])
        with self.assertRaises(cli.ShotSyncCliError):
            cli.run_command("task.set_status", {"task_id": 400}, context="client")
        self.assertEqual(self.processes.calls, [])

    def test_el_lado_no_lo_decide_quien_abrio_nuke_studio(self):
        # Abierto desde la ShotSync del estudio, NKS hereda su SHOTSYNC_CONTEXT.
        with mock.patch.dict(os.environ, {"SHOTSYNC_CONTEXT": "studio"}):
            self.run_worker("PROJB")
        self.assertEqual({call[2] for call in self.processes.calls}, {"client"})

    def test_si_contesta_la_shotsync_del_estudio_no_se_escribe(self):
        self.processes.only_side = "studio"
        with pb.project_scope("PROJB"), self.assertRaises(cli.ShotSyncCliError) as caught:
            cli.run_command("task.set_status", {"task_id": 400}, context="client")
        self.assertEqual(caught.exception.error_code, "wrong_side")
        self.assertEqual([call[1] for call in self.processes.calls], ["session_info"])

    def test_una_lectura_que_contesta_el_otro_lado_cuenta_como_fallo(self):
        self.processes.only_side = "studio"
        with self.assertRaises(cli.ShotSyncCliError) as caught:
            cli.run_command("project.list", {}, context="client")
        self.assertEqual(caught.exception.error_code, "wrong_side")

    def test_anda_con_una_shotsync_que_no_dice_de_que_lado_contesta(self):
        self.processes.old_shotsync = True
        self.run_worker("PROJB")
        self.assertIn("task.set_status", [call[1] for call in self.processes.calls])

    def test_cambiar_de_lado_con_un_push_en_curso_no_escribe_en_el_otro(self):
        # El mismo proyecto puede estar en el estudio y en client.
        for project in ("PROJA", "PROJB"):
            worker = self.push.Worker("Corrections", message="nota", **clip(project))
            errors = []
            worker.signals.error.connect(errors.append)
            # Sin DBManager: en studio abriria la base real de la maquina.
            with mock.patch.object(self.push, "DBManager"):
                self.pc.set_mode("studio", backend="PipeSync")
                worker.run()
                self.pc.set_mode("client")
            self.assertIn("context changed during the operation", errors[0])
        # Preguntar la sesion no escribe nada.
        self.assertEqual({call[1] for call in self.processes.calls} - {"session_info"}, set())

    def test_nada_de_un_proyecto_ajeno_entra_a_shotsync(self):
        with pb.project_scope("PROJA"), self.assertRaises(cli.ShotSyncCliError) as caught:
            cli.run_command("note.create", {"task_id": 400}, context="client")
        self.assertEqual(caught.exception.error_code, "wrong_project")
        with pb.project_scope("PROJB"), self.assertRaises(cli.ShotSyncCliError):
            cli.upload_file("x.jpg", "attachment", context="studio")
        self.assertEqual(self.processes.calls, [])


def timeline_item(project, version=1):
    data = clip(project)
    info = types.SimpleNamespace(filename=lambda: data["file_path"])
    media = types.SimpleNamespace(fileinfos=lambda: [info])
    return types.SimpleNamespace(
        source=lambda: types.SimpleNamespace(mediaSource=lambda: media), name=lambda: project
    )


class Pull(TwoAppsTest):
    """Cada shot se compara contra la base de la app de su proyecto."""

    def run_pull(self, *projects):
        """(datos del Pull, avisos). La ventana no se abre."""
        import hiero.ui

        pull = load_with_loose_qt("pull_client", flows.REV_DIR / "LGA_NKS_Flow_Pull.py")
        track = types.SimpleNamespace(items=lambda: [timeline_item(name) for name in projects])
        project = object()
        sequence = types.SimpleNamespace(videoTracks=lambda: [track], project=lambda: project)
        seen, warnings = [], []
        with mock.patch.object(hiero.ui, "activeSequence", lambda: sequence, create=True), \
             mock.patch.object(hiero.core, "projects", lambda: [project], create=True), \
             mock.patch.object(pull, "show_warning", lambda _p, _t, text: warnings.append(text)), \
             mock.patch.object(pull, "validate_pull_preflight", lambda: (True, "", {})), \
             mock.patch.object(
                 pull, "_run_pull",
                 lambda force, data: seen.append((ctx.get_backend_mode(), data)) or (lambda: None),
             ):
            pull.FPT_Hiero()
        for _backend, data in seen:
            self.addCleanup(data.close)
        return seen, warnings

    def test_timeline_mezclado_lee_las_dos_bases(self):
        self.pc.add_shot(PIPESYNC, "PROJA_010_077", task_status="revleg")
        self.pc.add_shot(SHOTSYNC, "PROJB_010_077", task_status="revdir")
        seen, warnings = self.run_pull("PROJA", "PROJB")
        self.assertEqual(warnings, [])
        data = seen[0][1]
        for project, status in (("PROJA", "revleg"), ("PROJB", "revdir")):
            with mock.patch.object(type(data._first()), "find_shot", autospec=True) as find:
                data.find_shot(project, project + "_010_077")
            self.assertEqual(
                Path(find.call_args[0][0].db_path),
                self.pc.db_path(PIPESYNC if project == "PROJA" else SHOTSYNC),
            )
        self.assertEqual(data.unread_note(), "")
        self.assertEqual(
            {Path(path).parent for path in data.stats_db_paths()},
            {self.pc.db_path(app).parent for app in (PIPESYNC, SHOTSYNC)},
        )

    def test_lo_que_no_se_pudo_leer_se_dice(self):
        seen, warnings = self.run_pull("PROJA", "PROJZ")
        self.assertEqual(warnings, [])
        backend, data = seen[0]
        self.assertEqual(backend, PIPESYNC)
        for shot in ("PROJZ_010_010", "PROJZ_010_020", "PROJZ_010_010"):
            self.assertIsNone(data.find_shot("PROJZ", shot))
        self.assertTrue(data.is_unread("PROJZ"))
        self.assertFalse(data.is_unread("PROJA"))
        self.assertTrue(data.unread_note().startswith("2 shots not read: PROJZ is not in"))
        self.assertIn(
            "PROJA_010_099",
            data.missing_note([("PROJA", "PROJA_010_099"), ("PROJA", "PROJA_010_099")]),
        )

    def test_si_no_se_puede_leer_ninguno_se_avisa_y_no_corre(self):
        seen, warnings = self.run_pull("PROJZ")
        self.assertEqual(seen, [])
        self.assertIn("PROJZ is not in", warnings[0])

    def test_lee_la_base_de_la_app_del_timeline(self):
        for project, app in (("PROJA", PIPESYNC), ("PROJB", SHOTSYNC)):
            seen, warnings = self.run_pull(project)
            self.assertEqual(warnings, [])
            self.assertEqual(seen[0][0], app)
            self.assertEqual(Path(seen[0][1]._first().db_path), self.pc.db_path(app))

    def test_un_timeline_que_no_es_de_nadie_lo_dice(self):
        seen, warnings = self.run_pull("PROJZ")
        self.assertEqual(seen, [])
        self.assertIn("PROJZ is not in", warnings[0])


class PanelS3(TwoAppsTest):
    def load(self, name):
        return flows._load_module("client_" + name, flows.S3_DIR / (name + ".py"))

    def test_abrir_el_shot_usa_la_app_client_de_cada_proyecto(self):
        module = self.load("LGA_NKS_PipeSync_OpenPath")
        for project, app, exe in (
            ("PROJA", PIPESYNC, "PipeSync_Client.exe"), ("PROJB", SHOTSYNC, "ShotSync.exe"),
        ):
            with pb.project_scope(project):
                command = module.build_pipesync_cmd("N:/VFX-%s/010/x" % project)
            self.assertEqual(Path(command[0]), self.pc.folder(app) / exe)

    def test_abrir_el_shot_le_dice_el_lado_a_shotsync_en_el_argumento_y_en_la_variable(self):
        # Hasta la 1.11 la ventana de ShotSync sólo mira la variable; desde la 1.12, el argumento.
        # PipeSync no conoce el argumento.
        module = self.load("LGA_NKS_PipeSync_OpenPath")
        for project, side in (("PROJA", []), ("PROJB", ["--context", "client"])):
            shot = "N:/VFX-%s/010/%s_010_0010" % (project, project)
            clip = mock.MagicMock()
            clip.source().mediaSource().fileinfos.return_value = [
                mock.Mock(filename=lambda: shot + "/Comp/2_review/%s_010_0010_comp_v001.mov" % project)
            ]
            with self.subTest(project=project), \
                 mock.patch.object(module, "get_clip_to_process", return_value=clip), \
                 mock.patch("subprocess.Popen") as popen:
                module.main()
                self.assertEqual(popen.call_args[0][0][1:], ["--path", shot] + side)
                self.assertEqual(popen.call_args[1]["env"]["SHOTSYNC_CONTEXT"], "client")

    def test_abrir_el_shot_con_la_1_11_pide_la_1_12_y_no_lanza_nada(self):
        module = self.load("LGA_NKS_PipeSync_OpenPath")
        clip = mock.MagicMock()
        clip.source().mediaSource().fileinfos.return_value = [
            mock.Mock(filename=lambda: "N:/VFX-PROJB/010/PROJB_010_0010/Comp/2_review/x_v001.mov")
        ]
        with ClientPC() as pc:
            pc.install_studio_shotsync("1.11")
            with mock.patch.object(module, "get_clip_to_process", return_value=clip), \
                 mock.patch.object(module, "show_warning") as warning, \
                 mock.patch("subprocess.Popen") as popen:
                module.main()
        popen.assert_not_called()
        self.assertEqual(
            warning.call_args[0][2], "PROJB needs ShotSync. Client projects in ShotSync need ShotSync 1.12."
        )

    def test_triple_check_compara_cada_proyecto_con_su_servidor(self):
        module = self.load("LGA_NKS_Flow_TripleCheck")
        seen = []

        class Worker(module.TripleCheckWorker):
            def __init__(self, entries):
                self.entries = entries

            def _run(self, entries):
                seen.append((ctx.get_backend_mode(), [entry["project"] for entry in entries]))
                return {"rows": list(entries), "notes": [], "seconds": 0}

        entries = [{"project": name} for name in ("PROJA", "PROJB", "PROJA", "PROJZ")]
        result = Worker(entries)._run_by_app()
        self.assertEqual(
            sorted(seen), [("pipesync", ["PROJA", "PROJA"]), ("shotsync", ["PROJB"])]
        )
        self.assertEqual(len(result["rows"]), 3)
        self.assertIn("PROJZ", result["notes"][0])
        with self.assertRaises(RuntimeError):
            Worker([{"project": "PROJZ"}])._run_by_app()

    def test_crear_un_shot_donde_no_se_puede_lo_dice_antes_de_pedir_los_datos(self):
        module = self.load("LGA_NKS_Flow_CreateShot")
        said, opened = [], []
        with mock.patch.object(module, "handle_shot_existence_error", said.append), \
             mock.patch.object(
                 module, "show_shot_config_dialog", lambda clips, *_a: opened.append(clips)
             ):
            for project in ("PROJB", "PROJA"):
                info = {"project": project, "project_backend": pb.resolve_project_backend(project)}
                module.handle_shot_existence_result([], [info], "010", "client")
        self.assertEqual([clips[0]["project"] for clips in opened], ["PROJA"])
        self.assertEqual(len(said), 1)
        self.assertIn("BID import in ShotSync", said[0])

    def test_modificar_apaga_lo_que_no_se_puede_y_no_pide_tasks_nuevas(self):
        module = self.load("LGA_NKS_Flow_CreateShot")

        class Control:
            enabled, checked, text, visible = True, True, "", False

            def setEnabled(self, value):
                self.enabled = value

            def setChecked(self, value):
                self.checked = value

            def setText(self, value):
                self.text = value

            def show(self):
                self.visible = True

        def dialog_for(project):
            dialog = types.SimpleNamespace(
                shot_status_combo=Control(), description_text=Control(), locked_note=Control(),
                task_widgets={"Comp": {"enabled": Control()}, "Roto": {"enabled": Control()}},
                existing_tasks={"Comp": {}},
            )
            module.ShotConfigDialog.disable_not_allowed(
                dialog, pb.resolve_project_backend(project)
            )
            return dialog

        locked = dialog_for("PROJB")
        self.assertFalse(locked.shot_status_combo.enabled or locked.description_text.enabled)
        self.assertTrue(locked.locked_note.visible and locked.locked_note.text)
        self.assertTrue(locked.task_widgets["Comp"]["enabled"].checked)
        self.assertFalse(locked.task_widgets["Roto"]["enabled"].checked)
        free = dialog_for("PROJA")
        self.assertTrue(free.shot_status_combo.enabled and not free.locked_note.visible)

    def test_un_reviewer_que_el_usuario_no_ve_sale_apagado_con_el_motivo(self):
        # En client el servidor no le muestra a un editor quien es el owner.
        module = self.load("LGA_NKS_Flow_CreateShot")
        said = {}

        class Box:
            def __init__(self, label):
                self.label, self.enabled, self.checked = label, True, True

            def text(self):
                return self.label

            def setEnabled(self, value):
                self.enabled = value

            def setChecked(self, value):
                self.checked = value

        boxes = {"a": Box("Ana"), "b": Box("Bruno")}
        dialog = types.SimpleNamespace(task_widgets={"Comp": {"reviewer_checkboxes": boxes}})
        with mock.patch.object(
            module, "set_custom_tooltip", lambda w, text: said.update({w.label: text})
        ):
            module.ShotConfigDialog.disable_missing_reviewers(dialog, None)
            self.assertTrue(boxes["a"].enabled and boxes["b"].enabled)
            module.ShotConfigDialog.disable_missing_reviewers(dialog, ["a"])
        self.assertFalse(boxes["a"].enabled or boxes["a"].checked)
        self.assertTrue(boxes["b"].enabled and boxes["b"].checked)
        self.assertEqual(list(said), ["Ana"])
        self.assertIn("Ana", said["Ana"])

    def test_modificar_reconoce_la_task_aunque_este_en_minusculas(self):
        # Sin esto Modify Shot la daba por inexistente y creaba otra "Comp" al lado.
        module = self.load("LGA_NKS_Flow_ModifyShot")
        tasks = [{"id": 1, "content": "comp"}, {"id": 2, "content": "Precomp"}]
        self.assertEqual(
            {name: task["id"] for name, task in module.tasks_by_name(tasks).items()},
            {"Comp": 1, "Precomp": 2},
        )
        both = [{"id": 1, "content": "Comp"}, {"id": 2, "content": "comp"}]
        self.assertEqual(module.tasks_by_name(both)["Comp"]["id"], 1)

    def test_los_reviewers_que_el_dialogo_no_ofrece_se_conservan(self):
        import LGA_NKS_Flow_S3_Panel_py.LGA_NKS_ShotSync_Shots as shots

        manager = shots.ShotSyncShotManager(context_mode="client")
        manager._inspect_cache[10] = {
            "tasks": [{"id": 400}],
            "task_people": [
                {"task_id": 400, "person_id": 7, "relation": "reviewer"},
                {"task_id": 400, "person_id": 9, "relation": "reviewer"},
            ],
        }
        sent = []
        with mock.patch.object(
            manager, "_resolve_reviewer_ids",
            lambda _pid, config: [7] if (config or {}).get("Lega") else [],
        ), mock.patch.object(
            shots, "sp_run_command", lambda action, payload, **_kw: sent.append((action, payload))
        ):
            manager.update_task_reviewers(400, {"Lega": False})
        self.assertEqual(sent[0][1]["reviewer_ids"], [9])

    def test_un_reviewer_que_no_esta_en_el_proyecto_se_avisa_y_no_se_escribe(self):
        import LGA_NKS_Flow_S3_Panel_py.LGA_NKS_ShotSync_Shots as shots

        manager = shots.ShotSyncShotManager(context_mode="client")
        manager._inspect_cache[10] = {
            "tasks": [{"id": 400}],
            "task_people": [{"task_id": 400, "person_id": 9, "relation": "reviewer"}],
            "people": [{"id": 9, "name": "Otra Persona"}],
        }
        key = shots.REVIEWERS[0]["key"]
        self.assertEqual(manager.missing_reviewer_keys(10, [key]), [key])
        sent = []

        def run(action, payload, **_kw):
            sent.append(action)
            return mock.Mock(data={"id": 500})

        with mock.patch.object(shots, "sp_run_command", run):
            self.assertFalse(manager.update_task_reviewers(400, {key: True}))
            self.assertEqual(sent, [])
            self.assertIn(shots.REVIEWERS[0]["label"], manager.last_error)
            created = manager.create_task_for_shot(
                10, 1, "Comp", {"reviewers": {key: True}}, ""
            )
        self.assertEqual(sent, ["task.create"])
        self.assertIn(shots.REVIEWERS[0]["label"], created["_reviewers_error"])


class ShotInfo(unittest.TestCase):
    def test_las_dos_apps_muestran_la_misma_hora_para_la_misma_nota(self):
        # PipeSync guarda la hora local con su diferencia y ShotSync la guarda en UTC.
        info = load_with_loose_qt("info_client", flows.REV_DIR / "LGA_NKS_Flow_Shot_info.py")
        local = datetime.datetime(2026, 12, 1, 22, 47, 4).astimezone()
        utc = local.astimezone(datetime.timezone.utc)
        shown = [
            info._format_friendly_date(info._parse_pipesync_datetime(text), include_time=True)
            for text in (local.isoformat(sep=" "), utc.strftime("%Y-%m-%dT%H:%M:%SZ"))
        ]
        self.assertEqual(shown[0], shown[1])
        self.assertTrue(shown[0].endswith("22:47"), shown[0])

        from LGA_NKS_Shared.LGA_NKS_TaskAssignmentHistory import _parse_flow_date

        self.assertEqual(
            _parse_flow_date(utc.strftime("%Y-%m-%dT%H:%M:%SZ")), local.replace(tzinfo=None)
        )


class ShotInfoPorClip(TwoAppsTest):
    def test_la_base_sale_del_clip_y_no_del_timeline(self):
        info = load_with_loose_qt("info_mixed", flows.REV_DIR / "LGA_NKS_Flow_Shot_info.py")
        ops = info.HieroOperations()
        self.addCleanup(ops.close)
        seen = []

        def process(clips, task):
            seen.append((ctx.get_backend_mode(), Path(ops.sg_manager.db_path)))
            return ["algo"]

        with mock.patch.object(ops, "process_clips", process):
            for project, app in (("PROJA", PIPESYNC), ("PROJB", SHOTSYNC), ("PROJA", PIPESYNC)):
                item = timeline_item(project)
                with mock.patch.object(ops, "find_clips", lambda _task, item=item: ([item], "comp")):
                    self.assertEqual(ops.load(), (["algo"], ""))
                self.assertEqual(seen[-1], (app, self.pc.db_path(app)))
            with mock.patch.object(ops, "find_clips", lambda _task: ([timeline_item("PROJZ")], "comp")):
                results, reason = ops.load()
            self.assertEqual(results, [])
            self.assertIn("PROJZ is not in", reason)
        self.assertEqual(len(seen), 3)


class ImportShot(TwoAppsTest):
    def test_la_ultima_version_de_cg_sale_de_la_base_del_proyecto(self):
        module = load_with_loose_qt(
            "import_client", flows.REPO_ROOT / "LGA_NKS_Edit_Panel_py" / "LGA_import_shots.py"
        )
        # Cada app guarda la fecha a su manera.
        for app, shot, stamp in (
            (PIPESYNC, "PROJA_010_030", "2026-12-0%d 10:00:00-03:00"),
            (SHOTSYNC, "PROJB_010_030", "2026-12-0%dT13:00:00Z"),
        ):
            self.pc.add_shot(app, shot, task="CG", versions=[
                (13, shot + "_animation_v013", stamp % 1),
                (4, shot + "_lighting_v004", stamp % 2),
            ])
            root = "N:/VFX-%s/010/%s" % (shot.split("_")[0], shot)
            self.assertEqual(module._ultima_version_cg_del_shot(root), shot + "_lighting_v004")


if __name__ == "__main__":
    unittest.main()
