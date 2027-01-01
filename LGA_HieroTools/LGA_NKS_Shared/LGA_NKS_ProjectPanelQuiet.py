"""
____________________________________________________________________

  LGA_NKS_ProjectPanelQuiet v1.00 | Lega

  Calla el panel Project mientras se cambian muchas cosas seguidas de un
  timeline. Cada addTagToRange() o removeTag() le avisa que cambio la
  secuencia, y el panel vuelve a ordenar toda su lista: en un proyecto de
  2.475 clips son unos 9 de los 10 ms de cada llamada.

  Se callan los dos modelos de los que salen los datos del panel, y sólo
  en Nuke Studio 17: ahí se midió que poner y sacar tags o cambiar el TC
  de inicio emiten dataChanged y nada más. NO usarlo para agregar, sacar
  o mover items del bin: esas señales son las que mantienen las filas.

  La última operación va AFUERA del with: es la que pone el panel al día.

  v1.00: Version inicial.

  Usado por runtime activo:
  - LGA_NKS_Review_Panel_py/LGA_NKS_ShotMarks.py
____________________________________________________________________
"""

from contextlib import contextmanager

MEASURED_NUKE = 17
SOURCE_MODELS = ("Foundry::Storm::UI::ProjectModel",
                 "Foundry::Storm::UI::ProjectItemListModel")


def _source_models():
    """(modelos a callar, todos los wrappers del camino).

    Los del camino (ventana, vistas y proxies) se devuelven para que sigan
    vivos: cuando PySide suelta uno, invalida los que salieron de él y usarlos
    da «Internal C++ object already deleted».
    """
    import hiero.ui
    import nuke

    from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore, QtWidgets, without_gc

    if nuke.NUKE_VERSION_MAJOR != MEASURED_NUKE:
        return [], []
    panel = hiero.ui.getProjectBinView()
    if panel is None:
        return [], []
    window = panel.window()
    views = without_gc(window.findChildren, QtWidgets.QAbstractItemView)
    models, alive = [], [window, views]
    for view in views:
        model = view.model()
        while isinstance(model, QtCore.QAbstractProxyModel):
            alive.append(model)
            model = model.sourceModel()
        if (model is not None and model.metaObject().className() in SOURCE_MODELS
                and not any(model is other for other in models)):
            models.append(model)
    return models, alive


@contextmanager
def project_panel_quiet(log):
    """Sin panel Project, en otra versión o si algo falla, no calla nada.

    Un fallo al callar o al despertar un modelo va al log y no corta el
    trabajo, no deja callado al otro ni tapa la excepción del with.

    Entrega cuántos modelos calló, para dejarlo en el log: con 0 el resultado
    es el mismo, pero cada cambio vuelve a costar lo de siempre.
    """
    try:
        models, _alive = _source_models()
    except Exception as exc:
        log.warning("Panel Project: no se pudo buscar: %s", exc)
        models = []
    quiet = []
    for model in models:
        try:
            if not model.blockSignals(True):
                quiet.append(model)
        except Exception as exc:
            log.warning("Panel Project: no se pudo callar un modelo: %s", exc)
    try:
        yield len(quiet)
    finally:
        for model in quiet:
            try:
                model.blockSignals(False)
            except Exception as exc:
                log.error("Panel Project: un modelo quedo callado: %s", exc)
