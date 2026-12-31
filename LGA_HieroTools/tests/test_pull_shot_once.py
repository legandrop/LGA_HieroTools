"""
process_selected_clips() lee cada shot de la base una vez por Pull y llega a las
mismas filas, colores y cuentas. Sin Nuke.
"""

import ast
import collections
import os
import re
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FLOW_PULL = ROOT / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Pull.py"


class Clip:
    def __init__(self, shot, task, version):
        self.shot, self.task = shot, task
        self.path = "C:/VFX-P/101/%s/%s/4_publish/x/%s_%s_v%03d_%%04d.exr" % (
            shot, task, shot, task, version)

    def name(self):
        return self.shot

    def parentTrack(self):
        return types.SimpleNamespace(name=lambda: "_%s_" % self.task)

    def source(self):
        info = types.SimpleNamespace(filename=lambda: self.path)
        media = types.SimpleNamespace(fileinfos=lambda: (info,), isMediaPresent=lambda: True)
        return types.SimpleNamespace(mediaSource=lambda: media)


class Base:
    """La base local: cuenta cada lectura."""

    task_status_dict = {"rev": ("Review", "#aa0000", None)}

    def __init__(self, shots):
        self.shots, self.reads = shots, collections.Counter()

    def find_shot(self, project, shot):
        self.reads[(project, shot)] += 1
        return self.shots.get(shot)

    def find_task(self, shot, task):
        return shot["tasks"].get(task)

    def find_highest_version_for_task(self, shot, task, task_name, stream_token=None):
        return {"version_number": "x_v%03d" % task["last"], "version_status": ""}

    def is_unread(self, project):
        return False


def load():
    tree = ast.parse(FLOW_PULL.read_text(encoding="utf-8-sig"))
    cls = next(n for n in tree.body if getattr(n, "name", "") == "HieroOperations")
    body = [n for n in cls.body if getattr(n, "name", "") == "process_selected_clips"]
    body += [n for n in tree.body if getattr(n, "name", "") == "extract_version_number"]

    def number(name):
        return re.sub(r"_v\d+.*", "", name)

    ns = {
        "os": os, "re": re, "debug_print": lambda *a: None, "_pull_stats": {},
        "TASK_EXR_TRACKS": ["_comp_", "_roto_"], "TRACK_cg_EXR": "_cg_", "CG_TASK_NAME": "cg",
        "TASK_NAME_ALIASES": {}, "XYPlorer_Tags": False, "_CG_POR_FECHA": False,
        "collect_task_mismatches": lambda *a, **k: [], "clean_base_name": number,
        "extract_task_name": lambda base: base.rsplit("_", 1)[1],
        "normalize_task_name": lambda task: task,
        "extract_project_name_from_path": lambda path: "P",
        "extract_project_name": lambda base: "P",
        "extract_shot_code": lambda base: base.rsplit("_", 1)[0],
        "extract_shot_code_from_path": lambda path, project: "",
        "flush_xyplorer_tags": lambda: None,
        "fixed_context": lambda: lambda function: function,
    }
    exec(compile(ast.Module(body=body, type_ignores=[]), str(FLOW_PULL), "exec"), ns)
    return ns


def pull(clips, base):
    ns = load()
    track = types.SimpleNamespace(name=lambda: "_comp_", items=lambda: clips)
    seq = types.SimpleNamespace(name=lambda: "S", videoTracks=lambda: [track])
    ns["hiero"] = types.SimpleNamespace(
        ui=types.SimpleNamespace(
            activeSequence=lambda: seq,
            getTimelineEditor=lambda s: types.SimpleNamespace(selection=lambda: clips)),
        core=types.SimpleNamespace(EffectTrackItem=type("Effect", (), {}),
                                   projects=lambda: ["otro proyecto"]))
    rows = []
    ops = types.SimpleNamespace(
        gui_table=types.SimpleNamespace(detected_project_name=""),
        shots_found_in_db=0, shots_not_found=0, shots_not_found_names=[],
        current_user_review_status_codes=set(),
        parse_exr_name=lambda name: (re.sub(r"_v\d+.*", "", name),
                                     re.search(r"_v\d+", name).group(0)),
        get_current_clip_color=lambda clip: "#000000",
        get_status_name_by_color=lambda color: "Unknown",
        change_clip_color=lambda clip, *a: "",
        change_to_highest_version=lambda clip: None,
        add_row_to_table=lambda table, gui, *a, **k: rows.append(a),
        _sync_mismatch_tags=lambda c: None, enable_or_disable_clips=lambda c: None)
    ns["process_selected_clips"](ops, None, base)
    return rows, ops


class ShotOnceTest(unittest.TestCase):
    def test_una_lectura_por_shot(self):
        def shot(name):
            return {"shot_name": name, "tasks": {
                "comp": {"task_status": "rev", "last": 3},
                "roto": {"task_status": "rev", "last": 1}}}

        clips = [Clip(s, t, v) for s in ("P_1", "P_2", "P_9")
                 for t, v in (("comp", 3), ("roto", 1), ("comp", 2))]
        base = Base({"P_1": shot("P_1"), "P_2": shot("P_2")})
        rows, ops = pull(clips, base)
        self.assertEqual(base.reads, {("P", "P_1"): 1, ("P", "P_2"): 1, ("P", "P_9"): 1})
        self.assertEqual([row[:3] for row in rows],
                         [(c.shot, c.task, re.search(r"_v\d+", c.path).group(0))
                          for c in clips if c.shot != "P_9"])
        self.assertEqual(ops.shots_found_in_db, 6)
        self.assertEqual(ops.shots_not_found_names, [("P", "P_9")] * 3)

    def test_otro_pull_vuelve_a_leer(self):
        base = Base({})
        for _ in range(2):
            pull([Clip("P_1", "comp", 1)], base)
        self.assertEqual(base.reads[("P", "P_1")], 2)


if __name__ == "__main__":
    unittest.main()
