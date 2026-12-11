"""Pruebas de los markers de keyshot del Flow Pull (sin host)."""

import importlib.util
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest

FOLDER = Path(__file__).resolve().parents[1] / "LGA_NKS_Shared"
spec = importlib.util.spec_from_file_location("LGA_NKS_KeyshotMarkers",
                                              FOLDER / "LGA_NKS_KeyshotMarkers.py")
ks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ks)


class _Meta:
    def __init__(self, keys):
        self._keys = set(keys)

    def hasKey(self, key):
        return key in self._keys


class _Tag:
    def __init__(self, icon, keys=()):
        self._icon = icon
        self._meta = _Meta(keys)

    def icon(self):
        return self._icon

    def metadata(self):
        return self._meta


class KeyshotMarkersTest(unittest.TestCase):

    def test_rangos_que_se_tocan_se_unen(self):
        self.assertEqual(ks.merge_ranges([(10, 20), (21, 30), (5, 12)]), [(5, 30)])
        self.assertEqual(ks.merge_ranges([(100, 120), (10, 20)]), [(10, 20), (100, 120)])

    def test_solo_keyshots_y_sin_importar_mayusculas(self):
        shot_ranges = {
            ("PROJA", "PROJA_010_0100"): [(0, 0, 10), (0, 0, 12)],
            ("PROJA", "PROJA_010_0200"): [(0, 13, 20)],
            ("PROJB", "PROJA_010_0100"): [(0, 30, 40)],
        }
        keyshots = {("proja", "proja_010_0100")}
        self.assertEqual(ks.keyshot_ranges(shot_ranges, keyshots), {"PROJA_010_0100": [(0, 12)]})

    def test_plate_reusado_bajo_otro_shot_no_suma_marker(self):
        # 0100: comp en 0-99 y su bPlate reusado bajo el 0200 en 112-150.
        shot_ranges = {("PROJA", "PROJA_010_0100"): [(0, 0, 99), (2, 0, 99), (2, 112, 150)]}
        keyshots = {("proja", "proja_010_0100")}
        self.assertEqual(ks.keyshot_ranges(shot_ranges, keyshots), {"PROJA_010_0100": [(0, 99)]})
        # Sin clip de task, el plate es lo unico que hay y se usa.
        solo_plate = {("PROJA", "PROJA_010_0100"): [(2, 0, 99)]}
        self.assertEqual(ks.keyshot_ranges(solo_plate, keyshots), {"PROJA_010_0100": [(0, 99)]})

    def test_rango_de_track(self):
        tasks = ["_comp_", "_compRev_"]
        self.assertEqual(ks.track_rank("_comp_", "x/PROJA_010_0100_comp_v001.%04d.exr", tasks), 0)
        self.assertEqual(ks.track_rank("EditRef", "x/PROJA_010_0100.mov", tasks), 1)
        self.assertEqual(ks.track_rank("ref", "x/PROJA_010_0100_EditRef_v001.mov", tasks), 1)
        self.assertEqual(ks.track_rank("bPlate", "x/PROJA_010_0100_bPlate_v001.%04d.exr", tasks), 2)

    def test_marker_en_el_centro(self):
        self.assertEqual(ks.marker_frame(100, 140), 120)
        self.assertEqual(ks.marker_frame(100, 101), 100)

    def test_que_markers_se_borran(self):
        self.assertTrue(ks.is_removable_red_marker(_Tag("icons:TagRed.png")))
        self.assertTrue(ks.is_removable_red_marker(_Tag("icons:Tag.png", [ks.KEYSHOT_META_KEY])))
        # Los rojos de Shot Marks (shot que ya no esta en la planilla) son de otra herramienta.
        self.assertFalse(ks.is_removable_red_marker(_Tag("icons:TagRed.png", [ks.SHOTMARKS_META_KEY])))
        self.assertFalse(ks.is_removable_red_marker(_Tag("icons:TagGreen.png")))

    def test_plan_sin_cambios_no_toca_nada(self):
        existing = [("t1", "A Keyshot", 10, True), ("t2", "B Keyshot", 20, True)]
        quitar, poner = ks.plan_marker_changes(existing, [("A Keyshot", 10), ("B Keyshot", 20)])
        self.assertEqual((quitar, poner), ([], []))

    def test_plan_mueve_saca_y_pone_solo_la_diferencia(self):
        existing = [
            ("t1", "A Keyshot", 10, True),   # sigue igual
            ("t2", "B Keyshot", 20, True),   # se movio a 25
            ("t3", "C Keyshot", 30, True),   # dejo de ser keyshot
            ("t4", "Rojo ajeno", 40, False),  # rojo sin metadata: se saca
            ("t5", "A Keyshot", 10, True),   # duplicado: se saca
        ]
        quitar, poner = ks.plan_marker_changes(
            existing, [("A Keyshot", 10), ("B Keyshot", 25), ("D Keyshot", 50)]
        )
        self.assertEqual(sorted(quitar), ["t2", "t3", "t4", "t5"])
        self.assertEqual(poner, [("B Keyshot", 25), ("D Keyshot", 50)])

    def test_lee_keyshots_de_la_stats_db(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "pipesync_stats.db")
            conn = sqlite3.connect(path)
            conn.executescript(
                """
                CREATE TABLE projects (id INTEGER PRIMARY KEY, project_name TEXT);
                CREATE TABLE shots (id INTEGER PRIMARY KEY, project_id INTEGER, code TEXT);
                CREATE TABLE tasks (id INTEGER PRIMARY KEY, shot_id INTEGER, keyshot INTEGER);
                INSERT INTO projects VALUES (1, 'PROJA');
                INSERT INTO shots VALUES (1, 1, 'PROJA_010_0100'), (2, 1, 'PROJA_010_0200');
                INSERT INTO tasks VALUES (1, 1, 0), (2, 1, 1), (3, 2, 0);
                """
            )
            conn.commit()
            conn.close()
            self.assertEqual(ks.load_keyshot_shots(path), {("proja", "proja_010_0100")})
        self.assertIsNone(ks.load_keyshot_shots(os.path.join(tmp, "no_existe.db")))


if __name__ == "__main__":
    unittest.main()
