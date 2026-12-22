# La base local de ShotSync, al día antes de leerla

## Por qué existe

El pack no le pregunta al servidor: lee la base que la app deja en la PC. Flow Pull, Shot
Info, los colores y las personas salen de ahí. Si la app lleva un rato cerrada, esa base
está vieja, y un Pull dice que no hay cambios cuando sí los hay.

Desde la v4.031 studio usa ShotSync si su base existe. A quien tenía ShotSync instalada
pero seguía trabajando con PipeSync, el pack le empezó a leer una base de hacía días: no
veía los publish del equipo, y nada en la pantalla lo decía.

## La regla

La aplica `LGA_NKS_LocalSync`:

1. Sin elección a mano, studio usa **ShotSync**. Una PC que sólo tiene PipeSync sigue con
   PipeSync.
2. Si la base de ShotSync pasó su límite, el pack le pide un sync a ShotSync (`sync.run`),
   en otro hilo y sin abrir la app.
3. Si no se pudo, o tarda más de 20 s, se lee **la más al día de las dos bases** y el
   Projects Panel lo dice. Cuando ShotSync vuelve a sincronizar, se vuelve a ella.
4. Si la persona eligió con el botón PipeSync | ShotSync, se respeta. Si la otra base está
   más al día, el Projects Panel lo dice y ofrece usarla.

En client no se cambia de app nunca, porque cada proyecto tiene la suya
([Docu_Backend_por_Proyecto.md](Docu_Backend_por_Proyecto.md)): sólo se pide el sync y se
avisa si no se pudo.

| Límite | Valor | Por qué |
|---|---|---|
| Al abrir o refrescar el Projects Panel | 5 min | Es para no trabajar con datos de ayer; no hace falta más |
| Antes de un Flow Pull | 1 min | Compara estados: ahí un publish recién hecho importa |
| Lo que se espera un sync | 20 s | Uno normal tarda menos de un segundo. Si la vez anterior ShotSync no contestó, 5 s: sin red, cada Pull esperaría el plazo entero para terminar igual |
| Diferencia para pasar a PipeSync | 30 min | Las dos apps sincronizan cada 15 min: con menos de dos vueltas de diferencia están igual de al día |
| Reintento después de un fallo | 60 s | Sólo para los refrescos automáticos. El botón Refresh y el Pull insisten siempre |

## De cuándo es una base

Del último sync bueno que anotó la app adentro: `MAX(end_time)` de `sync_status` con
`sync_type = 'flow_to_local'` y `status = 'success'`. Las dos apps lo anotan aunque no haya
habido novedades.

**La fecha del archivo no sirve:** lo nuevo puede quedar días en el `-wal`, y abrir la base ya
la cambia. Por lo mismo se abre en `mode=ro` y nunca `immutable`. Una base sin proyectos
cuenta como que no hay.

## Lo que ve la persona

- Mientras ShotSync sincroniza, el renglón de abajo del Projects Panel dice `Updating
  ShotSync...`, y el botón Flow Pull, `Updating...`. La interfaz queda libre.
- Si se lee una base que no está al día, el Projects Panel muestra un aviso arriba de la
  lista: qué base, de cuándo es, el motivo en palabras y qué hacer (`Open ShotSync`, `Use
  PipeSync` o `Use ShotSync`). El código de error queda en el log del panel.
- Al volver a Hiero después de `Open ShotSync` se reintenta solo.
- **En client, con PipeSync Client también en la PC, el aviso sale sólo si importa:** si algún
  proyecto de la lista es de ShotSync, o si alguno no está en ninguna de las dos bases y
  ShotSync todavía no bajó nada. En ese caso lo nombra: `PROJB is not in PipeSync Client. If it
  is in ShotSync, sign in there on the Client side.` Antes salía siempre, también con la lista
  llena de proyectos de PipeSync.
- **Si ShotSync es anterior a la 1.12 y nunca bajó proyectos de client, no se la llama ni se la
  abre de ese lado.** El aviso dice `PROJB is not in PipeSync Client. Client projects in
  ShotSync need ShotSync 1.12.`, sin botón (`CLIENT_NEEDS_UPDATE`).
- **El lado se nombra sólo a quien usa ShotSync también en studio** (`_names_side()`). Esa persona
  ya ingresó ahí, y «You are not signed in to ShotSync» le decía algo falso. A quien trabaja
  sólo en client no se le nombra.
- Un Pull corre siempre. Si comparó contra datos viejos, lo dice abajo de la tabla y en los
  carteles `No Changes` y `Shots not found`.
- El botón PipeSync | ShotSync sale sólo si en la PC están las bases de las dos.

`Use PipeSync` y `Use ShotSync` **borran la elección a mano**, no la cambian: la otra app es la
que se usaría sola. Guardar PipeSync dejaba a esa persona ahí para siempre, aunque después
ingresara a ShotSync.

## Trampas

- **`get_backend_mode()` no abre ninguna base.** Corre cientos de veces por operación. Lo que se
  decidió vive en `sys.modules` (`_ctx.LOCAL_SYNC_STATE`) y `LGA_NKS_ContextProfile` sólo lo
  mira. Está ahí, y no en una variable del módulo, porque los dos módulos se cargan con dos
  nombres y son dos copias.
- **La app cambia en un único lugar, `_apply()`, y en el hilo de la interfaz.** Una operación en
  curso no se entera: `project_scope()` vale también en studio, así que el Push que empezó con
  una app termina con esa. Si no, tomaría el id de una base y lo mandaría al otro servidor.
- **De a un sync por contexto.** El segundo pedido espera el resultado del primero.
- **El proceso nunca se corta antes de los 60 s del pedido más 60 s:** es lo que puede tardar
  ShotSync en cerrar sus bases. Dejar de esperar no lo corta.
- **Hasta ShotSync 1.10 `sync.run` no existe**, pero se pide igual cada vez, porque la respuesta
  dice cómo está la sesión: `unknown_command` si está iniciada y `not_signed_in` si no. Iniciada
  y con la app abierta se da por al día: se actualiza sola, y mientras nada cambia no anota la
  hora. Si está cerrada hace más de 30 min, el aviso pide abrirla.
- **Que la app esté abierta se mira en la lista de canales** (`is_app_open()`), sin conectarse:
  una conexión de prueba le llega como un aviso vacío.
- **Sin servidor, ShotSync 1.11 tarda unos 40 s en contestar `network`.** Por eso el pack no
  espera a que termine.

## Pruebas

- `LGA_HieroTools/tests/studio_pc.py`: una PC de estudio simulada, con una app, con las dos o con
  ninguna base, y un ShotSync que contesta lo que pida la prueba.
- `LGA_HieroTools/tests/test_local_sync.py`: la regla, los avisos, el botón del Pull y client. Las
  clases que heredan de `QtTestCase` necesitan un PySide de verdad: se corren con el Python de
  Nuke y se saltean solas con el embebido.

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_LocalSync.py`: `request_update()`, `needs_update()`,
  `uses_shotsync()`, `panel_notice()`, `_unknown_sentences()`, `_names_side()`, `data_note()`, `on_update()`, `is_updating()`,
  `known()`, `open_shotsync()`, `_bring_up_to_date()`, `_look()`, `_apply()`.
  Import: `from LGA_NKS_Shared import LGA_NKS_LocalSync as local_sync`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py`: `get_configured_backend_mode()`,
  `get_chosen_backend()`, `get_preferred_backend()`, `can_choose_backend()`,
  `write_backend_mode()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ProjectBackend.py`: `scoped_backend()`,
  `project_scope()`, `shotsync_projects()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ShotSyncCli.py`: `sync_local_db()`, `run_command()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncEvents.py`: `is_app_open()`.
- `LGA_HieroTools/LGA_NKS_Projects_Panel.py`: `_scan()`, `_on_local_data_updated()`,
  `_refresh_data_notice()`, `set_info_text()`, `on_open_shotsync_clicked()`,
  `on_use_other_app_clicked()`.
- `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_NKS_ScanManager.py`: `on_scan_finished()` anota de
  qué contexto es la lista (`panel._listed_context`). Recién cambiado el contexto, la que se ve es
  la del otro y no sirve para decidir el aviso.
- `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_NKS_UIManager.py`: `_build_data_notice()`,
  `DATA_NOTICE_BUTTONS`.
- `LGA_HieroTools/LGA_NKS_Flow_Panel.py`: `pull_when_updated()`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py`: `FPT_Hiero()`,
  `GUI_Table.set_data_note()`.
- `LGA_HieroTools/LGA_NKS_Assignee_Panel.py`: `on_local_data_updated()`.
