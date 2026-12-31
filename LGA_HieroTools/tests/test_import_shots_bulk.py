"""
Bulk Import: el estado de cada shot no depende de sus widgets.

Lo que tiene que seguir siendo cierto:
  - lo que se ve y lo que se importa es igual que en la v1.57, con ninguna, una
    o todas las pestañas abiertas, con cambios a mano y con el timeline cambiado
    por otra ventana o por un undo;
  - la tabla de un shot se arma al abrir su pestaña, antes de mostrarla, y una
    sola vez; Import y Preview no arman ninguna;
  - el import de un solo shot tampoco cambia.

Sin Nuke: ver fake_import_shots.py. import_shots_v157.json es lo que dio la
v1.57: los tracks y lo importado, completos; lo que se ve, como huella. Para ver
que cambio, LGA_IMPORT_REFERENCE=<LGA_import_shots.py de la v1.57>.
"""

import hashlib
import json
import os
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fake_import_shots as fake_nks  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "import_shots_v157.json"
REFERENCE = os.environ.get("LGA_IMPORT_REFERENCE")


def plain(value):
    return json.loads(json.dumps(value))


def summary(steps):
    """Los tres ultimos (carteles, import, tracks) enteros; el resto, huellas."""
    return [
        {part: hashlib.sha256(json.dumps(seen, sort_keys=True).encode()).hexdigest()[:16]
         for part, seen in step.items()} for step in plain(steps[:-3])
    ] + plain(steps[-3:])


def load_golden():
    """Los pasos estan una sola vez; cada caso es la lista de los suyos."""
    data = json.loads(GOLDEN.read_text(encoding="utf-8"))
    return {kind: {name: [data["steps"][i] for i in steps] for name, steps in cases.items()}
            for kind, cases in data["cases"].items()}


def results(path=fake_nks.IMPORT_PATH):
    return {"bulk": fake_nks.run_scenarios(path), "single": fake_nks.run_singles(path)}


class SameAsBeforeTest(unittest.TestCase):
    maxDiff = 4000

    @classmethod
    def setUpClass(cls):
        cls.now = results()

    def test_igual_que_v157(self):
        golden = load_golden()
        for kind, cases in self.now.items():
            self.assertEqual(set(cases), set(golden[kind]))
            for name, steps in cases.items():
                with self.subTest(kind=kind, case=name):
                    self.assertEqual(summary(steps), golden[kind][name])

    @unittest.skipUnless(REFERENCE, "sin LGA_IMPORT_REFERENCE")
    def test_igual_que_la_referencia_en_detalle(self):
        before = results(REFERENCE)
        for kind, cases in self.now.items():
            for name, steps in cases.items():
                with self.subTest(kind=kind, case=name):
                    self.assertEqual(plain(steps), plain(before[kind][name]))

    def test_abrir_pestanas_no_cambia_el_import(self):
        bulk = self.now["bulk"]
        expected = bulk["ninguna"]
        self.assertTrue([x for x in expected[-2] if x[0] == "place"])
        for name in ("una", "todas", "preview"):
            self.assertEqual(bulk[name][-3:], expected[-3:], name)
            for step in bulk[name][:-3]:
                self.assertEqual(step["panels"], expected[0]["panels"], name)
                self.assertEqual(step["buttons"], expected[0]["buttons"], name)


class LazyPanelsTest(unittest.TestCase):
    PREVIEW_TABLE = 1

    def setUp(self):
        self.fake = fake_nks.Fake()
        self.dlg = self.fake.open_bulk(fake_nks.make_shots())

    def _tables(self):
        return sum(1 for kind, _data in self.fake.events if kind == "table") - self.PREVIEW_TABLE

    def _pages(self):
        return [data for kind, data in self.fake.events if kind == "page"]

    def test_al_abrir_hay_una_sola_tabla(self):
        self.assertEqual(self._tables(), 1)
        self.assertEqual([p._built for p in self.dlg.panels], [True] + [False] * 5)
        self.assertEqual(self.dlg.import_button.text(), "Import All (4 shots)")

    def test_preview_e_import_no_arman_tablas(self):
        self.dlg._tab_bar.setCurrentIndex(fake_nks.LAST)
        self.dlg._do_bulk_import()
        self.assertEqual(self._tables(), 1)
        self.assertTrue([x for x in self.fake.imported if x[0] == "place"])

    def test_se_arma_antes_de_mostrar_y_una_vez(self):
        for index in (1, 2, 1, fake_nks.LAST, 2):
            self.dlg._tab_bar.setCurrentIndex(index)
        self.assertEqual(self._pages(), [(i, True) for i in (0, 1, 2, 1, fake_nks.LAST, 2)])
        self.assertEqual(self._tables(), 3)
        self.dlg.panels[1].ensure_built()
        self.assertEqual(self._tables(), 3)

    def test_la_tabla_nueva_lleva_la_fuente_del_pack(self):
        self.dlg._tab_bar.setCurrentIndex(3)
        table = max(i for i, (kind, _d) in enumerate(self.fake.events) if kind == "table")
        self.assertIn(("font", self.dlg.panels[3]), self.fake.events[table:])

    def test_si_un_shot_no_se_puede_armar_se_avisa(self):
        def broken():
            raise ValueError("dato raro")
        self.dlg.panels[2]._build_media_table = broken
        self.dlg._tab_bar.setCurrentIndex(2)
        self.assertEqual(self.dlg._tab_bar.currentIndex(), 0)
        self.assertEqual(self.dlg._tab_widget.currentIndex(), 0)
        self.assertEqual([m[0] for m in self.fake.messages], ["error"])
        self.assertIn("dato raro", self.fake.messages[0][2])


class TrackComboSizeTest(unittest.TestCase):
    """
    El combo de Track ocupa su celda, pase lo que pase con el timer del combo, y
    la columna sigue al nombre mas largo. El fake copia lo que hace Qt; el pixel
    real se mira en Nuke.
    """

    def setUp(self):
        self.fake = fake_nks.Fake()
        self.shots = fake_nks.make_shots()

    def _check_cell(self, panel):
        self.assertTrue(panel._track_combos)
        for cell in (fake_nks.Size(108, 30), fake_nks.Size(300, 30)):
            for combo in panel._track_combos.values():
                for order in ((combo.fake_adjust_timer, None), (None, combo.fake_adjust_timer)):
                    for step in order:
                        step() if step else combo.fake_table_layout(cell)
                    self.assertEqual(combo.fake_size, cell)

    def test_ocupa_la_celda(self):
        dlg = self.fake.open_bulk(self.shots)
        for index, panel in enumerate(dlg.panels):
            dlg._tab_bar.setCurrentIndex(index)
            if panel._track_combos:
                self._check_cell(panel)
        self._check_cell(self.fake.open_single(self.shots[0]))

    def _check_column(self, panel, change):
        name = "un_track_de_nombre_bien_largo"
        self.fake.seq.tracks.append(fake_nks.Track(name))
        change()
        self.assertGreaterEqual(panel._media_table.fake_widths[8], 7 * len(name))

    def test_la_columna_sigue_a_las_opciones(self):
        dlg = self.fake.open_bulk(self.shots)

        def go_and_back():
            dlg._tab_bar.setCurrentIndex(1)
            dlg._tab_bar.setCurrentIndex(0)
        self._check_column(dlg.panels[0], go_and_back)

    def test_la_columna_sigue_a_las_opciones_en_un_shot(self):
        dlg = self.fake.open_single(self.shots[0])
        self._check_column(dlg, dlg._refresh_track_combo_options)


class BrokenShotTest(unittest.TestCase):
    def setUp(self):
        self.fake = fake_nks.Fake()
        self.dlg = self.fake.open_bulk(fake_nks.make_shots())

    def _placed(self):
        return {x[1] for x in self.fake.imported if x[0] == "place"}

    def _run(self, **kwargs):
        self.dlg._do_bulk_import(**kwargs)
        self.fake.pump()
        errors = [text for kind, _title, text in self.fake.messages if kind == "error"]
        self.assertEqual(len(errors), 1)
        self.assertNotIn("info", [m[0] for m in self.fake.messages])
        self.assertTrue(self.dlg.fake_accepted)
        self.assertTrue(self.dlg.import_button.isEnabled())
        return errors[0]

    def test_un_shot_que_falla_se_avisa(self):
        def broken():
            raise ValueError("largo raro")
        order = [p for p in self.dlg.panels if p.has_timeline_items()]
        names = sorted(p.shot_name for p in order)
        next(p for p in order if p.shot_name == names[1]).master_duration = broken
        text = self._run(launch_create_v000=True)
        self.assertIn("%s could not be imported: largo raro" % names[1], text)
        self.assertIn("Imported: %s\n" % names[0], text)
        self.assertIn("Not imported: %s" % ", ".join(names[2:]), text)
        self.assertEqual(self._placed(), {names[0]})
        # Create v000 se abre solo con lo que entro completo.
        self.assertEqual([x[1] for x in self.fake.imported if x[0] == "create_v000"], [[names[0]]])

    def test_corte_con_clips_ya_puestos(self):
        timeline = self.fake.ns["timeline_mod"]
        place, calls = timeline.place_clip_in_timeline, []

        def fails_second(*args, **kwargs):
            calls.append(args)
            if len(calls) == 2:
                raise RuntimeError("se corto")
            return place(*args, **kwargs)
        timeline.place_clip_in_timeline = fails_second
        text = self._run()
        self.assertIn("already placed on the timeline: 1", text)
        self.assertIn("Imported: none", text)

    def test_falla_fuera_de_los_shots(self):
        def broken(_seq):
            raise RuntimeError("burnin")
        self.fake.ns["timeline_mod"].stretch_burnin = broken
        text = self._run()
        self.assertIn("The import did not finish: burnin", text)
        self.assertNotIn("Not imported", text)

    def test_reintentar_un_shot_que_fallo_a_la_mitad(self):
        panel = self.dlg.panels[2]
        for name in ("_build_media_table", "apply_ui_font"):
            with self.subTest(name):
                self.setUp()
                panel, ns = self.dlg.panels[2], self.fake.ns
                font = ns["apply_ui_font"]
                if name == "apply_ui_font":
                    ns["apply_ui_font"] = lambda _w: 1 / 0
                else:
                    panel._build_media_table = lambda: 1 / 0
                self.dlg._tab_bar.setCurrentIndex(2)
                self.assertFalse(panel._built)
                self.assertEqual((panel._track_combos, panel._checkboxes), ({}, {}))
                ns["apply_ui_font"] = font
                panel.__dict__.pop("_build_media_table", None)
                self.dlg._tab_bar.setCurrentIndex(2)
                self.assertEqual(self.dlg._tab_widget.currentIndex(), 2)
                shown = [w for w, _stretch in panel.fake_layout.fake_children]
                self.assertIn(panel._media_table, shown)

    def test_el_timeline_no_se_puede_leer_al_cambiar_de_pestana(self):
        def broken():
            raise RuntimeError("proyecto cerrado")
        self.fake.seq.videoTracks = broken
        for index in (2, fake_nks.LAST):
            self.dlg._tab_bar.setCurrentIndex(index)
            self.assertEqual(self.dlg._tab_bar.currentIndex(), 0)
            self.assertEqual(self.dlg._tab_widget.currentIndex(), 0)
        self.assertEqual([m[0] for m in self.fake.messages], ["error", "error"])
        del self.fake.seq.videoTracks
        self.dlg._tab_bar.setCurrentIndex(2)
        self.assertEqual(self.dlg._tab_widget.currentIndex(), 2)


class PreviewTest(unittest.TestCase):
    def setUp(self):
        self.fake = fake_nks.Fake()
        self.dlg = self.fake.open_bulk(fake_nks.make_shots())
        self.table = self.dlg.preview_table
        self._open()

    def _open(self):
        self.dlg._tab_bar.setCurrentIndex(0)
        self.dlg._tab_bar.setCurrentIndex(fake_nks.LAST)
        return self.fake.look(self.dlg)["visible"]

    def _builds(self):
        return sum(1 for kind, table in self.fake.events
                   if kind == "clear" and table is self.table)

    def test_una_celda_vacia_no_lleva_widget(self):
        self.assertTrue(self.table.fake_cells)
        self.assertEqual(
            [c for c, w in self.table.fake_cells.items() if self.fake.is_blank(w)], [])

    def test_no_se_rearma_si_nada_cambio(self):
        before = dict(self.table.fake_cells)
        self.assertEqual(self._builds(), 1)
        self._open()
        self.assertEqual(self._builds(), 1)
        self.assertEqual(self.table.fake_cells, before)

    def test_se_rearma_con_cada_cosa_que_cambia(self):
        panel, seq = self.dlg.panels[0], self.fake.seq
        clip = next(c for t in seq.tracks for c in t.clips)

        def track():
            combo = panel._track_combos[max(panel._track_combos)]
            combo.setCurrentIndex((combo.fake_index + 1) % len(combo.fake_items))

        def move():
            clip.fake[1:3] = [clip.fake[1] - 7, clip.fake[2] - 3]

        changes = {
            "tilde": lambda: panel._clear_selection(),
            "tilde de vuelta": lambda: panel._select_all(),
            "track": track,
            "un clip se movio": move,
            "un clip cambio de version": lambda: setattr(
                clip, "source", lambda: types.SimpleNamespace(name=lambda: "otra_v002")),
            "otra ventana importo": lambda: seq.tracks[0].clips.append(
                fake_nks.Clip("PROJA_010_015", 5000, 5050, seq.tracks[0])),
            "otro stack": lambda: seq.set_names(fake_nks.NEW_STACK),
            "undo": lambda: seq.set_names(fake_nks.START),
            "largo de un item": lambda: panel.input_items[1].update(
                frames=33, frame_count=33, duration=33, last_frame=1033),
            "nombre de un item": lambda: panel.input_items[1].update(name="PROJA_010_010_otro"),
        }
        for name, change in changes.items():
            with self.subTest(name):
                builds = self._builds()
                self.dlg._tab_bar.setCurrentIndex(0)
                change()
                self.fake.pump()
                seen = self._open()
                self.assertEqual(self._builds(), builds + 1)
                self.dlg._preview_key = None  # como si se abriera por primera vez
                self.assertEqual(seen, self._open())

    def test_si_falla_a_la_mitad_se_vuelve_a_armar(self):
        ns = self.fake.ns
        font, ns["apply_ui_font"] = ns["apply_ui_font"], lambda _w: 1 / 0
        self.dlg.panels[0]._clear_selection()
        with self.assertRaises(ZeroDivisionError):
            self._open()
        ns["apply_ui_font"] = font
        builds = self._builds()
        self._open()
        self.assertEqual(self._builds(), builds + 1)


class StateTest(unittest.TestCase):
    def setUp(self):
        self.fake = fake_nks.Fake()
        self.dlg = self.fake.open_bulk(fake_nks.make_shots())

    def test_clave_que_no_se_ofrece_queda_sin_track(self):
        panel = self.dlg.panels[0]
        row = list(panel._track_keys)[-1]
        self.assertIsNotNone(panel._get_track_for_row(row))
        panel._set_track_keys({**panel._track_keys, row: "raro||new"})
        self.assertIsNone(panel._get_track_for_row(row))
        self.assertIn(row, panel._split_checked_rows()[2])

    def test_un_error_en_el_largo_del_shot_se_ve(self):
        # Antes un except devolvia el largo por defecto, creible y equivocado.
        panel = self.dlg.panels[0]
        del panel._checked
        with self.assertRaises(AttributeError):
            panel.master_duration()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--golden"]:
        found = results(sys.argv[2])
        GOLDEN.write_text(json.dumps(
            {kind: {name: summary(steps) for name, steps in cases.items()}
             for kind, cases in found.items()}, ensure_ascii=False, indent=0) + "\n",
            encoding="utf-8", newline="\n")
    else:
        unittest.main()
