"""Pruebas del nucleo de Shot Marks: lectura de planillas, columnas y plan."""

import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile

SCRIPT = (Path(__file__).resolve().parents[1] / "LGA_NKS_Review_Panel_py"
          / "LGA_NKS_ShotMarks_Sheet.py")
spec = importlib.util.spec_from_file_location("shotmarks_sheet", SCRIPT)
sheet = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sheet)

FPS = 24
START = sheet.parse_timecode("00:59:50:00", FPS)

# Planilla ficticia con la forma real: resumen arriba, encabezado en la fila 4,
# EP como float, REC TC y ST TC (camara) juntos, OUT exclusivo y un Omit.
ROWS = [
    ["", "", "Episodio", "Cant shots"],
    ["", "", 101.0, 3],
    [],
    ["EP", "SHOTNAME", "ST IN", "REC TC IN", "REC TC OUT", "BRIEF", "STATUS"],
    [101.0, "PROJA_1001_0100", "17:13:51:21", "01:00:07:09", "01:00:21:11", "Steam", "WIP"],
    [101.0, "PROJA_1001_0150", "17:15:03:17", "01:00:21:11", "01:00:33:04", "Steam", ""],
    [101.0, "PROJA_1003_0100", "", "", "", "Out of cut", "Omit"],
    [102.0, "PROJA_2005_0100", "17:53:57:07", "01:01:19:23", "01:01:25:06", "", ""],
    [101.0, "PROJA_1005_0100", "", "01:04:00:00", "01:04:00:00", "No length", ""],
]


def _col(index):
    return sheet.column_letters(index)


def write_xlsx(path, sheets):
    """xlsx minimo con sharedStrings, numeros e inlineStr."""
    strings = []

    def sid(text):
        if text not in strings:
            strings.append(text)
        return strings.index(text)

    sheet_xml = []
    for rows in sheets.values():
        out = ['<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>']
        for r, row in enumerate(rows, start=1):
            if not row:
                continue
            out.append('<row r="%d">' % r)
            for c, value in enumerate(row):
                ref = "%s%d" % (_col(c), r)
                if value == "":
                    continue
                if isinstance(value, (int, float)):
                    out.append('<c r="%s"><v>%s</v></c>' % (ref, value))
                elif value.startswith("inline:"):
                    out.append('<c r="%s" t="inlineStr"><is><t>%s</t></is></c>' % (ref, value[7:]))
                else:
                    out.append('<c r="%s" t="s"><v>%d</v></c>' % (ref, sid(value)))
            out.append("</row>")
        out.append("</sheetData></worksheet>")
        sheet_xml.append("".join(out))

    names = list(sheets)
    workbook = ('<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
                + "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (n, i + 1, i + 1)
                          for i, n in enumerate(names))
                + "</sheets></workbook>")
    rels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join('<Relationship Id="rId%d" Target="worksheets/sheet%d.xml"/>' % (i + 1, i + 1)
                      for i in range(len(names)))
            + "</Relationships>")
    shared = ('<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              + "".join("<si><t>%s</t></si>" % s for s in strings) + "</sst>")
    with zipfile.ZipFile(str(path), "w") as archive:
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", rels)
        for i, xml in enumerate(sheet_xml):
            archive.writestr("xl/worksheets/sheet%d.xml" % (i + 1), xml)
        archive.writestr("xl/sharedStrings.xml", shared)


class ShotMarksSheetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.xlsx = self.root / "PROJA_breakdown.xlsx"
        edl = [["Reel", "Name", "Timecode In", "Timecode Out", "TCN"],
               ["A001", "clip", "01:00:07:09", "01:00:21:11", "PROJA_1001_0100"]]
        write_xlsx(self.xlsx, {"Notes": [["inline:just notes"]], "EDL": edl, "BREAKDOWN": ROWS})

    def tearDown(self):
        self.temp.cleanup()

    def _plan(self, **kwargs):
        table = sheet.load_table(self.xlsx, "BREAKDOWN")
        columns = sheet.detect_columns(table.headers)
        return table, columns, sheet.build_plan(table, columns, FPS, START, 60000, **kwargs)

    def test_lists_and_suggests_breakdown_sheet_over_edl(self):
        self.assertEqual(sheet.list_sheets(self.xlsx), ["Notes", "EDL", "BREAKDOWN"])
        self.assertEqual(sheet.suggest_sheet(self.xlsx), "BREAKDOWN")

    def test_header_row_and_rec_columns_win_over_camera_tc(self):
        table, columns, _plan = self._plan()
        self.assertEqual(table.header_row, 4)
        self.assertEqual(table.headers[columns["tc_in"]], "REC TC IN")
        self.assertEqual(table.headers[columns["tc_out"]], "REC TC OUT")
        self.assertEqual(table.headers[columns["shot"]], "SHOTNAME")
        self.assertEqual(table.headers[columns["note"]], "BRIEF")
        self.assertEqual(sheet.episode_values(table, columns["episode"]), ["101", "102"])

    def test_out_is_exclusive_and_maps_against_reference_start(self):
        _table, _columns, plan = self._plan(episode="101")
        first, second = plan.marks[0], plan.marks[1]
        # 01:00:21:11 - 00:59:50:00 = 755, el cuadro de corte medido en la media.
        self.assertEqual(second.frame_in, 755)
        self.assertEqual(first.frame_out, 754)
        self.assertEqual(plan.skipped_omit, 1)
        self.assertEqual(plan.skipped_episode, 1)

    def test_zero_length_row_is_a_one_frame_mark_with_warning(self):
        _table, _columns, plan = self._plan(episode="101")
        last = plan.marks[-1]
        self.assertEqual(last.shot, "PROJA_1005_0100")
        self.assertEqual(last.frame_in, last.frame_out)
        self.assertTrue(any(i.shot == "PROJA_1005_0100" and i.written for i in plan.issues))

    def test_omit_is_reported_when_not_skipped(self):
        _table, _columns, plan = self._plan(episode="101", skip_omit=False)
        errors = plan.errors()
        self.assertEqual([(i.shot, i.message) for i in errors], [("PROJA_1003_0100", "No TC IN")])

    def test_outside_timeline_is_not_written(self):
        table = sheet.load_table(self.xlsx, "BREAKDOWN")
        columns = sheet.detect_columns(table.headers)
        plan = sheet.build_plan(table, columns, FPS, START, 1000, episode="101")
        self.assertEqual([m.shot for m in plan.marks], ["PROJA_1001_0100", "PROJA_1001_0150"])
        self.assertEqual(plan.marks[1].frame_out, 999)
        self.assertIn("Outside the timeline", [i.message for i in plan.errors()])

    def test_budget_alternative_by_partial_header(self):
        headers = ["VFX SHOT NAME", "Presupuesto", "Notas",
                   "Alternativas para reducción de presupuesto"]
        columns = sheet.detect_columns(headers)
        self.assertEqual(columns["notes2"], 3)
        self.assertEqual(columns["notes"], 2)
        # Un nombre exacto le gana al parcial; sin "alternativ" no se toma nada.
        self.assertEqual(sheet.detect_columns(["Shot", "Alternativas x", "Alternativa"])["notes2"], 2)
        self.assertIsNone(sheet.detect_columns(["Shot", "Presupuesto"])["notes2"])

    def test_timecode_parsing(self):
        self.assertEqual(sheet.parse_timecode("01:00:00:00", 24), 86400)
        self.assertEqual(sheet.parse_timecode("00:59:50:00", 24), 86160)
        self.assertIsNone(sheet.parse_timecode("01:00:00:24", 24))
        self.assertIsNone(sheet.parse_timecode("101", 24))
        self.assertEqual(sheet.format_timecode(86160, 24), "00:59:50:00")

    def test_csv_with_semicolons(self):
        path = self.root / "PROJA.csv"
        path.write_text("SHOT;REC TC IN;REC TC OUT\nPROJA_0010;01:00:00:00;01:00:01:00\n",
                        encoding="utf-8")
        table = sheet.load_table(path, "")
        columns = sheet.detect_columns(table.headers)
        plan = sheet.build_plan(table, columns, FPS, 86400, 1000)
        self.assertEqual([(m.shot, m.frame_in, m.frame_out) for m in plan.marks],
                         [("PROJA_0010", 0, 23)])

    def test_csv_multiline_cell_starting_with_quote(self):
        # Exportacion de Google Sheets: celda multilinea que empieza con una
        # comilla literal ("" escapada) y ningun otro "" en la muestra.
        path = self.root / "PROJA - BREAKDOWN.csv"
        brief = '"-Add the tower\n-Change the rail color\n-Replace the sign'
        quoted = '"%s"' % brief.replace('"', '""')
        # La celda va despues de los 4096 caracteres que mira el Sniffer:
        # en la planilla real el primer "" aparece recien en la fila 754.
        filler = "".join("PROJA_%04d,,,Paint out\r\n" % n for n in range(1000, 1300))
        # Bytes y no write_text: en Windows convertiria el \n de la celda en \r\n.
        path.write_bytes((
            "SHOT,REC TC IN,REC TC OUT,BRIEF\r\n" + filler +
            "PROJA_0010,01:00:00:00,01:00:01:00,%s\r\n"
            "PROJA_0020,01:00:01:00,01:00:02:00,Cleanup\r\n" % quoted).encode("utf-8"))
        table = sheet.load_table(path, "")
        columns = sheet.detect_columns(table.headers)
        plan = sheet.build_plan(table, columns, FPS, 86400, 1000)
        self.assertEqual([(m.shot, m.note) for m in plan.marks],
                         [("PROJA_0010", sheet.numbered_brief(brief)), ("PROJA_0020", "Cleanup")])
        self.assertEqual(len(table.rows), 302)

    def test_marks_carry_sheet_info_and_round_trip_through_metadata(self):
        _table, columns, plan = self._plan(episode="101")
        self.assertIsNotNone(columns["status"])
        first = plan.marks[0]
        self.assertEqual(first.info, {"status": "WIP", "episode": "101"})
        stored = sheet.mark_metadata(first, "PROJA.xlsx | BREAKDOWN")
        self.assertTrue(all(key.startswith("tag.") for key in stored))
        info = sheet.mark_info_from_metadata(stored.get)
        self.assertTrue(info["complete"])
        self.assertEqual((info["tc_in"], info["tc_out"], info["brief"], info["status"]),
                         ("01:00:07:09", "01:00:21:11", "Steam", "WIP"))
        self.assertEqual(info["description"], "")

    def test_metadata_from_first_version_is_incomplete(self):
        old = {"tag.lga_shotmarks": "1", "tag.lga_shotmarks_row": "8"}
        info = sheet.mark_info_from_metadata(old.get)
        self.assertFalse(info["complete"])
        self.assertEqual(info["row"], "8")

    def test_description_is_its_own_column(self):
        table = sheet.Table("x", "s", 1, ["SHOTNAME", "REC TC IN", "DESCRIPCIÓN", "BRIEF",
                                          "ESC", "SHOT CATEGORY", "VENDOR"], [])
        columns = sheet.detect_columns(table.headers)
        self.assertEqual([table.headers[columns[r]] for r in
                          ("description", "note", "scene", "category", "vendor")],
                         ["DESCRIPCIÓN", "BRIEF", "ESC", "SHOT CATEGORY", "VENDOR"])

    def test_notes_and_alternativa_are_their_own_columns(self):
        headers = sheet.make_unique_headers(["SHOT NAME", "STATUS\nVFX", "VFX Brief", "Notas",
                                             "Alternativa", "Vendor Notes"])
        self.assertEqual(headers[1], "STATUS VFX")
        columns = sheet.detect_columns(headers)
        self.assertEqual([headers[columns[r]] for r in ("status", "note", "notes", "notes2")],
                         ["STATUS VFX", "VFX Brief", "Notas", "Alternativa"])
        # "Notas" sin brief ya no es el brief, y sin columnas de notas no hay rol.
        self.assertIsNone(sheet.detect_columns(["SHOTNAME", "Notas"])["note"])
        none = sheet.detect_columns(["SHOTNAME", "BRIEF"])
        self.assertEqual((none["notes"], none["notes2"]), (None, None))

    def test_difficulty_column_and_levels(self):
        columns = sheet.detect_columns(["VFX SHOT NAME", "Prioridad", "Dificultad", "STATUS VFX"])
        self.assertEqual(columns["difficulty"], 2)
        self.assertEqual(sheet.detect_columns(["SHOTNAME", "Difficulty"])["difficulty"], 1)
        self.assertIsNone(sheet.detect_columns(["SHOTNAME", "BRIEF"])["difficulty"])
        # Los valores medidos en una planilla real, con mayusculas mezcladas.
        self.assertEqual([sheet.difficulty_level(t) for t in
                          ("Very Easy", "Easy", "mid", "hard", "Very hard")], [1, 2, 3, 4, 5])
        self.assertEqual([sheet.difficulty_level(t) for t in ("Muy difícil", "Media", " 4 ")],
                         [5, 3, 4])
        for text in ("", "?", "9", "TBD"):
            self.assertIsNone(sheet.difficulty_level(text))

    def test_priority_column_and_levels(self):
        # Paquete le gana a Prioridad: en la planilla real la prioridad es el paquete.
        columns = sheet.detect_columns(["VFX SHOT NAME", "Prioridad", "Dificultad", "Paquete"])
        self.assertEqual(columns["priority"], 3)
        self.assertEqual(sheet.detect_columns(["SHOTNAME", "Priority"])["priority"], 1)
        self.assertIsNone(sheet.detect_columns(["SHOTNAME", "BRIEF"])["priority"])
        self.assertEqual([sheet.priority_level(t) for t in ("1", "2", "3", "2.0", " 3 ")],
                         [1, 2, 3, 2, 3])
        for text in ("", "0", "4", "1.5", "MAX PRIO", "?"):
            self.assertIsNone(sheet.priority_level(text))
        self.assertIn("priority", sheet.CHANGE_FIELDS)
        self.assertIn("priority", sheet.SEARCH_FIELDS)

    def test_keyshot_column(self):
        columns = sheet.detect_columns(["VFX SHOT NAME", "Tags", "Key Shot", "Netflix type"])
        self.assertEqual(columns["keyshot"], 2)
        self.assertIsNone(sheet.detect_columns(["SHOTNAME", "BRIEF"])["keyshot"])
        for text in ("Keyshot", "keyshot", "Yes", "x", "1"):
            self.assertTrue(sheet.is_keyshot(text), text)
        for text in ("", None, "No", "0", "-", "false"):
            self.assertFalse(sheet.is_keyshot(text), text)
        self.assertIn("keyshot", sheet.CHANGE_FIELDS)
        self.assertIn("keyshot", sheet.SEARCH_FIELDS)

    def test_shot_column_with_most_full_names_wins(self):
        headers = ["VFX SHOT NAME", "SHOT NAME", "STATUS"]
        rows = [(4, ["PROJA_001_010", "PROJA_001_010", "WIP"]),
                (5, ["PROJA_002_010", "PROJA_002_", "WIP"]),
                (6, ["PROJA_002_020", "PROJA_002_010", "WIP"]),
                (7, ["PROJA_002_030", "", "WIP"])]
        self.assertEqual(sheet.detect_columns(headers)["shot"], 1)
        self.assertEqual(sheet.detect_columns(headers, rows)["shot"], 0)
        self.assertEqual(sheet.shot_name_count(rows, 1), 2)
        self.assertEqual(sheet.shot_name_count(rows, None), 0)
        # A igual cuenta manda la prioridad de nombres (SHOT NAME).
        same = [(4, ["PROJA_001_010", "PROJA_001_010", "WIP"])]
        self.assertEqual(sheet.detect_columns(headers, same)["shot"], 1)

    def test_next_and_previous_mark_wrap_around(self):
        starts = [10, 50, 90]
        self.assertEqual(sheet.next_mark_index(starts, 0, "next"), 0)
        self.assertEqual(sheet.next_mark_index(starts, 10, "next"), 1)
        self.assertEqual(sheet.next_mark_index(starts, 90, "next"), 0)
        self.assertEqual(sheet.next_mark_index(starts, 60, "previous"), 1)
        self.assertEqual(sheet.next_mark_index(starts, 50, "previous"), 0)
        self.assertEqual(sheet.next_mark_index(starts, 10, "previous"), 2)
        self.assertIsNone(sheet.next_mark_index([], 0, "next"))

    def test_mark_index_at_frame(self):
        starts, ends = [10, 50, 90], [49, 60, 120]
        self.assertIsNone(sheet.mark_index_at(starts, ends, 5))
        self.assertEqual(sheet.mark_index_at(starts, ends, 10), 0)
        self.assertEqual(sheet.mark_index_at(starts, ends, 49), 0)
        self.assertEqual(sheet.mark_index_at(starts, ends, 50), 1)
        self.assertEqual(sheet.mark_index_at(starts, ends, 60), 1)
        self.assertIsNone(sheet.mark_index_at(starts, ends, 70))
        self.assertEqual(sheet.mark_index_at(starts, ends, 120), 2)
        self.assertIsNone(sheet.mark_index_at(starts, ends, 121))
        self.assertIsNone(sheet.mark_index_at([], [], 0))
        # Una marca larga solapada cubre el hueco despues de la corta.
        self.assertEqual(sheet.mark_index_at([0, 10], [100, 20], 30), 0)

    def test_follow_ends_stretch_one_frame_marks(self):
        # 10 y 30 son de un cuadro; 50-60 tiene rango real; 90 es la ultima.
        starts, ends = [10, 30, 50, 90], [10, 30, 60, 90]
        follow = sheet.follow_ends(starts, ends, 200)
        self.assertEqual(follow, [29, 49, 60, 200])
        self.assertEqual(sheet.mark_index_at(starts, follow, 20), 0)
        self.assertEqual(sheet.mark_index_at(starts, follow, 45), 1)
        # Despues de una marca con rango real el hueco sigue sin marca.
        self.assertIsNone(sheet.mark_index_at(starts, follow, 70))
        self.assertEqual(sheet.mark_index_at(starts, follow, 150), 3)
        # Dos marcas en el mismo IN: llegan hasta la siguiente que empieza despues.
        self.assertEqual(sheet.follow_ends([5, 5, 9], [5, 5, 9], 9), [8, 8, 9])
        self.assertEqual(sheet.follow_ends([], [], 0), [])

    def test_sheet_without_shot_and_tc_is_rejected(self):
        with self.assertRaises(ValueError):
            sheet.load_table(self.xlsx, "Notes")


THREADS_XML = (
    '<ThreadedComments xmlns="http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments">'
    # Respuesta antes de su hilo: el orden del archivo no esta garantizado.
    '<threadedComment ref="F3" dT="2026-09-26T10:00:00.00" personId="{P2}" id="{R1}" parentId="{T1}">'
    '<text>Yes, two of them</text></threadedComment>'
    '<threadedComment ref="F3" dT="2026-09-25T02:02:36.00" personId="{P1}" id="{T1}" done="0">'
    '<text>Is this two shots?</text></threadedComment>'
    '<threadedComment ref="B4" dT="2026-09-20T00:00:00.00" personId="{P1}" id="{T2}" done="1">'
    '<text>Check the cut</text></threadedComment>'
    '<threadedComment ref="B1" dT="2026-09-19T00:00:00.00" personId="{P1}" id="{T3}">'
    '<text>Header comment</text></threadedComment>'
    '</ThreadedComments>')
PERSONS_XML = (
    '<personList xmlns="http://schemas.microsoft.com/office/spreadsheetml/2018/threadedcomments">'
    '<person displayName="Coordinator A" id="{P1}"/><person displayName="Supervisor B" id="{P2}"/>'
    '</personList>')
LEGACY_XML = (
    '<comments xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<authors><author></author><author>tc={T1}</author><author>Editor C</author></authors>'
    '<commentList>'
    '<comment ref="G3" authorId="0"><text><t>BALLPARK</t></text></comment>'
    '<comment ref="F3" authorId="1"><text><t>[Threaded comment] Is this two shots?</t></text></comment>'
    '<comment ref="C4" authorId="2"><text><r><t>Editor C:</t></r><r><t xml:space="preserve"> new VFX</t></r></text></comment>'
    '</commentList></comments>')


def write_commented_xlsx(path):
    """xlsx con hilos (uno con respuesta, uno resuelto, uno en el encabezado),
    el espejo tc= de un hilo, una nota de Google sin autor y una de Excel."""
    rows = [["SHOTNAME", "BRIEF", "STATUS", "REC TC IN", "REC TC OUT", "QTY", "COST"],
            ["PROJA_0100", "Steam", "WIP", "01:00:00:00", "01:00:01:00", "1", "10"],
            ["PROJA_0200", "Sky", "WIP", "01:00:01:00", "01:00:02:00", "1", "10"]]
    write_xlsx(path, {"Shots": [[]] + rows})
    with zipfile.ZipFile(str(path), "a") as archive:
        archive.writestr("xl/worksheets/_rels/sheet1.xml.rels", (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="r1" Target="../threadedComments/threadedComment1.xml"/>'
            '<Relationship Id="r2" Target="../comments1.xml"/>'
            '<Relationship Id="r3" Target="../drawings/vmlDrawing1.vml"/></Relationships>'))
        archive.writestr("xl/threadedComments/threadedComment1.xml", THREADS_XML)
        archive.writestr("xl/comments1.xml", LEGACY_XML)
        archive.writestr("xl/persons/person.xml", PERSONS_XML)


class ShotMarksCommentsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.xlsx = Path(self.temp.name) / "PROJA_breakdown.xlsx"
        write_commented_xlsx(self.xlsx)

    def tearDown(self):
        self.temp.cleanup()

    def test_reads_threads_replies_and_authored_notes_by_row(self):
        table = sheet.load_table(self.xlsx, "Shots")
        self.assertEqual(table.header_row, 2)
        row3 = table.comments[3]
        # Hilo con su respuesta; el espejo tc= y la nota sin autor no entran.
        self.assertEqual(len(row3), 1)
        self.assertEqual((row3[0]["author"], row3[0]["date"], row3[0]["text"], row3[0]["resolved"]),
                         ("Coordinator A", "2026-09-25", "Is this two shots?", False))
        self.assertEqual(row3[0]["replies"],
                         [{"author": "Supervisor B", "date": "2026-09-26", "text": "Yes, two of them"}])
        self.assertEqual([(t["author"], t["resolved"]) for t in table.comments[4]],
                         [("Editor C", False), ("Coordinator A", True)])
        self.assertEqual(table.comments[4][0]["text"], "Editor C: new VFX")
        self.assertIn(1, table.comments)  # el del encabezado se lee, no va a ninguna marca

    def test_comments_travel_to_marks_and_are_searchable(self):
        table = sheet.load_table(self.xlsx, "Shots")
        columns = sheet.detect_columns(table.headers)
        plan = sheet.build_plan(table, columns, FPS, sheet.parse_timecode("01:00:00:00", FPS), 1000)
        first = plan.marks[0]
        threads = sheet.parse_comments(first.info["comments"])
        self.assertEqual(threads[0]["column"], "QTY")
        stored = sheet.mark_info_from_metadata(sheet.mark_metadata(first, "x").get)
        self.assertEqual(sheet.parse_comments(stored["comments"]), threads)
        entries = [dict(stored, shot=first.shot)]
        self.assertEqual(sheet.search_marks(entries, "two of them"), [(0, "comments")])
        # Las keys del JSON no se buscan como texto.
        self.assertEqual(sheet.search_marks(entries, "resolved"), [])
        # Los comentarios no cuentan como cambio de planilla.
        self.assertNotIn("comments", sheet.CHANGE_FIELDS)

    def test_csv_and_broken_text_have_no_comments(self):
        self.assertEqual(sheet.parse_comments("not json"), [])
        self.assertEqual(sheet.comments_json([], ["A"]), "")


def _mark(shot, frame_in, note="", **info):
    return sheet.Mark(1, shot, frame_in, frame_in + 10, "", "", note, info)


def _previous(mark, change=""):
    """Un tag anterior tal como lo lee previous_marks."""
    mark.change, mark.changed = change, {}
    data = sheet.mark_metadata(mark, "planilla.xlsx | Shots")
    return sheet.previous_mark(mark.shot, mark.frame_in, mark.frame_out, data.get, mark.note)


class ShotMarksCompareTests(unittest.TestCase):
    def test_colors_by_change_against_previous_run(self):
        previous = [
            _previous(_mark("PROJA_0100", 0, "Steam", description="Old")),
            _previous(_mark("PROJA_0200", 50, "Sky", status="WIP")),
            _previous(_mark("PROJA_0300", 100, "Gone")),
        ]
        marks = [
            # Se movio en el corte y el brief solo cambio de fin de linea: sin cambio.
            _mark("PROJA_0200", 80, "Sky\r\n", status="WIP"),
            _mark("PROJA_0100", 0, "Steam", description='"New"'),
            _mark("PROJA_0400", 200, "Added"),
        ]
        removed = sheet.compare_marks(marks, previous)
        by_shot = {m.shot: m for m in marks}
        self.assertEqual(by_shot["PROJA_0200"].change, sheet.CHANGE_UNCHANGED)
        self.assertEqual(by_shot["PROJA_0100"].change, sheet.CHANGE_CHANGED)
        self.assertEqual(by_shot["PROJA_0100"].changed, {"description": "Old"})
        self.assertEqual(by_shot["PROJA_0400"].change, sheet.CHANGE_NEW)
        self.assertEqual([old["shot"] for old in removed], ["PROJA_0300"])
        counts = sheet.change_counts(marks, removed)
        self.assertEqual(counts, {"unchanged": 1, "changed": 1, "new": 1, "removed": 1,
                                  "unplaced": 0})

    def test_change_round_trips_through_metadata(self):
        mark = _mark("PROJA_0100", 0, "Brief", status="Omit")
        mark.change, mark.changed = sheet.CHANGE_CHANGED, {"status": "WIP", "brief": ""}
        data = sheet.mark_metadata(mark, "x")
        info = sheet.mark_info_from_metadata(data.get)
        self.assertEqual(info["change"], "changed")
        self.assertEqual(info["changed"], {"brief": "", "status": "WIP"})

    def test_removed_shot_still_in_sheet_carries_the_reason(self):
        previous = [_previous(_mark("PROJA_0300", 100, "Late")),
                    _previous(_mark("PROJA_0400", 200, "Gone"))]
        issues = [sheet.Issue(9, "PROJA_0300", "01:41:00:00", "Outside the timeline", False)]
        removed = sheet.compare_marks([], previous, issues)
        self.assertEqual([(old["shot"], old["reason"]) for old in removed],
                         [("PROJA_0300", "Outside the timeline"), ("PROJA_0400", "")])
        self.assertEqual(sheet.change_counts([], removed)["unplaced"], 1)

    def test_previous_removed_marks_are_not_compared(self):
        previous = [_previous(_mark("PROJA_0300", 100, "Gone"), change=sheet.CHANGE_REMOVED)]
        marks = [_mark("PROJA_0300", 100, "Gone")]
        self.assertEqual(sheet.compare_marks(marks, previous), [])
        self.assertEqual(marks[0].change, sheet.CHANGE_NEW)

    def test_repeated_shot_pairs_in_order(self):
        previous = [_previous(_mark("PROJA_0100", 0, "A")), _previous(_mark("PROJA_0100", 90, "B"))]
        marks = [_mark("PROJA_0100", 5, "A"), _mark("PROJA_0100", 95, "B changed")]
        sheet.compare_marks(marks, previous)
        self.assertEqual([m.change for m in marks], ["unchanged", "changed"])

    def test_notes_change_is_a_change(self):
        previous = [_previous(_mark("PROJA_0100", 0, "Steam", notes="Check rig"))]
        marks = [_mark("PROJA_0100", 0, "Steam", notes="Check rig", notes2="Alt take")]
        sheet.compare_marks(marks, previous)
        self.assertEqual(marks[0].changed, {"notes2": ""})

    def test_marks_before_notes_do_not_change_because_of_notes(self):
        # Una marca de antes de que existiera Notes: no guarda la key compared.
        old = _mark("PROJA_0100", 0, "Steam", status="WIP")
        data = sheet.mark_metadata(old, "x")
        del data[sheet.meta_key("compared")]
        previous = [sheet.previous_mark(old.shot, 0, 10, data.get, old.note)]
        marks = [_mark("PROJA_0100", 0, "Steam", status="WIP", notes="New note")]
        sheet.compare_marks(marks, previous)
        self.assertEqual(marks[0].change, sheet.CHANGE_UNCHANGED)

    def test_difficulty_change_is_a_change(self):
        previous = [_previous(_mark("PROJA_0100", 0, "Steam", difficulty="mid"))]
        marks = [_mark("PROJA_0100", 0, "Steam", difficulty="hard")]
        sheet.compare_marks(marks, previous)
        self.assertEqual(marks[0].changed, {"difficulty": "mid"})

    def test_marks_before_difficulty_do_not_change_because_of_it(self):
        # Una marca de la v1.16: guarda compared, pero sin difficulty.
        old = _mark("PROJA_0100", 0, "Steam", status="WIP")
        data = sheet.mark_metadata(old, "x")
        data[sheet.meta_key("compared")] = ",".join(
            f for f in sheet.CHANGE_FIELDS if f != "difficulty")
        previous = [sheet.previous_mark(old.shot, 0, 10, data.get, old.note)]
        marks = [_mark("PROJA_0100", 0, "Steam", status="WIP", difficulty="Easy")]
        sheet.compare_marks(marks, previous)
        self.assertEqual(marks[0].change, sheet.CHANGE_UNCHANGED)

    def test_first_version_tags_only_compare_the_brief(self):
        previous = [sheet.previous_mark("PROJA_0100", 0, 10, {}.get, note="Steam")]
        marks = [_mark("PROJA_0100", 0, "Steam", description="Any", vendor="Vendor A")]
        sheet.compare_marks(marks, previous)
        self.assertEqual(marks[0].change, sheet.CHANGE_UNCHANGED)


# Marcas ficticias en orden de timeline, como las arma la ventana Find.
SEARCH_ENTRIES = [
    {"shot": "PROJA_010_01000", "description": "Dinner scene", "brief": "Steam"},
    {"shot": "PROJA_010_0100", "description": "Kitchen", "brief": "Remove the rig"},
    {"shot": "PROJA_020_0300", "description": "Exterior", "brief": "Sky\nreplacement",
     "vendor": "Vendor A"},
    {"shot": "PROJA_030_0100", "description": "Plano de la canción", "status": "WIP"},
]
SEARCH_STARTS = [0, 100, 100, 300]


class ShotMarksSearchTests(unittest.TestCase):
    def test_matches_any_field_without_case_or_accents(self):
        self.assertEqual(sheet.search_marks(SEARCH_ENTRIES, "CANCION"), [(3, "description")])
        self.assertEqual(sheet.search_marks(SEARCH_ENTRIES, "vendor a"), [(2, "vendor")])
        # El salto de linea del brief se busca como espacio.
        self.assertEqual(sheet.search_marks(SEARCH_ENTRIES, "sky replacement"), [(2, "brief")])
        self.assertEqual(sheet.search_marks(SEARCH_ENTRIES, "   "), [])

    def test_shot_field_wins_when_the_text_is_in_several(self):
        matches = sheet.search_marks(SEARCH_ENTRIES, "0100")
        self.assertEqual(matches, [(0, "shot"), (1, "shot"), (3, "shot")])

    def test_find_prefers_the_exact_shot_name(self):
        matches = sheet.search_marks(SEARCH_ENTRIES, "proja_010_0100")
        self.assertEqual(sheet.find_match(matches, SEARCH_ENTRIES, "proja_010_0100"), 1)
        matches = sheet.search_marks(SEARCH_ENTRIES, "e")
        self.assertEqual(sheet.find_match(matches, SEARCH_ENTRIES, "e"), 0)
        self.assertIsNone(sheet.find_match([], SEARCH_ENTRIES, "zzz"))

    def test_next_goes_forward_from_the_shown_match_and_wraps(self):
        matches = sheet.search_marks(SEARCH_ENTRIES, "r")  # 0, 1, 2 y 3
        # Las marcas 1 y 2 empiezan en el mismo cuadro: desde la 1 va a la 2.
        self.assertEqual(sheet.next_match(matches, SEARCH_STARTS, 100, current=1), (2, False))
        self.assertEqual(sheet.next_match(matches, SEARCH_STARTS, 300, current=3), (0, True))

    def test_next_follows_the_playhead_when_it_moved(self):
        matches = sheet.search_marks(SEARCH_ENTRIES, "r")
        self.assertEqual(sheet.next_match(matches, SEARCH_STARTS, 150, current=1), (3, False))
        self.assertEqual(sheet.next_match(matches, SEARCH_STARTS, 50), (1, False))
        self.assertEqual(sheet.next_match([], SEARCH_STARTS, 50), (None, False))



# Planos de 100 cuadros: cortes cada 100 en una pelicula de 1000.
STRIP_CUTS = list(range(100, 1000, 100))


def _strip_row(row, level, frame):
    return {"row": row, "shot": "S%d" % row, "level": level, "frame": frame}


class ShotMarksStripTests(unittest.TestCase):
    def test_shots_between_located_neighbours(self):
        rows = [_strip_row(10, "auto", 150), _strip_row(11, "review", 820),
                _strip_row(12, "auto", 480), _strip_row(13, "confirmed", 650)]
        strip = sheet.strip_shots(rows, STRIP_CUTS, 1000, 11)
        self.assertEqual((strip["prev"], strip["next"]), (10, 12))
        self.assertEqual([(s["start"], s["role"]) for s in strip["shots"]],
                         [(100, "prev"), (200, "between"), (300, "between"), (400, "next")])
        self.assertEqual(strip["shots"][0]["rows"], [10])
        # La fila elegida cayo lejos: ningun plano de la tira la tiene.
        self.assertFalse(any(s["current"] for s in strip["shots"]))

    def test_review_and_not_found_rows_are_not_neighbours(self):
        rows = [_strip_row(1, "auto", 50), _strip_row(2, "review", 250),
                _strip_row(3, "review", 350), _strip_row(4, "not_found", None),
                _strip_row(5, "auto", 550)]
        strip = sheet.strip_shots(rows, STRIP_CUTS, 1000, 3)
        self.assertEqual((strip["prev"], strip["next"]), (1, 5))
        self.assertEqual(len(strip["shots"]), 6)
        current = [s for s in strip["shots"] if s["current"]]
        self.assertEqual([s["start"] for s in current], [300])
        # La otra fila a revisar se ve en su plano.
        self.assertEqual(strip["shots"][2]["rows"], [2])

    def test_long_gap_keeps_both_ends_and_counts_hidden(self):
        cuts = list(range(10, 1000, 10))
        rows = [_strip_row(1, "auto", 5), _strip_row(2, "review", 500), _strip_row(3, "auto", 995)]
        strip = sheet.strip_shots(rows, cuts, 1000, 2, limit=6)
        self.assertEqual(strip["hidden"], 98 - 6)
        starts = [s["start"] for s in strip["shots"]]
        self.assertEqual(starts[:4], [0, 10, 20, 30])
        self.assertEqual(starts[-4:], [960, 970, 980, 990])

    def test_without_a_neighbour_or_reversed_neighbours(self):
        rows = [_strip_row(1, "review", 450), _strip_row(2, "auto", 750)]
        strip = sheet.strip_shots(rows, STRIP_CUTS, 1000, 1, limit=3)
        self.assertEqual((strip["prev"], strip["next"]), (None, 2))
        self.assertEqual([s["start"] for s in strip["shots"]], [400, 500, 600, 700])
        # La siguiente quedo antes que la anterior (escena movida): se ignora.
        rows = [_strip_row(1, "auto", 650), _strip_row(2, "review", 700), _strip_row(3, "auto", 150)]
        strip = sheet.strip_shots(rows, STRIP_CUTS, 1000, 2, limit=2)
        self.assertEqual((strip["prev"], strip["next"]), (1, None))
        self.assertEqual([s["start"] for s in strip["shots"]], [600, 700, 800])
        self.assertEqual(sheet.strip_shots(rows, STRIP_CUTS, 1000, 99)["shots"], [])



class ShotMarksOverlapTests(unittest.TestCase):
    def test_decisions_go_by_photo_and_shot(self):
        rows = [{"sha1": "aa", "shot": "S010"}, {"sha1": "aa", "shot": "S030"},
                {"sha1": "bb", "shot": "S020"}, {"sha1": "bb", "shot": "S020"}]
        shared = sheet.shared_photos(rows)
        self.assertEqual(shared, {"aa"})
        old = {"aa": {"state": "confirmed", "frame": 5}, "bb": {"state": "confirmed", "frame": 9}}
        # La foto compartida: la decision vieja (solo por foto) no se sabe de quien era.
        self.assertEqual(sheet.find_decision(old, "aa", "S010", shared), {})
        self.assertEqual(sheet.find_decision(old, "bb", "S020", shared)["frame"], 9)
        new = dict(old)
        new[sheet.decision_key("aa", "S030")] = {"state": "confirmed", "frame": 7}
        self.assertEqual(sheet.find_decision(new, "aa", "S030", shared)["frame"], 7)
        self.assertEqual(sheet.find_decision(new, "aa", "S010", shared), {})

    def test_decisions_of_two_cuts_do_not_overwrite(self):
        decisions = {sheet.decision_key("aa", "S010"): {"state": "confirmed", "frame": 5, "video": "v13"}}
        sheet.store_decision(decisions, "aa", "S010", {"state": "confirmed", "frame": 8, "video": "v161"})
        # La del corte viejo pasa a su clave; la sin video queda con la ultima.
        self.assertEqual(sheet.find_decision(decisions, "aa", "S010", (), "v13")["frame"], 5)
        self.assertEqual(sheet.find_decision(decisions, "aa", "S010", (), "v161")["frame"], 8)
        self.assertEqual(sheet.find_decision(decisions, "aa", "S010")["frame"], 8)
        # Un corte sin decision propia usa la ultima (para buscar su huella).
        self.assertEqual(sheet.find_decision(decisions, "aa", "S010", (), "v2")["frame"], 8)
        sheet.store_decision(decisions, "aa", "S010", {"state": "not_in_cut", "video": "v13"})
        self.assertEqual(sheet.find_decision(decisions, "aa", "S010", (), "v13")["state"], "not_in_cut")
        self.assertEqual(sheet.find_decision(decisions, "aa", "S010", (), "v161")["frame"], 8)

    def test_shared_range_splits_at_the_missed_cut(self):
        scores = [0.0] * 200
        scores[60] = 5.1   # corte que scdet no paso (umbral 6)
        scores[120] = 4.5  # otro, sin marca de este lado
        marks = [{"row": 1, "shot": "A", "frame": 30, "in": 10, "out": 149},
                 {"row": 2, "shot": "B", "frame": 90, "in": 10, "out": 149}]
        split = sheet.split_shared_ranges(marks, scores)
        self.assertEqual(split, [])  # los recortan los picos, sin partir a mano
        self.assertEqual((marks[0]["in"], marks[0]["out"]), (10, 59))
        self.assertEqual((marks[1]["in"], marks[1]["out"]), (60, 119))

    def test_shared_range_without_a_peak_splits_at_the_strongest(self):
        scores = [0.0] * 200
        scores[70] = 1.2
        marks = [{"row": 1, "shot": "A", "frame": 30, "in": 10, "out": 149},
                 {"row": 2, "shot": "B", "frame": 90, "in": 10, "out": 149},
                 {"row": 3, "shot": "C", "frame": 170, "in": 150, "out": 199}]
        self.assertEqual(sheet.split_shared_ranges(marks, scores), [(1, 2, 70)])
        self.assertEqual((marks[0]["out"], marks[1]["in"]), (69, 70))
        self.assertEqual((marks[2]["in"], marks[2]["out"]), (150, 199))
        # Sin puntajes, al medio.
        marks = [{"row": 1, "shot": "A", "frame": 30, "in": 10, "out": 149},
                 {"row": 2, "shot": "B", "frame": 90, "in": 10, "out": 149}]
        self.assertEqual(sheet.split_shared_ranges(marks, []), [(1, 2, 60)])

    def test_same_shot_sharing_a_range_is_left_alone(self):
        marks = [{"row": 1, "shot": "A", "frame": 30, "in": 10, "out": 149},
                 {"row": 2, "shot": "A", "frame": 30, "in": 10, "out": 149}]
        self.assertEqual(sheet.split_shared_ranges(marks, [0.0] * 200), [])
        self.assertEqual(marks[1]["in"], 10)

    def test_decisions_file_has_no_project_version(self):
        self.assertEqual(sheet.decisions_base("PROJA_Spotting_v05"), "PROJA_Spotting")
        self.assertEqual(sheet.decisions_base("PROJA Spotting v12"), "PROJA_Spotting")
        self.assertEqual(sheet.decisions_base("PROJA_Spotting"), "PROJA_Spotting")
        self.assertEqual(sheet.decisions_base("v03"), "v03")
        self.assertEqual(sheet.decisions_base(""), "project")
        self.assertTrue(sheet.is_versioned_decisions("PROJA_Spotting_v04", "PROJA_Spotting"))
        self.assertFalse(sheet.is_versioned_decisions("PROJA_Spotting", "PROJA_Spotting"))
        self.assertFalse(sheet.is_versioned_decisions("PROJA_Spotting_Alt_v04", "PROJA_Spotting"))

    def test_long_shot_mark_goes_between_soft_cuts(self):
        scores = [0.0] * 4000
        scores[1000] = 26.0  # corte de scdet: empieza el "plano" largo
        scores[1500] = 4.2   # cortes debiles (escena oscura)
        scores[2600] = 3.4
        scores[1800] = 2.9   # por debajo de SOFT_CUT_SCORE: no corta
        self.assertEqual(sheet.soft_shot_range(scores, 2000, 1000, 3999), (1500, 2599))
        self.assertEqual(sheet.soft_shot_range(scores, 1200, 1000, 3999), (1000, 1499))
        self.assertEqual(sheet.soft_shot_range(scores, 3000, 1000, 3999), (2600, 3999))
        self.assertEqual(sheet.soft_shot_range(scores, 1500, 1000, 3999), (1500, 2599))

    def test_long_take_without_soft_cuts_is_the_whole_shot(self):
        scores = [0.0] * 8000
        scores[100] = 11.7
        scores[3000] = 1.2  # plano secuencia: nada por encima de 1.2
        self.assertEqual(sheet.soft_shot_range(scores, 4000, 100, 6949), (100, 6949))
        # Sin puntajes, el cuadro solo, como antes.
        self.assertEqual(sheet.soft_shot_range([], 4000, 100, 6949), (4000, 4000))

    def test_red_marks_on_top_of_new_ones_are_dropped(self):
        new = [sheet.Mark(4, "S020", 100, 200, "", "", "", {})]
        removed = [{"shot": "S010", "frame_in": 150, "frame_out": 250},
                   {"shot": "S005", "frame_in": 300, "frame_out": 320}]
        kept, covered = sheet.drop_covered_removed(removed, new)
        self.assertEqual([r["shot"] for r in kept], ["S005"])
        self.assertEqual([r["shot"] for r in covered], ["S010"])

    def test_repeated_row_is_one_mark(self):
        table = sheet.Table("x.csv", "", 1, ["Shot", "TC In", "TC Out"], [
            (2, ["S010", "00:00:01:00", "00:00:02:00"]),
            (3, ["S010", "00:00:01:00", "00:00:02:00"]),
            (4, ["S010", "00:00:05:00", "00:00:06:00"])], {})
        columns = sheet.detect_columns(table.headers)
        plan = sheet.build_plan(table, columns, 24, 0, 10000)
        self.assertEqual([m.row for m in plan.marks], [2, 4])
        self.assertTrue(any("Repeated row (same as row 2)" in i.message and not i.written
                            for i in plan.issues))


class ShotMarksBriefTests(unittest.TestCase):
    def test_brief_lines_are_numbered(self):
        brief = "- borrar autos\nagregar follaje\n - cambiar hora del reloj\n\nwishlist: tren CG \n"
        self.assertEqual(sheet.numbered_brief(brief),
                         "1. borrar autos\n2. agregar follaje\n3. cambiar hora del reloj\n\n"
                         "4. wishlist: tren CG")
        # Numerar dos veces da lo mismo, y una numeracion previa se reemplaza.
        once = sheet.numbered_brief(brief)
        self.assertEqual(sheet.numbered_brief(once), once)
        self.assertEqual(sheet.numbered_brief("3) uno\n7. dos"), "1. uno\n2. dos")
        # Un guion en medio del renglon no es una marca de lista.
        self.assertEqual(sheet.numbered_brief("camion blanco- reemplazar\nborrar grafitti"),
                         "1. camion blanco- reemplazar\n2. borrar grafitti")

    def test_single_line_brief_is_left_alone(self):
        self.assertEqual(sheet.numbered_brief("-Cleanup de modernidad"), "-Cleanup de modernidad")
        self.assertEqual(sheet.numbered_brief("Cleanup\n\n"), "Cleanup\n\n")
        self.assertEqual(sheet.numbered_brief(""), "")

    def test_numbering_is_not_a_sheet_change(self):
        mark = sheet.Mark(2, "S010", 0, 10, "", "", sheet.numbered_brief("- uno\ndos"), {})
        previous = {"brief": "- uno\ndos "}
        self.assertEqual(sheet._comparable(mark.note), sheet._comparable(previous["brief"]))
        self.assertNotEqual(sheet._comparable("1. uno\n2. tres"), sheet._comparable("uno\ndos"))


class ShotMarksThumbTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.cache = self.root / "cache"
        self.project = self.root / "PROJA_SUP"
        self.cache.mkdir()
        self.project.mkdir()
        (self.cache / "aa_480.jpg").write_bytes(b"jpg-a")
        (self.cache / "bb_480.jpg").write_bytes(b"jpg-b")

    def tearDown(self):
        self.temp.cleanup()

    def test_thumbs_go_next_to_the_project(self):
        marks = [sheet.Mark(2, "S010", 0, 10, "", "", "", {"thumb": str(self.cache / "aa_480.jpg")}),
                 sheet.Mark(3, "S020", 11, 20, "", "", "", {"thumb": str(self.cache / "aa_480.jpg")}),
                 sheet.Mark(4, "S030", 21, 30, "", "", "", {"thumb": str(self.cache / "bb_480.jpg")}),
                 sheet.Mark(5, "S040", 31, 40, "", "", "", {})]
        copies = sheet.project_thumbs(marks, "PROJA_Sheet_v02")
        self.assertEqual(marks[0].info["thumb"], "PROJA_Sheet_v02/aa_480.jpg")
        self.assertEqual(marks[2].info["thumb"], "PROJA_Sheet_v02/bb_480.jpg")
        self.assertNotIn("thumb", marks[3].info)
        self.assertEqual(len(copies), 2)  # la foto repetida se copia una vez
        self.assertEqual(sheet.copy_thumbs(copies, str(self.project)), (2, []))
        self.assertEqual((self.project / "PROJA_Sheet_v02" / "aa_480.jpg").read_bytes(), b"jpg-a")
        # Una segunda corrida no vuelve a copiar lo que ya esta.
        self.assertEqual(sheet.copy_thumbs(copies, str(self.project)), (0, []))

    def test_resolve_thumb(self):
        folders = [str(self.project), str(self.cache)]
        (self.project / "PROJA_Sheet_v02").mkdir()
        (self.project / "PROJA_Sheet_v02" / "aa_480.jpg").write_bytes(b"jpg-a")
        relative = sheet.resolve_thumb("PROJA_Sheet_v02/aa_480.jpg", folders)
        self.assertEqual(Path(relative), self.project / "PROJA_Sheet_v02" / "aa_480.jpg")
        # Solo el nombre, o una ruta absoluta que ya no existe: por nombre en la cache.
        self.assertEqual(Path(sheet.resolve_thumb("bb_480.jpg", folders)), self.cache / "bb_480.jpg")
        gone = str(self.root / "otra_maquina" / "bb_480.jpg")
        self.assertEqual(Path(sheet.resolve_thumb(gone, folders)), self.cache / "bb_480.jpg")
        self.assertEqual(sheet.resolve_thumb("PROJA_Sheet_v02/cc_480.jpg", folders), "")
        self.assertEqual(sheet.resolve_thumb("", folders), "")
        # Proyecto sin guardar: sin carpeta de proyecto.
        self.assertEqual(Path(sheet.resolve_thumb("bb_480.jpg", ["", str(self.cache)])),
                         self.cache / "bb_480.jpg")


class ClipMarksTest(unittest.TestCase):
    """Una marca por clip: timeline de edit refs, planilla sin TC."""

    HEADERS = ["VFX SHOT NAME", "VFX Type", "Grupo", "STATUS\nVFX", "BRIEF Español",
               "BRIEF English"]

    def _table(self):
        return sheet.Table("x.xlsx", "s", 3, sheet.make_unique_headers(self.HEADERS), [
            (4, ["PROJA_001_", "", "", "", "", ""]),  # titulo de grupo
            (5, ["PROJA_001_020", "SET EXT", "TRAIN", "En corte", "1. Borrar", "1. Remove"]),
            (6, ["PROJA_001_0200", "EPOCA", "TRAIN", "En corte", "Otro", "Other"]),
            (7, ["PROJA_002_010", "EPOCA", "STREET", "En corte", "", "Sky"]),
            (8, ["PROJA_003_010", "EPOCA", "STREET", "Omit", "", "Gone"]),
            (9, ["PROJA_004_010", "EPOCA", "STREET", "En corte", "", "Not delivered"]),
            (10, ["VENDOR NAME", "", "", "", "", ""]),  # leyenda al pie
        ])

    @staticmethod
    def _clip(name, frame_in, frame_out, file=""):
        return {"name": name, "file": file, "frame_in": frame_in, "frame_out": frame_out,
                "src_in": "01:00:00:00", "src_out": "01:00:04:00", "event": "timeline Video 1"}

    def _clips(self):
        return [self._clip("PROJA_001_020_EditRef", 0, 99),
                self._clip("PROJA_001_0200_EditRef", 100, 149),
                # El nombre del item no dice nada; el archivo si.
                self._clip("clip 3", 150, 199, "N:/refs/PROJA_002_010_EditRef.mov"),
                self._clip("PROJA_002_010_EditRef_v2", 200, 219),
                self._clip("Slate", 220, 229)]

    def test_clip_shot_prefers_longest_and_separator(self):
        shots = {"proja_001_020": "PROJA_001_020", "proja_001_0200": "PROJA_001_0200"}
        self.assertEqual(sheet.clip_shot(["PROJA_001_0200_EditRef"], shots), "PROJA_001_0200")
        self.assertEqual(sheet.clip_shot(["proja_001_020"], shots), "PROJA_001_020")
        # Un numero pegado no es separador: no cae en el shot mas corto.
        self.assertIsNone(sheet.clip_shot(["PROJA_001_0201"], shots))
        self.assertEqual(sheet.clip_shot(["Clip 3", "PROJA_001_020.v2"], shots), "PROJA_001_020")

    def test_one_mark_per_clip(self):
        table = self._table()
        columns = sheet.detect_columns(table.headers, table.rows)
        self.assertIsNone(columns["tc_in"])
        self.assertEqual(table.headers[columns["note"]], "BRIEF English")
        self.assertEqual(table.headers[columns["category"]], "VFX Type")
        self.assertEqual(table.headers[columns["group"]], "Grupo")
        start = sheet.parse_timecode("01:00:00:00", FPS)
        clip_table, extra, report = sheet.with_clip_ranges(
            table, columns["shot"], self._clips(), FPS, start)
        self.assertEqual((report["clips"], report["matched"], report["shots"]), (5, 4, 3))
        self.assertEqual([c["name"] for c in report["unmatched"]], ["Slate"])
        self.assertEqual(report["multi"], {"PROJA_002_010": 2})
        self.assertAlmostEqual(sheet.clip_match_share(report), 0.8)
        columns.update(extra)
        plan = sheet.build_plan(clip_table, columns, FPS, start, 230)
        sheet.finish_clip_plan(plan, report, FPS, start)
        ranges = [(m.shot, m.frame_in, m.frame_out) for m in plan.marks]
        self.assertEqual(ranges, [("PROJA_001_020", 0, 99), ("PROJA_001_0200", 100, 149),
                                  ("PROJA_002_010", 150, 199), ("PROJA_002_010", 200, 219)])
        first = plan.marks[0]
        self.assertEqual((first.tc_in, first.tc_out), ("01:00:00:00", "01:00:04:04"))
        self.assertEqual(first.note, "1. Remove")
        self.assertEqual(first.info["group"], "TRAIN")
        self.assertEqual(sheet.parse_clip(first.info["clip"])["clip"], "PROJA_001_020_EditRef")
        self.assertTrue(sheet.is_clip_event(sheet.parse_clip(first.info["clip"])["event"]))
        self.assertEqual(plan.skipped_omit, 1)
        messages = {(i.row, i.shot): i.message for i in plan.issues}
        self.assertEqual(messages[(9, "PROJA_004_010")], sheet.NO_CLIP_MESSAGE)
        self.assertEqual(messages[(0, "Slate")], sheet.CLIP_WITHOUT_ROW)
        self.assertIn("Shot repeated", messages[(7, "PROJA_002_010")])
        self.assertNotIn((10, "VENDOR NAME"), messages)
        self.assertEqual(plan.skipped_not_shot, 1)
        # El grupo cuenta como cambio contra la corrida anterior.
        self.assertIn("group", sheet.CHANGE_FIELDS)


if __name__ == "__main__":
    unittest.main()
