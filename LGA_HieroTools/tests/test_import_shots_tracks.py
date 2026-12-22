"""
Asignacion de tracks de Import Shots (LGA_import_shots_tracks), sin hiero ni Qt.

Los stacks son los de timelines reales, de abajo hacia arriba.
"""

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PATH = (ROOT / "LGA_NKS_Edit_Panel_py" / "LGA_import_shots_tracks.py")
_spec = importlib.util.spec_from_file_location("_tracks_under_test", PATH)
tracks = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tracks)

SHOT = "PROJA_0010_0020"
TOP = ["_cleanup_", "_roto_", "_comp_", "BurnIn"]


def _plate(name, frames, version=1, latest=True, kind="exr_seq"):
    return {"kind": kind, "name": "%s_%s_v%03d" % (SHOT, name, version),
            "frame_count": frames, "first_frame": 1001,
            "version_num": version, "is_latest": latest}


def _assign(items, existing):
    tracks.mark_plates(items)
    return tracks.assign_tracks(items, existing)


class NamingTests(unittest.TestCase):
    def test_letter_has_to_be_alone(self):
        self.assertEqual("a", tracks.plate_letter(SHOT + "_aPlate_v001"))
        self.assertEqual("k", tracks.plate_letter(SHOT + "_KPLATE_V001"))
        for name in ("cbPlate", "LocaPlate", "refPlate", "chromePlate", "witness_plate"):
            self.assertIsNone(tracks.plate_letter("%s_%s_v001" % (SHOT, name)), name)


class AssignTests(unittest.TestCase):
    STACK = ["EditRef", "cPlate", "bPlate", "aPlate"] + TOP

    def test_extras_go_to_the_next_free_track_and_short_ones_share(self):
        items = [_plate("aPlate", 240), _plate("bPlate", 240),
                 _plate("chart_plate", 3), _plate("crownBallPlate", 20),
                 _plate("greyBallPlate", 20), _plate("witnessPlate", 240)]
        self.assertEqual(
            ["aPlate", "bPlate", "dPlate", "dPlate", "dPlate", "cPlate"],
            _assign(items, self.STACK))

    def test_exact_match_wins_over_extras(self):
        items = [_plate("aPlate", 100), _plate("cbPlate", 17), _plate("bPlate", 100)]
        self.assertEqual(["aPlate", "cPlate", "bPlate"], _assign(items, self.STACK))

    def test_never_more_than_the_aplate_duration(self):
        items = [_plate("aPlate", 40)] + [_plate("ball%sPlate" % c, 17) for c in "xyz"]
        result = _assign(items, self.STACK)
        self.assertEqual(["aPlate", "bPlate", "bPlate", "cPlate"], result)

    def test_extra_longer_than_aplate_is_cut_to_it(self):
        items = [_plate("aPlate", 154), _plate("gpPlate", 155)]
        self.assertEqual(["aPlate", "bPlate"], _assign(items, self.STACK))
        self.assertEqual(154, tracks.timeline_frames(items[1]))
        self.assertEqual(155, items[1]["frame_count"])

    def test_up_to_f_with_timeline_up_to_c(self):
        items = [_plate(c + "Plate", 100) for c in "abcdef"] + [_plate("cbPlate", 17)]
        self.assertEqual([c + "Plate" for c in "abcdefg"], _assign(items, self.STACK))

    def test_extra_uses_the_hole_that_is_going_to_be_created(self):
        items = [_plate("aPlate", 60), _plate("fPlate", 60), _plate("LocaPlate", 60)]
        self.assertEqual(["aPlate", "fPlate", "cPlate"],
                         _assign(items, ["EditRef", "cPlate", "aPlate"] + TOP))

    def test_old_versions_do_not_ask_for_a_new_track(self):
        items = [_plate("aPlate", 103)]
        items += [_plate("CBPLATE", 17, v, latest=(v == 8)) for v in range(1, 9)]
        result = _assign(items, self.STACK)
        self.assertEqual("bPlate", result[8])
        # Entran 6 de 17 en 103: la ultima y las cinco anteriores.
        self.assertEqual([None, None] + ["bPlate"] * 6, result[1:])

    def test_track_with_the_plate_own_name(self):
        items = [_plate("aPlate", 100), _plate("gpPlate", 100)]
        self.assertEqual(["aPlate", "gpPlate"],
                         _assign(items, ["EditRef", "gpPlate", "bPlate", "aPlate"] + TOP))

    def test_mov_proxy_of_an_exr_does_not_take_another_track(self):
        items = [_plate("aPlate", 100), _plate("cbPlate", 17),
                 _plate("aPlate", 100, kind="mov"), _plate("cbPlate", 17, kind="mov"),
                 _plate("refPlate", 100, kind="mov")]
        self.assertEqual(["aPlate", "cPlate", None, None, "bPlate"],
                         _assign(items, self.STACK))

    def test_two_different_plates_with_the_same_letter(self):
        items = [_plate("denoised_aPlate", 100, 3), _plate("aPlate", 100)]
        self.assertEqual(["bPlate", "aPlate"], _assign(items, self.STACK))

    def test_without_aplate_the_main_plate_takes_it_but_a_reference_does_not(self):
        self.assertEqual(["aPlate"], _assign([_plate("FgPlate", 80)], self.STACK))
        self.assertEqual(["bPlate"], _assign([_plate("refPlate", 80)], self.STACK))

    def test_editref_is_suggested_even_without_its_track(self):
        def ref(name):
            return {"kind": "mov", "name": "%s_%s_v001" % (SHOT, name), "track": name,
                    "frame_count": 60, "version_num": 1, "is_latest": True}
        self.assertEqual(["EditRef", None],
                         _assign([ref("EditRef"), ref("EditRefClean")], ["aPlate"]))
        self.assertEqual(["editRef"], _assign([ref("EditRef")], ["editRef", "aPlate"]))

    def test_editref_and_unknown_items_are_left_alone(self):
        editref = {"kind": "mov", "name": SHOT + "_EditRef_v001", "track": "EditRef",
                   "frame_count": 60, "version_num": 1, "is_latest": True}
        other = {"kind": "mov", "name": SHOT + "_turntable", "track": "?",
                 "frame_count": 60, "version_num": -1, "is_latest": True}
        self.assertEqual(["EditRef", None], _assign([editref, other], self.STACK))


class StackTests(unittest.TestCase):
    def _names(self, existing, wanted):
        new = tracks.tracks_to_create(existing, wanted)
        return [name for name, _old in tracks.merged_stack(existing, new)]

    def test_missing_letters_go_below_the_previous_one(self):
        existing = ["EditRef", "EditRef", "cPlate", "bPlate", "aPlate"] + TOP
        self.assertEqual(
            ["EditRef", "EditRef", "fPlate", "ePlate", "dPlate",
             "cPlate", "bPlate", "aPlate"] + TOP,
            self._names(existing, ["fPlate"]))

    def test_denoised_track_belongs_to_its_letter(self):
        existing = ["EditRef", "Denoised_aPlate", "aPlate"] + TOP
        self.assertEqual(["EditRef", "bPlate", "Denoised_aPlate", "aPlate"] + TOP,
                         self._names(existing, ["bPlate"]))

    def test_timeline_without_plates(self):
        self.assertEqual(["EditRef", "bPlate", "aPlate", "_comp_", "BurnIn"],
                         self._names(["EditRef", "_comp_", "BurnIn"], ["bPlate"]))
        self.assertEqual(["aPlate"], self._names([], ["aPlate"]))

    def test_missing_aplate_goes_on_top_of_the_plates(self):
        self.assertEqual(["EditRef", "cPlate", "bPlate", "aPlate", "_comp_"],
                         self._names(["EditRef", "cPlate", "bPlate", "_comp_"], ["aPlate"]))

    def test_a_far_letter_does_not_create_a_wall_of_empty_tracks(self):
        existing = ["EditRef", "bPlate", "aPlate"] + TOP
        self.assertEqual(["xPlate"], tracks.tracks_to_create(existing, ["xPlate"]))

    def test_missing_task_tracks_go_where_the_real_timelines_have_them(self):
        full = ["EditRef", "aPlate", "_cleanup_", "_roto_", "_comp_", "BurnIn"]
        for gone in (["_comp_"], ["_roto_"], ["_cleanup_"], ["_comp_", "_roto_", "_cleanup_"]):
            existing = [n for n in full if n not in gone]
            self.assertEqual(full, self._names(existing, gone), gone)

    def test_review_track_stays_glued_to_its_task(self):
        self.assertEqual(["aPlate", "_roto_", "_compRev_", "_comp_", "BurnIn"],
                         self._names(["aPlate", "_compRev_", "_comp_", "BurnIn"], ["_roto_"]))
        self.assertEqual(["aPlate", "_roto_", "_compRev_", "_comp_", "BurnIn"],
                         self._names(["aPlate", "_roto_", "_compRev_", "BurnIn"], ["_comp_"]))

    def test_empty_timeline_gets_plates_and_tasks_in_order(self):
        self.assertEqual(["cPlate", "bPlate", "aPlate", "_dmp_", "_cg_", "_comp_"],
                         self._names([], ["_comp_", "cPlate", "_dmp_", "aPlate", "_cg_"]))

    def test_existing_task_track_is_not_created_again(self):
        self.assertEqual([], tracks.tracks_to_create(["aPlate", "_Comp_"], ["_comp_"]))

    def test_only_known_tracks_can_be_created(self):
        for name in ("dPlate", "_roto_", "EditRef"):
            self.assertTrue(tracks.can_create(name), name)
        for name in ("EditRefClean", "SeqRef", "REFS"):
            self.assertFalse(tracks.can_create(name), name)

    def test_missing_editref_goes_to_the_bottom_above_seqref(self):
        self.assertEqual(["EditRef", "bPlate", "aPlate", "_comp_"],
                         self._names(["aPlate", "_comp_"], ["EditRef", "bPlate"]))
        self.assertEqual(["SeqRef", "EditRef", "aPlate", "BurnIn"],
                         self._names(["SeqRef", "aPlate", "BurnIn"], ["EditRef"]))
        self.assertEqual(["EditRef", "aPlate", "_comp_"],
                         self._names([], ["_comp_", "EditRef", "aPlate"]))
        self.assertEqual([], tracks.tracks_to_create(["editRef", "aPlate"], ["EditRef"]))

    def test_nothing_to_create(self):
        self.assertEqual([], tracks.tracks_to_create(["aPlate"], ["APLATE"]))

    def test_keys_follow_their_track(self):
        stack = tracks.merged_stack(["EditRef", "aPlate", "_comp_"], ["bPlate"])
        self.assertEqual(
            {"EditRef||0": "EditRef||0", "bPlate||new": "bPlate||1",
             "aPlate||1": "aPlate||2", "_comp_||2": "_comp_||3"},
            tracks.remap_keys(stack))


class SharingTests(unittest.TestCase):
    def test_manual_choice_shares_only_if_it_fits(self):
        a, b, ball, chart = items = [
            _plate("aPlate", 100), _plate("bPlate", 90),
            _plate("ballPlate", 10), _plate("chartPlate", 5)]
        tracks.mark_plates(items)
        self.assertTrue(tracks.can_share([ball, chart], 100))
        self.assertTrue(tracks.can_share([b, ball], 100))
        self.assertFalse(tracks.can_share([b, ball, chart], 100))
        self.assertFalse(tracks.can_share([a, chart], 100))
        self.assertEqual([0, 10], tracks.pack_offsets([ball, chart]))

    def test_two_versions_of_a_lettered_plate_never_share(self):
        items = [_plate("aPlate", 100), _plate("bPlate", 20, 1, latest=False),
                 _plate("bPlate", 20, 2)]
        tracks.mark_plates(items)
        self.assertFalse(tracks.can_share(items[1:], 100))


class SamePlateTests(unittest.TestCase):
    STACK = ["EditRef", "aPlate"] + TOP

    def test_suffix_after_plate_makes_another_plate(self):
        items = [_plate("aPlate", 100), _plate("aPlate_denoise", 100, version=2)]
        self.assertEqual(["aPlate", "bPlate"], _assign(items, self.STACK))
        items = [_plate("plate_A", 240), _plate("plate_B", 200)]
        self.assertEqual(["aPlate", "bPlate"], _assign(items, self.STACK))

    def test_what_goes_only_to_the_bin(self):
        def mov(name, track=None):
            return {"kind": "mov", "name": SHOT + name, "track": track}
        exr = _plate("aPlate", 100)
        items = [exr, mov("_aPlate_v001_H264"), mov("_SeqRef_v001"), mov("_turntable", "?"),
                 mov("_bPlate_v001"), mov("_EditRef_v001", "EditRef")]
        self.assertEqual([False, True, True, True, False, False],
                         [tracks.goes_to_bin(it, items) for it in items])

    def test_versions_and_mov_proxies_are_the_same_plate(self):
        exr = _plate("aPlate", 100)
        proxy = dict(_plate("aPlate", 100, kind="mov"), name=SHOT + "_aPlate_v001_H264")
        self.assertTrue(tracks.same_plate(exr, _plate("aPlate", 90, version=2)))
        self.assertTrue(tracks.is_mov_proxy(proxy, [exr, proxy]))
        self.assertFalse(tracks.is_mov_proxy(proxy, [_plate("bPlate", 100), proxy]))
        self.assertEqual(["aPlate", None], _assign([exr, proxy], self.STACK))


class OwnTrackTests(unittest.TestCase):
    def test_named_track_with_a_letter(self):
        stack = ["EditRef", "Denoised_aPlate", "aPlate"] + TOP
        items = [_plate("aPlate", 100), _plate("denoised_aPlate", 100)]
        self.assertEqual(["aPlate", "Denoised_aPlate"], _assign(items, stack))

    def test_main_plate_without_letter_prefers_its_own_track(self):
        self.assertEqual(["fgPlate"], _assign(
            [_plate("FgPlate", 80)], ["EditRef", "bgPlate", "fgPlate"] + TOP))
        self.assertEqual(["aPlate"], _assign([_plate("FgPlate", 80)], ["EditRef"] + TOP))

    def test_exact_name_wins_over_other_case(self):
        ref = {"kind": "mov", "name": SHOT + "_EditRef_v001", "frame_count": 90,
               "track": "EditRef", "version_num": 1, "is_latest": True}
        self.assertEqual(["EditRef"], _assign([ref], ["editRef", "EditRef", "aPlate"]))


class UnknownLengthTests(unittest.TestCase):
    def test_unknown_aplate_does_not_cut_nor_share(self):
        items = [_plate("aPlate", None, kind="mov"), _plate("cbPlate", 17),
                 _plate("witnessPlate", None, kind="mov")]
        result = _assign(items, ["EditRef", "aPlate"] + TOP)
        self.assertEqual(0, tracks.plate_capacity(items))
        self.assertFalse([it for it in items if it.get("timeline_limit")])
        self.assertEqual(3, len(set(result)))


class RekeyTests(unittest.TestCase):
    OLD = ["EditRef", "bPlate", "aPlate", "_comp_"]
    NEW = ["EditRef", "cPlate", "bPlate", "aPlate", "_comp_"]

    def test_follows_the_track_after_another_window_imported(self):
        self.assertEqual("aPlate||3", tracks.rekey("aPlate||2", self.OLD, self.NEW))
        self.assertEqual("cPlate||1", tracks.rekey("cPlate||new", self.OLD, self.NEW))

    def test_undo_turns_it_back_into_a_suggestion(self):
        self.assertEqual("cPlate||new", tracks.rekey("cPlate||1", self.NEW, self.OLD))
        self.assertEqual("_roto_||new", tracks.rekey("_roto_||1", ["a", "_roto_"], self.OLD))

    def test_undo_of_a_task_track_and_bin_only(self):
        self.assertEqual("_comp_||new", tracks.rekey("_comp_||1", ["aPlate", "_comp_"], ["aPlate"]))
        self.assertIsNone(tracks.rekey("REFS||1", ["aPlate", "REFS"], ["aPlate"]))
        self.assertEqual(tracks.BIN_ONLY_KEY,
                         tracks.rekey(tracks.BIN_ONLY_KEY, ["aPlate"], ["bPlate", "aPlate"]))

    def test_repeated_names_keep_the_same_one(self):
        old, new = ["aPlate", "x", "aPlate"], ["bPlate", "aPlate", "x", "aPlate"]
        self.assertEqual("aPlate||1", tracks.rekey("aPlate||0", old, new))
        self.assertEqual("aPlate||3", tracks.rekey("aPlate||2", old, new))


if __name__ == "__main__":
    unittest.main()
