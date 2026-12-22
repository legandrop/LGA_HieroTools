# -*- coding: utf-8 -*-
"""
____________________________________________________________________

  LGA_NKS_TimelineName_Dialog v1.00 | Lega

  Pide el nombre de un timeline para Duplicate y Rename del Projects Panel.

  El nombre propuesto viene escrito y seleccionado: Enter lo acepta y tipear
  lo reemplaza. Un nombre vacio o repetido se avisa debajo del campo, con el
  boton apagado, en vez de abrir un cartel despues.

  v1.00: Version inicial.
____________________________________________________________________
"""

from LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectRowActions import timeline_name_error
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore, QtWidgets
from LGA_NKS_Shared.LGA_UI_Style_HieroTools import (
    Color, Metric, Style, apply_ui_font, semibold,
)


class TimelineNameDialog(QtWidgets.QDialog):
    def __init__(self, title, current_name, suggested, taken, action_text, parent=None):
        super().__init__(parent)
        self._taken = list(taken)
        self.setWindowTitle(title)
        self.setStyleSheet(Style.FORM)
        self.setMinimumWidth(Metric.DIALOG_MIN_WIDTH)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(*[Metric.DIALOG_MARGIN] * 4)
        layout.setSpacing(Metric.SPACING)

        form = QtWidgets.QFormLayout()
        form.setHorizontalSpacing(Metric.DIALOG_MARGIN)
        form.setVerticalSpacing(Metric.SPACING)
        current = QtWidgets.QLabel(current_name)
        current.setTextFormat(QtCore.Qt.PlainText)
        current.setStyleSheet("color: %s;" % Color.TEXT_STRONG)
        form.addRow("Timeline", current)
        self.name_edit = QtWidgets.QLineEdit(suggested)
        self.name_edit.setStyleSheet(Style.LINE_EDIT)
        self.name_edit.setMinimumHeight(Metric.BUTTON_HEIGHT)
        form.addRow("New name", self.name_edit)
        # Siempre en el layout, aunque este vacio: si apareciera recien con el
        # error, la ventana cambiaria de alto mientras se escribe.
        self.error_label = QtWidgets.QLabel(" ")
        self.error_label.setStyleSheet("color: %s;" % Color.ERROR_TEXT)
        form.addRow("", self.error_label)
        layout.addLayout(form)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(Metric.SPACING)
        row.addStretch()
        cancel = QtWidgets.QPushButton("Cancel")
        cancel.setAutoDefault(False)
        cancel.setStyleSheet(Style.BTN_SECONDARY)
        cancel.setFixedHeight(Metric.BUTTON_HEIGHT)
        self.accept_button = QtWidgets.QPushButton(action_text)
        self.accept_button.setDefault(True)
        self.accept_button.setStyleSheet(Style.BTN_PRIMARY)
        self.accept_button.setFixedHeight(Metric.BUTTON_HEIGHT)
        row.addWidget(cancel)
        row.addWidget(self.accept_button)
        layout.addLayout(row)

        apply_ui_font(self, Metric.FORM_FONT_SIZE)  # recorre hijos: va al final
        font = current.font()
        semibold(font)
        current.setFont(font)

        cancel.clicked.connect(self.reject)
        self.accept_button.clicked.connect(self.accept)
        self.name_edit.textChanged.connect(self._validate)
        self._validate()
        self.name_edit.selectAll()
        self.name_edit.setFocus()

    def name(self):
        return self.name_edit.text().strip()

    def _validate(self, _text=""):
        error = timeline_name_error(self.name_edit.text(), self._taken)
        self.error_label.setText(error or " ")
        self.accept_button.setEnabled(not error)


def ask_timeline_name(parent, title, current_name, suggested, taken, action_text):
    """Nombre elegido, o "" si se cancelo. `taken`: nombres que no se pueden usar."""
    dialog = TimelineNameDialog(title, current_name, suggested, taken, action_text, parent)
    try:
        accepted = dialog.exec_() == QtWidgets.QDialog.Accepted
        return dialog.name() if accepted else ""
    finally:
        dialog.deleteLater()  # con parent, si no, queda vivo hasta cerrar el panel
