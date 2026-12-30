"""Versiones de una misma task con y sin vendor en el nombre del render."""

import os
import sys
from tempfile import TemporaryDirectory

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(CURRENT_DIR))

from LGA_NKS_VersionScan import sibling_names  # noqa: E402


def _names(root, shot, folders, active):
    """Nombres que se buscan ademas del propio, desde la secuencia `active`."""
    publish = os.path.join(root, shot, "Comp", "4_publish")
    for folder in folders:
        os.makedirs(os.path.join(publish, folder))
    path = "%s/%s/%s_%%04d.exr" % (publish, active, active)
    found = sibling_names(path)
    for item in found:
        folder, name = item.split("/")[-2:]
        assert name == folder + "_%04d.exr", item
    return [item.split("/")[-2] for item in found]


def main():
    A, B = "PROJB_010_020", "PROJA_1001_0100_VEN"
    cases = [
        # Desde el v000 sin vendor se llega al del vendor, y al reves.
        (A, [A + "_comp_v000", A + "_VEN_comp_v001"], A + "_comp_v000", [A + "_VEN_comp_v000"]),
        (A, [A + "_comp_v000", A + "_VEN_comp_v001"], A + "_VEN_comp_v001", [A + "_comp_v001"]),
        # Dos vendors: no se elige ninguno, ni se pasa de uno al otro.
        (A, [A + "_comp_v000", A + "_VEN_comp_v001", A + "_NOR_comp_v002"], A + "_comp_v000", []),
        (A, [A + "_VEN_comp_v001", A + "_NOR_comp_v002"], A + "_VEN_comp_v001", []),
        # La v000 lleva el codigo del estudio: desde ella se llega al que haya.
        (A, [A + "_VEN_comp_v000", A + "_NOR_comp_v001"], A + "_VEN_comp_v000", [A + "_NOR_comp_v000"]),
        (A, [A + "_VEN_comp_v000", A + "_VEN_comp_v001"], A + "_VEN_comp_v000", []),
        (A, [A + "_VEN_comp_v000", A + "_comp_v001"], A + "_VEN_comp_v000", [A + "_comp_v000"]),
        # Otra task no cuenta.
        (A, [A + "_comp_v000", A + "_VEN_roto_v001"], A + "_comp_v000", []),
        # Vendor en el shot: no hay nada que sumar.
        (B, [B + "_comp_v001", B + "_comp_v002"], B + "_comp_v001", []),
        # Shot con descripcion.
        (A + "_Desc", [A + "_Desc_comp_v001", A + "_Desc_VEN_comp_v002"], A + "_Desc_comp_v001",
         [A + "_Desc_VEN_comp_v001"]),
        # Plates: no son una task de render.
        (A, [A + "_aPlate_v001"], A + "_aPlate_v001", []),
    ]
    for shot, folders, active, expected in cases:
        with TemporaryDirectory() as root:
            got = _names(root.replace("\\", "/"), shot, folders, active)
            assert got == expected, (active, folders, got, expected)

    with TemporaryDirectory() as root:
        review = os.path.join(root, A, "Comp", "3_review")
        os.makedirs(review)
        for name in (A + "_comp_v016.mov", A + "_VEN_comp_v021.mov"):
            open(os.path.join(review, name), "w").close()
        got = sibling_names(os.path.join(review, A + "_comp_v016.mov"))
        assert [os.path.basename(x) for x in got] == [A + "_VEN_comp_v016.mov"], got
    assert sibling_names("") == []
    print("OK")


if __name__ == "__main__":
    main()
