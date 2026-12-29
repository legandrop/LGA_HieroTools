# Roadmap

Pendientes conocidos. No es un changelog: aca va lo que falta hacer, no lo que
ya se hizo. Al completar un item se borra de aca y se registra en el changelog.

---

## UI

### Rutas coloreadas: anclar el color en el shotname

Regla (ver `Docu_UI_Style.md` de LGA_ToolPack y el AGENTS.md de cada repo):
cuando en una ruta se puede detectar un nombre de shot, todo hasta el shot
INCLUIDO va en un solo color (el de parte comun, `PATH_COMMON`) y la paleta
por nivel arranca en el segmento SIGUIENTE al shot. Colorear por nivel desde
la raiz queda solo para rutas sin shot detectable.

Hay que rechequear y arreglar:

- `colorize_path()` ya quedo anclado al shotname en las cuatro copias del
  modulo de estilo (v1.22). Falta `colorize_path_pair()`, que tras la
  parte comun del par sigue coloreando por nivel sin mirar el shot.
- Todas las ventanas del repo que muestren rutas, revisarlas contra la regla.

Donde mirar ejemplos de como detectar el shot en una ruta:

- HieroTools `LGA_NKS_Shared/LGA_NKS_Flow_NamingUtils.py`:
  `extract_shot_code_from_path()` e `is_shot_folder_name()` (naming
  PROYECTO_SEQ_SHOT_VENDOR validado contra la DB de PipeSync).
- HieroTools `LGA_NKS_Edit_Panel_py/LGA_NKS_ApplyAMF.py`:
  `resolve_shot_dir()` — fallback estructural: subir directorios hasta el que
  contenga `_input`.

---

## Remote Nav (saltar a un shot desde PipeSync)

### Varios NKS abiertos: rango de puertos

Hoy `LGA_NKS_RemoteNav` escucha en un puerto fijo (`127.0.0.1:54327`) y con
varios NKS abiertos contesta el primero que lo tomo, aunque no tenga el
proyecto del shot. Se acepto el limite en la v1. La alternativa: cada NKS toma
un puerto libre de un rango (por ejemplo 54327-54336), contesta un `ping` con
los proyectos que tiene abiertos, y el cliente (`NukeStudioNavigator` de
PipeSync) elige a quien mandarle `goto_shot`. Detalle del contrato actual en
`LGA_HieroTools/docs/Docu_RemoteNav.md`.

### El Flow Pull podria usar el foco de clip compartido

`LGA_NKS_Flow_Pull.navigate_to_pull_result()` y
`LGA_NKS_ShotNavigation._focus_clip()` hacen lo mismo (seleccion, In/Out desde
EditRef, playhead, Zoom to Fit) con dos copias del codigo. No se unificaron en
la v1 para no tocar el Pull sin poder probarlo contra Flow en la misma pasada.
Unificarlo es hacer que el Pull llame a `_focus_clip()` (publicandolo) y
probar un click en una fila del Pull, con y sin EditRef.

### Shot Info: migrar QSS heredado a hojas Style del pack

- [ ] En C:/Users/leg4-pc/.nuke/Python/Startup/LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py, migrar los bloques QSS manuales de fuentes, scrollbar de flowNotesScrollArea y botones/miniaturas a las hojas existentes de LGA_NKS_Shared/Style, conforme lga-nuke-ui. El lint confirma 18 errores y 1 advertencia tanto en HEAD como en el estado actual: cero hallazgos introducidos por el cambio de roles. La comparación privada de QA está en C:/Portable/LGA_PipeSync_2/.git/lga-delegar/recursos/assignees_viewers_2026-10-12/cierre/hiero_style_delta.json. Se posterga la migración porque excede el alcance de acceso/responsabilidad y requiere una revisión visual completa del Shot Info; conservar el adapter y las capas Style existentes, sin rediseñar paleta ni copiar UI. Verificar luego con la clase real GUIWindow y el host Hiero cuando esté autorizado.

---

## ShotSync

### Shot Info, Modify Shot y Assignee leen la base local como este

El Projects Panel y Pull Status ponen al dia la base de ShotSync antes de leerla
(`Docu_Base_Local_al_Dia.md`). Los demas leen lo que haya: con el auto-refresh del panel en
5 min y la app cerrada, como mucho unos 10 minutos atras. Si molesta, llamar a
`local_sync.request_update()` al abrir la ventana y refrescarla en `on_done`.

### Sacar el espejo de Flow a ShotSync

`LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ShotSync_DualWrite.py` ya no corre en ningun caso: studio escribe
siempre en ShotSync y en client esta apagado. Se va con sus llamadas a `enqueue_dual_write()` en Push,
asignados, prioridad, Create, Modify y Thumbnail, sus pruebas (`test_dual_write.py`,
`test_dual_write_shared_session.py`) y `Docu_ShotSync_DualWrite.md`. Esas llamadas estan en las ramas que
usa el proyecto client que sigue en Flow: probar que escriba lo mismo (`test_write_destination.py`).

### Sacar PipeSync Client cuando termine el ultimo proyecto en Flow

`stays_in_flow()` de `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ProjectBackend.py` pasa a devolver `False`.
Despues sobran las ramas `pipesync` de cada tool, `shotgun_api3` y el perfil `PipeSyncClient`.
