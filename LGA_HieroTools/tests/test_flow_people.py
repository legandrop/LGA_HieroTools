# -*- coding: utf-8 -*-
"""
Busqueda de personas en Flow (LGA_NKS_Flow_People y quienes la usan).

El Flow simulado hace lo que se vio con una cuenta que no puede leer el mail de
los demas: ignora la condicion por ese campo, devuelve a todos (primero la cuenta
de plantilla) y no trae el dato. Cero llamadas de red.
"""

import ast
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_ROOT), str(_ROOT / "LGA_NKS_Shared"), str(_ROOT / "tests")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import LGA_NKS_Shared.LGA_NKS_Flow_People as people
from fake_flow import FakeShotgun, seeded_flow


def _person(uid, name, email="", login="", status="act", **extra):
    return dict(
        {
            "type": "HumanUser", "id": uid, "name": name, "firstname": name.split()[0],
            "email": email, "login": login, "sg_status_list": status, "projects": [],
        },
        **extra,
    )


TEMPLATE = _person(3, "Template User", "template@example.com", "template_user")
ANA = _person(60, "Ana Artista", "ana@example.com", "ana")
BETO = _person(61, "Beto Artista", "beto@example.com", "beto")


class _RestrictedShotgun(FakeShotgun):
    """Flow para una cuenta que no ve `hidden`: el filtro se ignora y el dato no vuelve."""

    hidden = ("email", "login")
    blank = False  # True: el campo vuelve, vacio

    def find(self, entity, filters, fields=None):
        if entity != "HumanUser":
            return super().find(entity, filters, fields)
        rows = super().find(entity, [f for f in filters if f[0] not in self.hidden], fields)
        for row in rows:
            for field in self.hidden:
                row.pop(field, None)
                if self.blank:
                    row[field] = None
        return rows


def _flow(cls=FakeShotgun, users=(TEMPLATE, ANA, BETO)):
    base = seeded_flow()
    return cls(
        projects=base.projects, shots=base.shots, tasks=base.tasks, versions=base.versions,
        steps=base.steps, sequences=base.sequences, users=[dict(u) for u in users],
    )


class FlowPeopleTests(unittest.TestCase):
    def _find(self, sg, **who):
        found = people.find_person(sg, **who)
        return found and found["id"]

    WHO = {"email": "ana@example.com", "login": "ana", "name": "Ana Artista"}

    # --- la busqueda ---------------------------------------------------
    def test_normal(self):
        self.assertEqual(self._find(_flow(), **self.WHO), 60)
        self.assertEqual(self._find(_flow(), email="ana@example.com"), 60)
        self.assertEqual(self._find(_flow(), login="beto"), 61)

    def test_mail_que_no_se_puede_ver(self):
        for blank in (False, True):
            sg = _flow(_RestrictedShotgun)
            sg.blank = blank
            self.assertEqual(self._find(sg, **self.WHO), 60)
            # Sin nombre no hay con que comprobar: nadie, nunca el primero.
            self.assertIsNone(self._find(sg, email="ana@example.com", login="ana"))

    def test_mail_oculto_pero_login_visible(self):
        sg = _flow(_RestrictedShotgun)
        sg.hidden = ("email",)
        self.assertEqual(self._find(sg, email="ana@example.com", login="ana"), 60)

    def test_una_fila_con_otro_mail_no_vale(self):
        sg = _flow()
        sg.find = lambda *a, **k: [dict(TEMPLATE), dict(BETO)]
        self.assertIsNone(self._find(sg, **self.WHO))

    def test_sin_mayusculas(self):
        sg = _flow()
        sg.find = lambda *a, **k: [dict(ANA, email="Ana@Example.com")]
        self.assertEqual(self._find(sg, email="ANA@example.com "), 60)

    def test_homonimos(self):
        twin = _person(62, "Ana Artista", "otra.ana@example.com", "ana2")
        users = (TEMPLATE, ANA, twin)
        self.assertEqual(self._find(_flow(users=users), **self.WHO), 60)
        self.assertIsNone(self._find(_flow(_RestrictedShotgun, users), **self.WHO))
        # Si el otro homonimo esta deshabilitado, ya no hay duda.
        users = (TEMPLATE, ANA, dict(twin, sg_status_list="dis"))
        self.assertEqual(self._find(_flow(_RestrictedShotgun, users), **self.WHO), 60)

    def test_deshabilitado(self):
        users = (TEMPLATE, dict(ANA, sg_status_list="dis"))
        for cls in (FakeShotgun, _RestrictedShotgun):
            self.assertIsNone(self._find(_flow(cls, users), **self.WHO))

    def test_nadie(self):
        for cls in (FakeShotgun, _RestrictedShotgun):
            self.assertIsNone(self._find(_flow(cls), email="nadie@example.com", login="nadie", name="Nadie Nunca"))
            self.assertIsNone(self._find(_flow(cls)))

    def test_cuentas_que_no_son_personas(self):
        for cls in (FakeShotgun, _RestrictedShotgun):
            self.assertIsNone(self._find(_flow(cls), email=TEMPLATE["email"], login=TEMPLATE["login"], name="template user"))

    # --- los paneles ---------------------------------------------------
    def _from_source(self, path, name, **scope):
        """Una funcion suelta del archivo: el modulo entero necesita Hiero y Qt."""
        tree = ast.parse((_ROOT / path).read_text(encoding="utf-8"))
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
        scope.update(find_person=people.find_person, own_firstname=people.own_firstname, debug_print=lambda *_: None)
        exec(compile(ast.Module(body=[node], type_ignores=[]), path, "exec"), scope)
        return scope[name]

    def test_paneles(self):
        resolve = self._from_source("LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py", "resolve_reviewer_ids", REVIEWER_KEY_TO_NAME={"ana": "Ana Artista", "beto": "Beto Artista"})
        assign = self._from_source("LGA_NKS_Assignee_Panel_py/LGA_NKS_Flow_Assign_Assignee.py", "find_user_by_name")
        author = self._from_source("LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push_connector.py", "get_author_firstname")
        sg = _flow()
        self.assertEqual(resolve(sg, {"ana": True, "beto": False}), [{"type": "HumanUser", "id": 60}])
        self.assertEqual(assign(SimpleNamespace(sg=sg), "Ana Artista")["id"], 60)
        for hidden in (("login",), ("email",)):
            sg = _flow(_RestrictedShotgun)
            sg.hidden = hidden
            me = SimpleNamespace(sg=sg, login="beto", _author_firstname=None)
            self.assertEqual(author(me), "" if hidden == ("login",) else "Beto")
        sg = _flow()
        sg.find = lambda *a, **k: [dict(TEMPLATE), dict(ANA, sg_status_list="dis")]
        self.assertEqual(resolve(sg, {"ana": True}), [])
        self.assertIsNone(assign(SimpleNamespace(sg=sg), "Ana Artista"))


if __name__ == "__main__":
    unittest.main()
