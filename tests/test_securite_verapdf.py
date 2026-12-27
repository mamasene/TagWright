"""Lancement de veraPDF : aucun nom de fichier ne doit exécuter de commande."""
import os

import pikepdf
import pytest

from tagwright.core import verapdf

NOMS = [
    "x&echo.INJECTE&rem.pdf",
    "x%PATH%.pdf",
    "x^&echo.INJECTE.pdf",
    "l'été à l'école.pdf",
    "-f ua2.pdf",
    "ŋaari xët عربي.pdf",
]

XML = ('<report><jobs><job><validationReport profileName="PDF/UA-1" '
       'isCompliant="true"><details passedRules="1" failedRules="0" '
       'passedChecks="1" failedChecks="0"/></validationReport></job></jobs>'
       '</report>')


def _pdf(dossier, nom):
    chemin = dossier / nom
    with pikepdf.new() as pdf:
        pdf.add_blank_page()
        pdf.save(chemin)
    return str(chemin)


def _fausse_installation(tmp_path):
    (tmp_path / "vera" / "bin").mkdir(parents=True)
    (tmp_path / "vera" / "bin" / "cli.jar").write_bytes(b"")
    bat = tmp_path / "vera" / "verapdf.bat"
    bat.write_text("@echo off\n")
    return str(bat)


class FauxProcessus:
    returncode = 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def communicate(self, timeout=None):
        return XML, ""


@pytest.mark.parametrize("nom", NOMS)
def test_nom_hostile_jamais_transmis(tmp_path, monkeypatch, nom):
    exe = _fausse_installation(tmp_path)
    monkeypatch.setattr(verapdf, "trouver_verapdf", lambda c=None: exe)
    monkeypatch.setattr(verapdf, "trouver_java", lambda: str(tmp_path))
    appels = []

    def faux_run(cmd, **options):
        appels.append((cmd, options))
        assert os.path.isfile(cmd[-1])
        return FauxProcessus()

    monkeypatch.setattr(verapdf.subprocess, "Popen", faux_run)
    chemin = _pdf(tmp_path, nom)
    rapport = verapdf.valider(chemin)

    (cmd, options), = appels
    assert isinstance(cmd, list) and options["shell"] is False
    assert not cmd[0].lower().endswith((".bat", ".cmd"))
    assert os.path.basename(cmd[-1]) == "document.pdf"
    assert not any(nom in argument for argument in cmd)
    assert not os.path.exists(cmd[-1]), "la copie doit être supprimée"
    assert rapport.empreinte == verapdf.empreinte_fichier(chemin)


def test_bat_sans_jar_refuse(tmp_path):
    bat = tmp_path / "verapdf.bat"
    bat.write_text("@echo off\n")
    with pytest.raises(verapdf.VeraPDFIndisponible):
        verapdf.commande_verapdf(str(bat))


@pytest.mark.skipif(
    verapdf.trouver_verapdf() is None or not verapdf.java_disponible(),
    reason="veraPDF ou Java non installé")
def test_vrai_verapdf_nom_hostile(tmp_path):
    rapport = verapdf.valider(_pdf(tmp_path, NOMS[0]))
    assert rapport.erreur == ""
    assert rapport.regles_echouees > 0
    assert "INJECTE" not in rapport.diagnostic.split("Sortie standard")[-1]


def test_annulation_arrete_le_programme():
    import subprocess
    import sys
    import threading
    import time
    annulation = threading.Event()
    threading.Timer(0.5, annulation.set).start()
    debut = time.monotonic()
    with pytest.raises(verapdf.ValidationAnnulee):
        verapdf._attendre([sys.executable, "-c", "import time; time.sleep(30)"],
                          60, annulation, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True)
    assert time.monotonic() - debut < 10
