# -*- coding: utf-8 -*-
"""
____________________________________________________________________

  LGA_NKS_Flow_People v1.00 | Lega

  Busca personas en Flow y comprueba que la fila sea la pedida.

  Una cuenta de Flow puede no tener permiso para leer un campo de los demas,
  como el mail. En ese caso Flow no da error: ignora esa condicion y devuelve
  a todos, empezando por la cuenta mas vieja, que es la de plantilla. Por eso
  nunca se toma la primera fila: vale solo si trae el dato y es el buscado.

  No importa Hiero ni Qt y no escribe nada.

  v1.00: find_person() (mail, login y nombre exacto) y own_firstname().
____________________________________________________________________
"""

from typing import Any, Dict, Iterable, List, Optional

PERSON_FIELDS = ("id", "name", "email", "login", "sg_status_list")
# Cuentas que trae Flow y que no son de nadie.
NOT_PEOPLE = {"template user", "shotgrid support", "shotgun support"}


def _norm(value: Any) -> str:
    return str(value or "").strip().lower()


def _active_people(rows: Any) -> List[Dict[str, Any]]:
    """Filas de personas habilitadas, sin repetidas."""
    people: Dict[int, Dict[str, Any]] = {}
    for row in rows or []:
        if not isinstance(row, dict) or row.get("id") is None:
            continue
        if row.get("sg_status_list") == "dis" or _norm(row.get("name")) in NOT_PEOPLE:
            continue
        people.setdefault(int(row["id"]), row)
    return list(people.values())


def find_person(
    sg: Any,
    *,
    email: str = "",
    login: str = "",
    name: str = "",
    extra_fields: Iterable[str] = (),
) -> Optional[Dict[str, Any]]:
    """La persona de Flow que coincide de verdad, o None si no hay una sola.

    Prueba por mail, despues por login y al final por nombre exacto. Si una
    busqueda no se puede comprobar o deja mas de un candidato, no elige.
    """
    fields = list(dict.fromkeys(list(PERSON_FIELDS) + list(extra_fields)))
    for field, wanted in (("email", email), ("login", login), ("name", name)):
        clean = str(wanted or "").strip()
        if not clean:
            continue
        rows = sg.find("HumanUser", [[field, "is", clean]], fields)
        found = [r for r in _active_people(rows) if _norm(r.get(field)) == _norm(clean)]
        if field == "name" and _norm(email):
            # Homonimo: se ve su mail y es otro.
            found = [r for r in found if _norm(r.get("email")) in ("", _norm(email))]
        if len(found) == 1:
            return found[0]
    return None


def own_firstname(sg: Any, login: str) -> str:
    """Nombre de pila de la cuenta con la que se entro a Flow ("" si no se sabe).

    Es solo para el asunto de la nota. Una unica fila sin el login a la vista
    vale: si Flow hubiera ignorado la condicion, vendrian todos.
    """
    if not str(login or "").strip():
        return ""
    rows = sg.find("HumanUser", [["login", "is", login]], ["firstname", "name", "login"]) or []
    people = _active_people(rows)
    match = [r for r in people if _norm(r.get("login")) == _norm(login)]
    if not match and len(rows) == 1 and people and not _norm(people[0].get("login")):
        match = people
    if len(match) != 1:
        return ""
    firstname = str(match[0].get("firstname") or "").strip()
    return firstname or (str(match[0].get("name") or "").split() or [""])[0]
