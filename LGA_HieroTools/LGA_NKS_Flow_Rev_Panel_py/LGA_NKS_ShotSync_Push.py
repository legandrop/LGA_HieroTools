"""
____________________________________________________________________

  LGA_NKS_ShotSync_Push v1.03 | Lega

  Ejecutor de operaciones de Flow Push para el backend `ShotSync`
  (`ShotSync.exe --cmd` y `--upload-file`), sin `shotgun_api3`.

  Devuelve exactamente el mismo contrato de diccionarios que
  `LGA_NKS_Flow_Push_connector.py` espera en `LGA_NKS_Flow_Push.py`.

  v1.03: El resultado sin Version lleva error_code = version_not_found.
  v1.02: Informa el numero de la nota creada (applied["note_id"]).
  v1.01: _extract_version_number toma el ultimo _vN; _filter_versions soporta
         _cmp_ y TASK_NAME_ALIASES; _pick_version no salta al listado sin
         filtrar si el stream ya tenia versiones y valida expected_code en
         coincidencia unica.
  v1.00: Implementacion inicial.
____________________________________________________________________
"""

import mimetypes
import os
import re
from typing import Any, Dict, List, Optional, Tuple

from LGA_NKS_Shared.LGA_NKS_Flow_NamingUtils import (
    TASK_NAME_ALIASES,
    clean_base_name,
    extract_project_name,
    extract_project_name_from_path,
    extract_shot_code,
    extract_task_name,
    normalize_task_name,
)
try:
    from LGA_NKS_Shared.LGA_NKS_GetClip import CG_TASK_NAME
except ImportError:
    CG_TASK_NAME = "cg"
from LGA_NKS_Shared.LGA_NKS_Flow_Status_Config import (
    get_status_translation,
    is_note_capable,
)
from LGA_NKS_Shared.LGA_NKS_Slate_Config import (
    DELIVERY_QUEUE_CODES,
    VERSION_SUBMISSION_FIELDS,
)
from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import (
    ShotSyncCliError,
    find_shot_and_tasks as sp_find_shot_and_tasks,
    list_versions_for_task as sp_list_versions_for_task,
    run_command as sp_run_command,
    upload_file as sp_upload_file,
)


AMBIGUOUS_SUBMISSION_ERROR = (
    "ShotSync has more than one Version with this number and none matches the clip "
    "name exactly. Nothing was saved."
)
STALE_SUBMISSION_HINT = (
    "Nothing was saved. Ctrl+Alt+Click again: the window will read ShotSync directly."
)

# Mapeo entre columnas Flow/PipeSync y campos de ShotReview `version.update`
_FLOW_TO_SHOTREVIEW_SUBMISSION = {
    "sg_submitting_for": "submitting_for",
    "sg_media_color": "media_color",
    "sg_submission_note": "submission_note",
}


def _extract_version_number(code: str) -> Optional[int]:
    matches = re.findall(r"_v(\d+)", str(code or ""), re.IGNORECASE)
    if matches:
        try:
            return int(matches[-1])
        except ValueError:
            return None
    return None


def _extract_frame_number_from_path(image_path: str) -> Optional[int]:
    try:
        filename = os.path.basename(image_path)
        stem = os.path.splitext(filename)[0]
        match = re.search(r"_(\d{4})(?:_\d+)?$", stem)
        if not match:
            match = re.search(r"_(\d+)(?:_\d+)?$", stem)
        if match:
            return int(match.group(1))
    except Exception:
        pass
    return None


def _parse_clip_context(base_name: str, original_file_name: Optional[str], file_path: Optional[str]):
    base_for_detection = base_name or ""
    if original_file_name:
        version_matches = re.findall(r"_v(\d+)", str(original_file_name), re.IGNORECASE)
        if version_matches and not any(
            part.lower().startswith("v") and part[1:].isdigit()
            for part in base_for_detection.split("_")
        ):
            base_for_detection = f"{base_for_detection}_v{version_matches[-1]}"

    project_name = extract_project_name_from_path(file_path) if file_path else None
    if not project_name:
        project_name = extract_project_name(base_for_detection)
    shot_code = extract_shot_code(base_for_detection)
    extracted_task = extract_task_name(base_for_detection or base_name)
    task_name = normalize_task_name(extracted_task) if extracted_task else "comp"
    version_token = (
        extracted_task.lower()
        if (task_name == CG_TASK_NAME and extracted_task)
        else task_name
    )
    return {
        "base_for_detection": base_for_detection,
        "project_name": project_name,
        "shot_code": shot_code,
        "extracted_task": extracted_task,
        "task_name": task_name,
        "version_token": version_token,
    }


def _task_filter_tokens(token: Optional[str]) -> List[str]:
    norm = str(token or "").strip().lower()
    if not norm:
        return []
    canonical = str(TASK_NAME_ALIASES.get(norm, norm)).strip().lower()
    tokens: List[str] = []
    for candidate in (norm, canonical):
        tok = f"_{candidate}_"
        if tok not in tokens:
            tokens.append(tok)
    if canonical == "comp" and "_cmp_" not in tokens:
        tokens.append("_cmp_")
    for alias, target in (TASK_NAME_ALIASES or {}).items():
        if str(target).strip().lower() == canonical:
            tok = f"_{str(alias).strip().lower()}_"
            if tok not in tokens:
                tokens.append(tok)
    return tokens


def _filter_versions(versions: List[Dict[str, Any]], token: Optional[str]) -> List[Dict[str, Any]]:
    raw = list(versions or [])
    tokens = _task_filter_tokens(token)
    if not tokens:
        return raw
    filtered = [
        v for v in raw
        if any(tok in str(v.get("code") or "").lower() for tok in tokens)
    ]
    return filtered if filtered else raw


def _normalize_version_stem(code: str) -> str:
    cleaned = clean_base_name(str(code or "").strip())
    return re.sub(r"_v\d+$", "", cleaned, flags=re.IGNORECASE).strip().lower()


def _pick_version(
    versions: List[Dict[str, Any]],
    target_num: Optional[int],
    token: Optional[str],
    expected_code: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[str], Optional[str]]:
    candidates = _filter_versions(versions, token)
    # _filter_versions solo vuelve al conjunto completo cuando el token no
    # matcheo ninguna version. Si el stream filtrado ya tiene versiones, no se
    # salta a versiones de otro stream si falta target_num.
    if target_num is not None:
        matches = [
            v for v in candidates
            if _extract_version_number(v.get("code") or "") == int(target_num)
        ]
    else:
        with_num = []
        for v in candidates:
            num = _extract_version_number(v.get("code") or "")
            if num is not None:
                with_num.append((num, v))
        if not with_num:
            return None, None, None
        max_num = max(num for num, _ in with_num)
        matches = [v for num, v in with_num if num == max_num]

    if not matches:
        return None, None, None

    if len(matches) == 1:
        chosen = matches[0]
        chosen_code = str(chosen.get("code") or "")
        num = _extract_version_number(chosen_code)
        warning = None
        if expected_code:
            exp_stem = _normalize_version_stem(expected_code)
            chosen_stem = _normalize_version_stem(chosen_code)
            if exp_stem and chosen_stem and chosen_stem != exp_stem:
                warning = (
                    f"La versión encontrada en ShotSync ('{chosen_code}') no coincide "
                    f"con el código esperado ('{expected_code}')."
                )
        return chosen, (f"{num:03d}" if num is not None else None), warning

    if expected_code:
        clean_expected = _normalize_version_stem(expected_code)
        expected_low = str(expected_code).strip().lower()
        for v in matches:
            v_code = str(v.get("code") or "")
            code_clean = _normalize_version_stem(v_code)
            if code_clean == clean_expected or v_code.strip().lower() == expected_low:
                num = _extract_version_number(v_code)
                return v, (f"{num:03d}" if num is not None else None), None

    chosen = matches[0]
    num = _extract_version_number(chosen.get("code") or "")
    warning = (
        f"ShotSync tiene {len(matches)} versiones candidatas ({', '.join(str(m.get('code')) for m in matches[:4])}) "
        f"y ninguna coincide exactamente con '{expected_code or ''}'; se usó '{chosen.get('code')}'."
    )
    return chosen, (f"{num:03d}" if num is not None else None), warning


def _version_submission_fields(version: Dict[str, Any]) -> Dict[str, str]:
    out = {}
    for flow_key in VERSION_SUBMISSION_FIELDS:
        sr_key = _FLOW_TO_SHOTREVIEW_SUBMISSION.get(flow_key, flow_key)
        val = version.get(flow_key)
        if val is None:
            val = version.get(sr_key)
        out[flow_key] = str(val or "")
    return out


def _submission_stale_reason(task_obj, version_obj, expected, submission_only):
    current_status = task_obj.get("sg_status_list") if task_obj else None
    if (
        not submission_only
        and current_status in DELIVERY_QUEUE_CODES
        and current_status != (expected.get("task_status") or None)
    ):
        return (
            f"The task is already in the delivery queue in ShotSync ('{current_status}'), "
            f"but ShotSync hadn't synced it yet. {STALE_SUBMISSION_HINT}"
        )
    live_fields = _version_submission_fields(version_obj)
    shown = expected.get("fields") or {}
    for name in VERSION_SUBMISSION_FIELDS:
        if (live_fields.get(name) or "").strip() != (shown.get(name) or "").strip():
            return (
                "The submission note changed in ShotSync after the dialog opened "
                f"(someone else saved it). {STALE_SUBMISSION_HINT}"
            )
    return None


def _build_note_recipients(version_obj: Dict[str, Any], task_obj: Dict[str, Any]) -> List[int]:
    ids: List[int] = []
    for candidate in (
        version_obj.get("created_by_person_id"),
        version_obj.get("person_id"),
        version_obj.get("user_id"),
    ):
        if candidate is not None:
            try:
                pid = int(candidate)
                if pid > 0 and pid not in ids:
                    ids.append(pid)
            except (TypeError, ValueError):
                pass
    for person in task_obj.get("task_assignees") or []:
        if isinstance(person, dict) and person.get("id"):
            pid = int(person["id"])
            if pid > 0 and pid not in ids:
                ids.append(pid)
    return ids


def _build_reverse_recipients(
    version_obj: Optional[Dict[str, Any]],
    task_obj: Optional[Dict[str, Any]],
    inspect_data: Optional[Dict[str, Any]],
) -> List[Dict[str, str]]:
    people_by_id = {
        int(p["id"]): p
        for p in ((inspect_data or {}).get("people") or [])
        if isinstance(p, dict) and p.get("id") is not None
    }
    recipients: List[Dict[str, str]] = []
    seen = set()

    def _add(entry: Optional[Dict[str, Any]]) -> None:
        if not isinstance(entry, dict):
            return
        email = str(entry.get("email") or "").strip()
        login = str(entry.get("login") or "").strip()
        name = str(entry.get("name") or "").strip()
        key = (email.lower(), login.lower(), name.lower())
        if not any(key) or key in seen:
            return
        seen.add(key)
        recipients.append({"email": email, "login": login, "name": name})

    if isinstance(version_obj, dict):
        for candidate in (
            version_obj.get("created_by_person_id"),
            version_obj.get("person_id"),
            version_obj.get("user_id"),
        ):
            if candidate is not None:
                try:
                    pid = int(candidate)
                except (TypeError, ValueError):
                    continue
                if pid in people_by_id:
                    _add(people_by_id[pid])

    if isinstance(task_obj, dict):
        for person in task_obj.get("task_assignees") or []:
            _add(person)

    return recipients


def _build_reverse_meta(
    *,
    project_name: str,
    shot_code: str,
    task_obj: Dict[str, Any],
    fallback_task_name: str,
    specific_version: Optional[Dict[str, Any]],
    inspect_data: Optional[Dict[str, Any]],
    sg_status: Optional[str],
    version_status: Optional[str],
    submission: Optional[Dict[str, Any]],
    submission_only: bool,
    message: Any,
    note_applied: bool = False,
) -> Dict[str, Any]:
    return {
        "project_name": str(project_name or ""),
        "shot_code": str(shot_code or ""),
        "task_name": str(task_obj.get("content") or fallback_task_name or ""),
        "version_code": str(specific_version.get("code") or "") if isinstance(specific_version, dict) else "",
        "sg_status": None if submission_only else sg_status,
        "version_status": version_status,
        "submission": dict(submission) if isinstance(submission, dict) else None,
        "submission_only": bool(submission_only),
        "message": message,
        "note_applied": bool(note_applied),
        "recipients": _build_reverse_recipients(specific_version, task_obj, inspect_data),
    }


def _upload_note_attachments(
    project_id: int,
    version_id: int,
    review_images: List[str],
    extra_images: List[str],
    context: str,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    attachments: List[Dict[str, Any]] = []
    errors: List[str] = []

    def _upload_one(path: str, is_review: bool) -> None:
        if not path or not os.path.isfile(path):
            errors.append(f"la imagen ya no existe en disco: {os.path.basename(str(path or ''))}")
            return
        frame_num = _extract_frame_number_from_path(path) if is_review else None
        ext = os.path.splitext(path)[1] or ".jpg"
        mime_type = mimetypes.guess_type(path)[0] or "image/jpeg"
        filename = (
            f"annot_version_{version_id}.{frame_num:04d}{ext}"
            if (is_review and frame_num is not None)
            else os.path.basename(path)
        )
        try:
            res = sp_upload_file(
                path,
                "attachment",
                payload={"project_id": int(project_id)},
                context=context,
            )
            data = res.get("data") if isinstance(res.get("data"), dict) else {}
            r2_key = str(
                data.get("r2_key")
                or data.get("media_key")
                or res.get("media_key")
                or ""
            ).strip()
            if not r2_key:
                errors.append(f"ShotSync no devolvio r2_key para {filename}")
                return
            att: Dict[str, Any] = {
                "r2_key": r2_key,
                "filename": filename,
                "content_type": mime_type,
            }
            if data.get("thumb_key"):
                att["thumb_key"] = data["thumb_key"]
            if frame_num is not None:
                att["frame_number"] = int(frame_num)
            attachments.append(att)
        except Exception as exc:
            errors.append(str(exc))

    for p in review_images or []:
        _upload_one(p, is_review=True)
    for p in extra_images or []:
        _upload_one(p, is_review=False)
    return attachments, errors


def _list_versions_operation(kwargs: Dict[str, Any], context: str) -> Dict[str, Any]:
    parsed = _parse_clip_context(
        kwargs.get("base_name", ""),
        kwargs.get("original_file_name"),
        kwargs.get("file_path"),
    )
    project, shot, tasks, inspect_data = sp_find_shot_and_tasks(
        parsed["project_name"], parsed["shot_code"], context=context
    )
    if not shot:
        return {
            "success": False,
            "error": f"No se encontró el shot {parsed['shot_code']} en proyecto {parsed['project_name']}",
        }

    task_obj = next(
        (t for t in tasks if (t.get("content") or "").lower() == parsed["task_name"]),
        None,
    )
    if not task_obj:
        return {
            "success": False,
            "error": f"No se encontró la tarea {parsed['task_name']} en ShotSync.",
        }

    raw_versions = sp_list_versions_for_task(int(task_obj["id"]), context=context)
    filtered = _filter_versions(raw_versions, parsed["version_token"])
    out = []
    for v in filtered:
        code = str(v.get("code") or "")
        ver_num = _extract_version_number(code)
        if ver_num is None:
            continue
        out.append(
            {
                "id": v.get("id"),
                "code": code,
                "version_number": ver_num,
                "version_label": f"v{ver_num:03d}",
                "user_name": str(
                    v.get("created_by_name")
                    or v.get("user_name")
                    or v.get("artist_name")
                    or "Desconocido"
                ),
                "created_at": str(v.get("created_at") or ""),
            }
        )
    out.sort(key=lambda item: item.get("version_number", -1), reverse=True)
    return {
        "success": True,
        "versions": out,
        "task_name": parsed["task_name"],
        "shot_id": shot["id"],
        "project_id": project["id"] if project else None,
    }


def _read_submission_operation(kwargs: Dict[str, Any], context: str) -> Dict[str, Any]:
    parsed = _parse_clip_context(
        kwargs.get("base_name", ""),
        kwargs.get("original_file_name"),
        kwargs.get("file_path"),
    )
    version_num = _extract_version_number(parsed["base_for_detection"])
    if version_num is None:
        return {
            "success": False,
            "error": f"No se encontró número de versión en '{parsed['base_for_detection']}'",
        }
    _project, shot, tasks, _inspect = sp_find_shot_and_tasks(
        parsed["project_name"], parsed["shot_code"], context=context
    )
    if not shot:
        return {
            "success": False,
            "error": f"No se encontró el shot {parsed['shot_code']} en el proyecto {parsed['project_name']}",
        }
    task_obj = next(
        (t for t in tasks if (t.get("content") or "").lower() == parsed["task_name"]),
        None,
    )
    if not task_obj:
        return {
            "success": False,
            "error": f"No se encontró la tarea '{parsed['task_name']}' del shot {parsed['shot_code']}",
        }

    raw_versions = sp_list_versions_for_task(int(task_obj["id"]), context=context)
    version, _num_str, warning = _pick_version(
        raw_versions,
        version_num,
        parsed["version_token"],
        expected_code=parsed["base_for_detection"],
    )
    if not version:
        return {
            "success": False,
            "error": (
                f"No se encontró en ShotSync la versión v{version_num:03d} de la task "
                f"'{parsed['task_name']}' del shot {parsed['shot_code']}"
            ),
        }
    if warning:
        return {"success": False, "error": AMBIGUOUS_SUBMISSION_ERROR}

    return {
        "success": True,
        "version_id": version["id"],
        "version_code": version.get("code"),
        "task_status": task_obj.get("sg_status_list"),
        "fields": _version_submission_fields(version),
    }


def _execute_full_push_operation(kwargs: Dict[str, Any], context: str) -> Dict[str, Any]:
    button_name = kwargs.get("button_name")
    base_name = kwargs.get("base_name", "")
    message = kwargs.get("message")
    review_images = list(kwargs.get("review_images") or [])
    extra_images = list(kwargs.get("extra_images") or [])
    original_file_name = kwargs.get("original_file_name")
    file_path = kwargs.get("file_path")
    target_version_number = kwargs.get("target_version_number")
    allow_task_only = bool(kwargs.get("allow_task_only"))
    submission = kwargs.get("submission") or None
    submission_only = bool(kwargs.get("submission_only"))
    submission_expected = kwargs.get("submission_expected") or None

    parsed = _parse_clip_context(base_name, original_file_name, file_path)
    clip_ver_num = _extract_version_number(parsed["base_for_detection"])
    if clip_ver_num is None:
        return {
            "success": False,
            "error": f"No se encontró número de versión válido en base_name '{base_name}'",
        }
    requested_ver_num = (
        int(target_version_number) if target_version_number is not None else clip_ver_num
    )

    sg_status = get_status_translation().get(button_name)
    if not sg_status:
        return {
            "success": False,
            "error": f"No se encontró estado válido para {button_name}",
        }

    project, shot, tasks, inspect_data = sp_find_shot_and_tasks(
        parsed["project_name"], parsed["shot_code"], context=context
    )
    if not shot or not project:
        return {"success": False, "error": f"No se encontró el shot {parsed['shot_code']}"}

    task_obj = next(
        (t for t in tasks if (t.get("content") or "").lower() == parsed["task_name"]),
        None,
    )
    if not task_obj:
        return {"success": False, "error": f"No se encontró la tarea {parsed['task_name']}"}
    task_id = int(task_obj["id"])

    raw_versions = sp_list_versions_for_task(task_id, context=context)
    version_warnings: List[str] = []
    specific_version, _num_str, warn = _pick_version(
        raw_versions,
        requested_ver_num,
        parsed["version_token"],
        expected_code=parsed["base_for_detection"],
    )
    if warn:
        version_warnings.append(warn)

    if (target_version_number is not None or submission) and not specific_version:
        return {
            "success": False,
            "error": (
                f"No se encontró la versión objetivo v{requested_ver_num:03d} "
                f"para la task '{parsed['task_name']}'"
            ),
        }

    if not specific_version:
        specific_version, _num_str, warn = _pick_version(
            raw_versions,
            None,
            parsed["version_token"],
            expected_code=parsed["base_for_detection"],
        )
        if warn:
            version_warnings.append(warn)

    if not specific_version:
        if allow_task_only:
            sp_run_command(
                "task.set_status",
                {"task_id": task_id, "status": sg_status},
                context=context,
            )
            return {
                "success": True,
                "message": "Task actualizada sin Version en ShotSync",
                "task_only": True,
                "images_attached": 0,
                "applied": {
                    "task_status": True,
                    "version_status": False,
                    "note": False,
                },
                "reverse_meta": _build_reverse_meta(
                    project_name=parsed["project_name"],
                    shot_code=parsed["shot_code"],
                    task_obj=task_obj,
                    fallback_task_name=parsed["task_name"],
                    specific_version=None,
                    inspect_data=inspect_data,
                    sg_status=sg_status,
                    version_status=None,
                    submission=submission,
                    submission_only=False,
                    message=None,
                    note_applied=False,
                ),
            }
        return {
            "success": False,
            "error_code": "version_not_found",
            "error": (
                f"No se encontró ninguna versión en ShotSync para shot {parsed['shot_code']} "
                f"y task {parsed['task_name']}"
            ),
        }

    if submission and submission_expected is not None:
        stale = _submission_stale_reason(
            task_obj, specific_version, submission_expected, submission_only
        )
        if stale:
            return {"success": False, "stale": True, "error": stale}

    if submission and version_warnings:
        return {"success": False, "error": AMBIGUOUS_SUBMISSION_ERROR}

    submission_applied = False
    if submission:
        ver_payload: Dict[str, Any] = {"version_id": int(specific_version["id"])}
        for flow_key in VERSION_SUBMISSION_FIELDS:
            sr_key = _FLOW_TO_SHOTREVIEW_SUBMISSION.get(flow_key, flow_key)
            ver_payload[sr_key] = str(submission.get(flow_key, "") or "")
        sp_run_command("version.update", ver_payload, context=context)
        submission_applied = True
        if submission_only:
            return {
                "success": True,
                "message": "Submission note guardada sin cambiar estados",
                "images_attached": 0,
                "applied": {
                    "task_status": False,
                    "version_status": False,
                    "version_status_value": None,
                    "note": False,
                    "submission": True,
                },
                "warnings": [],
                "reverse_meta": _build_reverse_meta(
                    project_name=parsed["project_name"],
                    shot_code=parsed["shot_code"],
                    task_obj=task_obj,
                    fallback_task_name=parsed["task_name"],
                    specific_version=specific_version,
                    inspect_data=inspect_data,
                    sg_status=sg_status,
                    version_status=None,
                    submission=submission,
                    submission_only=True,
                    message=None,
                    note_applied=False,
                ),
            }

    try:
        sp_run_command(
            "task.set_status",
            {"task_id": task_id, "status": sg_status},
            context=context,
        )
    except ShotSyncCliError as exc:
        err = str(exc)
        if submission_applied:
            err = (
                f"{err}\n\nLa Submission Note SI quedo guardada en "
                f"{specific_version.get('code')}; solo fallo el estado de la Task."
            )
        return {"success": False, "error": err}

    applied = {
        "task_status": True,
        "version_status": False,
        "version_status_value": None,
        "note": False,
        "submission": submission_applied,
    }
    warnings = list(version_warnings)

    if is_note_capable(sg_status):
        try:
            sp_run_command(
                "version.update",
                {"version_id": int(specific_version["id"]), "status": "vwd"},
                context=context,
            )
            applied["version_status"] = True
            applied["version_status_value"] = "vwd"
        except ShotSyncCliError as exc:
            warnings.append(str(exc))

        if (message or review_images or extra_images) and not submission:
            pending_images = list(review_images) + list(extra_images)
            attachments, attach_errors = _upload_note_attachments(
                int(project["id"]),
                int(specific_version["id"]),
                review_images,
                extra_images,
                context=context,
            )
            images_attached = len(attachments)
            if pending_images and images_attached < len(pending_images):
                warn_msg = (
                    f"Solo se adjuntaron {images_attached} de "
                    f"{len(pending_images)} imágenes a la nota"
                )
                if attach_errors:
                    reasons = list(dict.fromkeys(attach_errors))
                    warn_msg += ".\nMotivo: " + "\n".join(r[:300] for r in reasons[:3])
                warnings.append(warn_msg)

            note_payload: Dict[str, Any] = {
                "project_id": int(project["id"]),
                "shot_id": int(shot["id"]),
                "task_id": task_id,
                "version_id": int(specific_version["id"]),
                "content": str(message or ""),
            }
            if attachments:
                note_payload["attachments"] = attachments
            recipients = _build_note_recipients(specific_version, task_obj)
            if recipients:
                note_payload["recipient_ids"] = recipients

            try:
                created = sp_run_command("note.create", note_payload, context=context)
                applied["note"] = True
                applied["note_id"] = created.data.get("id")
            except ShotSyncCliError as exc:
                if (
                    exc.http_status == 400
                    and attachments
                    and not str(message or "").strip()
                ):
                    try:
                        fallback_payload = dict(note_payload, content="[Attachment]")
                        created = sp_run_command(
                            "note.create", fallback_payload, context=context
                        )
                        applied["note"] = True
                        applied["note_id"] = created.data.get("id")
                    except ShotSyncCliError as fallback_exc:
                        warnings.append(f"No se pudo crear la nota en ShotSync ({fallback_exc})")
                        images_attached = 0
                else:
                    warnings.append(f"No se pudo crear la nota en ShotSync ({exc})")
                    images_attached = 0

            return {
                "success": True,
                "message": "Push completado exitosamente",
                "images_attached": images_attached,
                "applied": applied,
                "warnings": warnings,
                "reverse_meta": _build_reverse_meta(
                    project_name=parsed["project_name"],
                    shot_code=parsed["shot_code"],
                    task_obj=task_obj,
                    fallback_task_name=parsed["task_name"],
                    specific_version=specific_version,
                    inspect_data=inspect_data,
                    sg_status=sg_status,
                    version_status=applied.get("version_status_value"),
                    submission=submission,
                    submission_only=False,
                    message=message,
                    note_applied=bool(applied.get("note")),
                ),
            }

    elif sg_status == "rev_su":
        try:
            sp_run_command(
                "version.update",
                {"version_id": int(specific_version["id"]), "status": "rev"},
                context=context,
            )
            applied["version_status"] = True
            applied["version_status_value"] = "rev"
        except ShotSyncCliError as exc:
            warnings.append(str(exc))

    return {
        "success": True,
        "message": "Push completado exitosamente",
        "images_attached": 0,
        "applied": applied,
        "warnings": warnings,
        "reverse_meta": _build_reverse_meta(
            project_name=parsed["project_name"],
            shot_code=parsed["shot_code"],
            task_obj=task_obj,
            fallback_task_name=parsed["task_name"],
            specific_version=specific_version,
            inspect_data=inspect_data,
            sg_status=sg_status,
            version_status=applied.get("version_status_value"),
            submission=submission,
            submission_only=False,
            message=message,
            note_applied=bool(applied.get("note")),
        ),
    }


def execute_shotsync_push_operation(operation: str, context: str = "studio", **kwargs) -> Dict[str, Any]:
    """Punto de entrada alternativo a `call_flow_connector` cuando el backend es ShotSync."""
    try:
        if operation == "list_versions_for_task":
            return _list_versions_operation(kwargs, context=context)
        if operation == "read_submission":
            return _read_submission_operation(kwargs, context=context)
        if operation == "execute_full_push":
            return _execute_full_push_operation(kwargs, context=context)
        return {"success": False, "error": f"Operación no soportada en ShotSync: {operation}"}
    except ShotSyncCliError as exc:
        return {"success": False, "error": str(exc)}
    except Exception as exc:
        return {"success": False, "error": f"Error en operación ShotSync ({operation}): {exc}"}
