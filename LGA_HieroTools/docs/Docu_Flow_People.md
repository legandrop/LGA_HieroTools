# Buscar personas en Flow

## Por qué existe

Una cuenta de Flow puede no tener permiso para leer el mail de los demás. En ese caso `sg.find("HumanUser", [["email", "is", ...]])` no falla: Flow ignora la condición y devuelve a todos, empezando por la cuenta más vieja, que es la de plantilla. Tomar la primera fila manda la nota a esa cuenta. Con una cuenta de administrador no se nota.

Sólo importa donde todavía se escribe en Flow: el proyecto client que sigue ahí ([Docu_Backend_por_Proyecto.md](Docu_Backend_por_Proyecto.md)).

## La regla

Toda búsqueda de personas pasa por `find_person()`:

- Prueba por mail, después por login y al final por nombre exacto. Una fila vale sólo si trae ese dato y coincide, sin distinguir mayúsculas.
- Si queda más de un candidato, no elige. Un homónimo con otro mail a la vista se descarta.
- Nunca devuelve una cuenta deshabilitada ni una de `NOT_PEOPLE`.

`own_firstname()` resuelve el nombre de pila de la cuenta que entró, para el asunto de la nota.

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_Flow_People.py`: `find_person()`, `own_firstname()`, `NOT_PEOPLE`. Import: `from LGA_NKS_Shared.LGA_NKS_Flow_People import find_person, own_firstname`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push_connector.py`: `get_author_firstname()`.
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py`: `resolve_reviewer_ids()`.
- `LGA_HieroTools/LGA_NKS_Assignee_Panel_py/LGA_NKS_Flow_Assign_Assignee.py`: `ShotGridManager.find_user_by_name()`.
- Pruebas: `LGA_HieroTools/tests/test_flow_people.py`, con el Flow simulado de `LGA_HieroTools/tests/fake_flow.py`.
