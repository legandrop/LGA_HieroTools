# LGA_HieroTools - Studio/Client Context

## Objetivo

Permitir que las tools de Hiero trabajen en modo `studio` o `client` sin cambiar
código.

## Cómo se decide el modo

El modo es **studio salvo que algo diga lo contrario**. Una instalación de
estudio no lleva ningún archivo de contexto: que no haya nada es studio.
`LGA_NKS_ContextProfile` mira, en este orden:

1. `LGA_HIEROTOOLS_CONTEXT_INI`, si la variable apunta a un archivo.
2. El INI suelto `~/.nuke/Python/Startup/LGA_HieroTools_context.ini`. **No lo
   instala nadie**: lo escribe el switch Studio/Client del Projects Panel, que
   existe para un solo usuario. Es el cambio local, y por eso gana.
3. El INI de adentro de la carpeta del pack,
   `~/.nuke/Python/Startup/LGA_HieroTools/LGA_HieroTools_context.ini`. Es la
   marca del build: solo viaja en el paquete client.
4. Nada de lo anterior: `studio`.

Formato, en los dos archivos:

```ini
[Context]
mode=client
```

**Por qué la marca va adentro del pack y no suelta.** Hasta v3.97 las dos
variantes instalaban el INI suelto en `Python/Startup`, como un tercer item
visible, y el instalador y la guía lo nombraban. Al usuario no le sirve de nada
saber que existe un contexto: el único que cambia de uno a otro es quien tiene
el switch. Adentro del pack es un archivo más entre cientos, nadie lo instala a
mano y nada lo menciona.

**El switch nunca escribe sobre la marca del build.** Usa
`get_override_ini_path()`, que da siempre la ruta del INI suelto. Antes escribía
en "el primer INI que exista", y en un paquete client ese es el de adentro del
pack.

## Los INI no se releen en cada consulta

`get_context_mode()` y `get_backend_mode()` se llaman cientos de veces por
operación: un Pull de 95 clips pregunta el backend 867 veces y el contexto
1.914 (medido el 2026-12-22). Hasta `LGA_NKS_ContextProfile v1.02` cada una
abría y parseaba los INI candidatos y resolvía la ruta del módulo con
`Path.resolve()`: 2,5 s de los 3,75 s de ese Pull.

Desde v1.03 `_read_ini()` guarda el INI ya parseado y en cada consulta sólo
mira la fecha y el tamaño del archivo (`os.stat`); relee si cambiaron. Dos
cosas que no son obvias:

- **Un INI recién escrito no se recuerda** hasta que lleva 3 s quieto
  (`_INI_SETTLE_SEC`). «studio» y «client» miden lo mismo y hay discos que
  guardan la fecha con 2 s de resolución: dos cambios seguidos podían dejar la
  misma fecha y el mismo tamaño, y el segundo no se veía.
- **No hay cache por tiempo, a propósito.** El módulo está cargado dos veces
  (`LGA_NKS_ContextProfile` y `LGA_NKS_Shared.LGA_NKS_ContextProfile`), cada
  copia con su cache. Con una cache por tiempo, la copia que no hizo el cambio
  seguiría devolviendo el contexto viejo justo después del switch, y el Projects
  Panel escanearía la raíz equivocada. Mirando el archivo en cada consulta las
  dos copias ven el cambio en la consulta siguiente.

**Una operación larga usa `fixed_context()`** (v1.07): mira el contexto al entrar y lo deja fijo en
ese hilo hasta salir. No es una cache por tiempo: al salir se vuelve a mirar el archivo, vale para
las dos copias del módulo y no afecta a otros hilos. Lo usan las dos etapas del Pull que parsean
nombres. No va alrededor de un diálogo, porque mientras está abierto corren los timers de los otros
paneles. Las rutas de los INI también se arman una sola vez, en todas las herramientas.

Tampoco se abre ninguna base para saber el backend de studio: es siempre ShotSync.

## Qué cambia por contexto

- Lectura de `config.secure` y `.key` desde:
  - `%APPDATA%/LGA/ShotSync` (studio)
  - `%APPDATA%/LGA/PipeSyncClient` o `%APPDATA%/LGA/ShotSyncClient` (client, según el
    proyecto)
- Backend: en studio es siempre ShotSync (`Docu_Base_Local_al_Dia.md`). En client, ShotSync salvo
  los proyectos que siguen en Flow (`Docu_Backend_por_Proyecto.md`). No se elige en ningún lado:
  `[Backend]` del INI y la variable `LGA_HIEROTOOLS_BACKEND` se ignoran.
- El login de quien usa la PC (`get_normal_login()`) es el de ShotSync de studio, en los dos
  contextos. Sale del perfil local, sin preguntarle a la app. El de PipeSync queda de respaldo.
- Resolución de `pipesync.db` mediante helper compartido
  (`LGA_NKS_Shared/LGA_NKS_PipeSyncPaths.py`) sin hardcodes fijos por script.
- Fallback de escaneo base en panel de proyectos:
  - `T:\` en studio
  - `N:\` en client (si no hay `AltTPath`)
- Scope de tasks en herramientas de edición:
  - `studio`: `comp`, `roto`, `cleanup`
  - `client`: `comp` y `cg` (aplica a Create v000 y su flujo post-import desde Import Shot)

## Módulos clave

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py`:
  `get_context_mode()`, `is_client_context()`, `get_backend_mode()`,
  `is_shotsync_backend()`, `get_backend_label()`, `get_server_label()`,
  `shotsync_studio_db_candidates()`, `get_override_ini_path()`,
  `find_context_ini()`,
  `fixed_context()`, `_read_ini()`, `_context_ini_paths()`, `_has_local_shotsync_db()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_ContextProfile import get_context_mode`.
- `LGA_HieroTools/LGA_NKS_Shared/SecureConfig_Reader.py`:
  `get_flow_credentials()`, `get_flow_login_for_profile()`, `get_shotsync_login()`.
  Import: `from LGA_NKS_Shared.SecureConfig_Reader import get_flow_credentials`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncPaths.py`:
  `get_pipesync_db_path()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_PipeSyncPaths import get_pipesync_db_path`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncPreflight.py`:
  `validate_pull_preflight()`, `validate_push_preflight()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_PipeSyncPreflight import validate_pull_preflight`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ProjectBackend.py`: la app de cada proyecto en
  client. Import: `from LGA_NKS_Shared.LGA_NKS_ProjectBackend import resolve_project_backend`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_LocalSync.py`: la base local de ShotSync, al día.
  Import: `from LGA_NKS_Shared import LGA_NKS_LocalSync as local_sync`.
- Pruebas: `LGA_HieroTools/tests/test_context_profile.py`,
  `LGA_HieroTools/tests/test_project_backend.py` y `LGA_HieroTools/tests/test_local_sync.py`.

## Documentación complementaria

- `LGA_HieroTools/docs/Doc_HieroTools_Studio_Client_Context.md`
  (lista de archivos adaptados, pendientes y reglas de operación Pull/Push).
