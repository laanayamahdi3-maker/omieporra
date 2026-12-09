"""Preparación común de los tests: se ejecutan desde la carpeta del repositorio,
igual que el programa en GitHub Actions."""
import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))


@pytest.fixture(autouse=True)
def en_la_raiz(monkeypatch):
    monkeypatch.chdir(RAIZ)


def fichero_omie(dia, precios):
    """Texto con el mismo formato que un marginalpdbc de OMIE (precio de Portugal = España)."""
    lineas = ["MARGINALPDBC;"]
    for i, p in enumerate(precios, start=1):
        lineas.append(f"{dia.year};{dia.month:02d};{dia.day:02d};{i};{p:.2f};{p:.2f};")
    lineas.append("*")
    return "\n".join(lineas) + "\n"


os.environ.setdefault("MPLBACKEND", "Agg")
