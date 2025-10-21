# zonda/widgets/errores.py
from __future__ import annotations

import sys
import subprocess
from typing import Optional
from PyQt5 import QtWidgets


def abrir_archivo(path: str):
    try:
        if sys.platform.startswith("win"):
            import os
            os.startfile(path)  # Solo Windows
        elif sys.platform == "darwin":
            subprocess.run(["open", path], check=False)
        else:
            subprocess.run(["xdg-open", path], check=False)
    except Exception as e:
        print(f"No se pudo abrir el archivo: {e}")


class AvisoError(QtWidgets.QMessageBox):
    def __init__(
        self,
        parent,
        texto: str,
        titulo_ventana: str,
        ruta_archivo_error: Optional[str] = None,
    ):
        super().__init__(parent, text=texto)
        self.setWindowTitle(titulo_ventana)
        self._ruta_archivo_error = ruta_archivo_error

        if self._ruta_archivo_error:
            boton_archivo_error = QtWidgets.QPushButton("Visualizar Archivo")
            boton_archivo_error.clicked.connect(self._abrir_archivo)
            self.addButton(boton_archivo_error, QtWidgets.QMessageBox.ActionRole)

        self.show()

    def _abrir_archivo(self):
        if self._ruta_archivo_error:
            abrir_archivo(self._ruta_archivo_error)
