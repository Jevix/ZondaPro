from __future__ import annotations

import os
from collections import abc
from pathlib import Path
from typing import Union, TYPE_CHECKING, Dict, Optional

import pypandoc
from PyQt5.QtCore import QDir, QDirIterator, QFile, QFileInfo, QIODevice
from jinja2 import Environment
from jinja2.exceptions import TemplateNotFound
from jinja2.loaders import BaseLoader, split_template_path

from zonda import enums
from zonda.sistema import guardar_archivo_temporal
from zonda.unidades import convertir_unidad

if TYPE_CHECKING:
    from zonda.cirsoc import Edificio, Cartel, CubiertaAislada
    from zonda.enums import Unidad


class QFileSystemLoader(BaseLoader):
    def __init__(self, searchpath, encoding="utf-8", followlinks=False):
        if not isinstance(searchpath, abc.Iterable) or isinstance(searchpath, str):
            searchpath = [searchpath]

        self.searchpath = list(searchpath)
        self.encoding = encoding
        self.followlinks = followlinks

    def get_source(self, environment, template):
        pieces = split_template_path(template)
        for searchpath in self.searchpath:
            filename = os.path.join(searchpath, *pieces)

            f = QFile(filename)
            if not f.exists():
                continue
            if not f.open(QIODevice.ReadOnly):
                continue
            contents = f.readAll().data().decode(self.encoding)
            f.close()

            dt = QFileInfo(f).fileTime(QFile.FileModificationTime)

            def uptodate():
                return QFileInfo(filename).fileTime(QFile.FileModificationTime) == dt

            return contents, filename, uptodate
        raise TemplateNotFound(template)

    def list_templates(self):
        found = set()
        for searchpath in self.searchpath:
            d = QDir(searchpath)
            it_flag = QDirIterator.Subdirectories
            if self.followlinks:
                it_flag |= QDirIterator.FollowSymlinks
            it_filter = QDir.Files | QDir.NoDotAndDotDot | QDir.Hidden | QDir.Readable
            if not self.followlinks:
                it_filter |= QDir.NoSymLinks
            it = QDirIterator(searchpath, it_filter, it_flag)
            while it.hasNext():
                it.next()
                found.add(d.relativeFilePath(it.filePath()))
        return sorted(found)


# Carga de plantillas desde recursos Qt (:/plantillas/)
qloader = QFileSystemLoader(":/plantillas/")
env = Environment(loader=qloader)
env.globals.update(zip=zip, all=all, enums=enums)
env.filters["convertir_unidad"] = convertir_unidad


def render_plantilla(plantilla: str, **kwargs) -> str:
    """Renderiza una plantilla a string."""
    plantilla_ = env.get_template(plantilla)
    return plantilla_.render(**kwargs)


class Reporte:
    """
    Renderiza una plantilla a Markdown y permite exportar a HTML / PDF / DOCX / ODT / MD.
    """

    def __init__(
        self,
        plantilla: str,
        estructura: Union["Edificio", "Cartel", "CubiertaAislada"],
        unidades: Dict[str, "Unidad"],
    ) -> None:
        """
        Args:
            plantilla: La plantilla a utilizar (ruta dentro de :/plantillas/).
            estructura: La estructura desde la cual se renderizan los resultados.
            unidades: Unidades a usar en la plantilla.
        """
        self._plantilla = plantilla
        self._estructura = estructura
        self._unidades = unidades

        # Render inicial a Markdown (queda cacheado en self._texto_md)
        self._texto_md = render_plantilla(
            plantilla, estructura=estructura, unidades=unidades
        )

    def _render_markdown(self) -> str:
        """Devuelve el Markdown ya renderizado."""
        return self._texto_md

    def exportar(
        self,
        formato: str,                 # "html" | "pdf" | "docx" | "odt" | "md"
        nombre_archivo: Optional[str] = None,
        css: Optional[str] = None,
        referencia_doc: Optional[str] = None,
        papel: Optional[dict] = None,  # {"left":mm,"top":mm,"right":mm,"bottom":mm,"paperwidth":mm,"paperheight":mm}
    ):
        md = self._render_markdown()
        formato = formato.lower()

        # HTML: podés devolver string (lo usás para la vista previa del QWebEngineView)
        if formato == "html":
            extra_args = []
            if css:
                extra_args += ["-c", css]
            html = pypandoc.convert_text(md, to="html", format="md", extra_args=extra_args)
            return html

        # Para los demás formatos SIEMPRE hay que escribir un archivo
        if not nombre_archivo:
            raise RuntimeError(
                "Debe proporcionar 'nombre_archivo' para exportar a formatos no-HTML."
            )

        destino = Path(nombre_archivo)
        ext_map = {"pdf": ".pdf", "docx": ".docx", "odt": ".odt", "md": ".md"}
        sufijo = ext_map.get(formato, f".{formato}")
        if destino.suffix.lower() != sufijo:
            destino = destino.with_suffix(sufijo)

        # MD plano: escribir y listo
        if formato == "md":
            destino.write_text(md, encoding="utf-8")
            return str(destino)

        extra_args = []

        # Estilos de referencia para Word/LibreOffice
        if referencia_doc and formato in ("docx", "odt"):
            extra_args += [f"--reference-doc={referencia_doc}"]

        # PDF vía LaTeX (xelatex); márgenes/tamaño con geometry si se proporciona
        if formato == "pdf":
            extra_args += ["--pdf-engine=xelatex"]
            if papel:
                geom_parts = []
                for k in ("left", "right", "top", "bottom"):
                    if k in papel:
                        geom_parts.append(f"{k}={papel[k]}mm")
                if "paperwidth" in papel and "paperheight" in papel:
                    geom_parts.append(f"paperwidth={papel['paperwidth']}mm")
                    geom_parts.append(f"paperheight={papel['paperheight']}mm")
                if geom_parts:
                    extra_args += ["-V", f"geometry:{','.join(geom_parts)}"]

        # DOCX/ODT/PDF: convertir desde el Markdown a archivo
        pypandoc.convert_text(
            md,
            to=formato,
            format="md",
            outputfile=str(destino),   # requerido para PDF
            extra_args=extra_args,
        )
        return str(destino)
