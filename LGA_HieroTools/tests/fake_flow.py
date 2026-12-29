"""Un Flow simulado, en memoria: guarda lo que se escribe y no usa la red."""

import os


class FakeShotgun:
    def __init__(self, *, projects=None, shots=None, tasks=None, versions=None, users=None, steps=None, sequences=None):
        self.projects = list(projects or [])
        self.shots = list(shots or [])
        self.tasks = list(tasks or [])
        self.versions = list(versions or [])
        self.users = list(users or [])
        self.steps = list(steps or [])
        self.sequences = list(sequences or [])
        self.notes = []
        self.updates = []
        self.creates = []
        self.deletes = []
        self.uploads = []
        self.thumbnails = []
        self._next_id = 9000

    def _new_id(self):
        self._next_id += 1
        return self._next_id

    def _table(self, entity):
        return {
            "Project": self.projects,
            "Shot": self.shots,
            "Task": self.tasks,
            "Version": self.versions,
            "HumanUser": self.users,
            "Step": self.steps,
            "Sequence": self.sequences,
            "Note": self.notes,
        }.get(entity, [])

    def _matches(self, row, filters):
        for field, op, val in filters or []:
            if op != "is":
                return False
            actual = row.get(field)
            if isinstance(val, dict) and "id" in val:
                if not isinstance(actual, dict) or actual.get("id") != val.get("id"):
                    return False
            else:
                if actual != val:
                    return False
        return True

    def find(self, entity, filters, fields=None):
        return [dict(r) for r in self._table(entity) if self._matches(r, filters)]

    def find_one(self, entity, filters, fields=None):
        rows = self.find(entity, filters, fields)
        return rows[0] if rows else None

    def create(self, entity, data):
        row = dict(data)
        row["id"] = self._new_id()
        row["type"] = entity
        self._table(entity).append(row)
        self.creates.append((entity, dict(data), row["id"]))
        return row

    def update(self, entity, entity_id, data):
        self.updates.append((entity, int(entity_id), dict(data)))
        for row in self._table(entity):
            if int(row.get("id") or 0) == int(entity_id):
                row.update(data)
                return dict(row)
        return {"id": int(entity_id), **data}

    def delete(self, entity, entity_id):
        self.deletes.append((entity, int(entity_id)))
        tbl = self._table(entity)
        for i, row in enumerate(tbl):
            if int(row.get("id") or 0) == int(entity_id):
                tbl.pop(i)
                return True
        return False

    def upload(self, entity, entity_id, path, field_name=None, display_name=None):
        assert os.path.isfile(path), f"Missing upload file: {path}"
        self.uploads.append((entity, int(entity_id), path, field_name, display_name))
        return 1

    def upload_thumbnail(self, entity, entity_id, path):
        assert os.path.isfile(path), f"Missing thumbnail file: {path}"
        self.thumbnails.append((entity, int(entity_id), path))
        return 1


def seeded_flow():
    proj = {"type": "Project", "id": 10, "name": "PROJA", "users": []}
    seq = {"type": "Sequence", "id": 20, "code": "101", "project": {"type": "Project", "id": 10}}
    shot = {
        "type": "Shot",
        "id": 30,
        "code": "PROJA_101_010",
        "description": "old desc",
        "sg_status_list": "ip",
        "sg_prioridad": None,
        "sg_sequence": {"type": "Sequence", "id": 20},
        "project": {"type": "Project", "id": 10},
    }
    task = {
        "type": "Task",
        "id": 40,
        "content": "Comp",
        "sg_status_list": "wip",
        "task_assignees": [],
        "task_reviewers": [],
        "entity": {"type": "Shot", "id": 30},
        "project": {"type": "Project", "id": 10},
    }
    ver = {
        "type": "Version",
        "id": 50,
        "code": "PROJA_101_010_comp_v003",
        "sg_status_list": "rev",
        "entity": {"type": "Shot", "id": 30},
        "sg_task": {"type": "Task", "id": 40},
        "project": {"type": "Project", "id": 10},
    }
    user = {
        "type": "HumanUser",
        "id": 60,
        "name": "Legacy Artist",
        "email": "legacy@wanka.tv",
        "login": "legacy",
        "sg_status_list": "act",
        "projects": [],
    }
    step = {"type": "Step", "id": 70, "short_name": "cmp"}
    return FakeShotgun(
        projects=[proj],
        sequences=[seq],
        shots=[shot],
        tasks=[task],
        versions=[ver],
        users=[user],
        steps=[step],
    )
