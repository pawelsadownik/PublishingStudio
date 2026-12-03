"""Shared entry points for the studio's PDF exports and on-screen print proofs."""

from __future__ import annotations

from pathlib import Path
from shutil import which
import subprocess

from .layout_cover import cover
from .layout_interior import interior
from .layout_templates import default_template, inspect_template, template_mismatches, template_path


__all__ = ["cover", "default_template", "inspect_template", "interior", "render_page", "template_mismatches", "template_path"]


def render_page(pdf_bytes: bytes, index: int = 0, width: int = 900) -> bytes:
    """Rasterize the exact PDF page that a print proof or export would show."""
    if index < 0 or width < 100 or width > 2000:
        raise ValueError("Nieprawidłowy numer lub rozmiar strony podglądu.")
    try:
        import pymupdf
    except ImportError:
        pymupdf = None
    if pymupdf is not None:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf:
            if index >= len(pdf):
                raise ValueError("Wybrana strona PDF nie istnieje.")
            page = pdf[index]
            scale = width / page.rect.width
            pixels = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
            return pixels.tobytes("png")

    bundled = Path.home() / ".cache" / "codex-runtimes" / "codex-primary-runtime" / "dependencies" / "native"
    executable = which("pdftoppm") or next(iter(bundled.glob("poppler*/**/pdftoppm.exe")), None)
    if not executable:
        raise RuntimeError("Podgląd PNG wymaga zainstalowanego PyMuPDF lub programu pdftoppm.")
    number = str(index + 1)
    result = subprocess.run([str(executable), "-f", number, "-l", number, "-scale-to-x", str(width),
                             "-scale-to-y", "-1", "-singlefile", "-png"], input=pdf_bytes,
                            capture_output=True, timeout=20, check=False,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode or not result.stdout.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Nie udało się odczytać wybranej strony podglądu PDF.")
    return result.stdout
