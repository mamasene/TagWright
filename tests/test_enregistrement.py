"""Ouverture et enregistrement : ne jamais perdre le travail ni l'original."""
import os

import pikepdf
import pytest

from tagwright.core import document as mod_document
from tagwright.core.document import Document, DocumentError


def _pdf(chemin, pages=1):
    with pikepdf.new() as pdf:
        for _ in range(pages):
            pdf.add_blank_page()
        pdf.save(chemin)
    return str(chemin)


def _titrer(doc, titre):
    meta = doc.lire_metadonnees()
    meta.titre = titre
    doc.appliquer_metadonnees(meta)


def _titre_sur_disque(chemin):
    doc = Document()
    doc.ouvrir(chemin)
    titre = doc.lire_metadonnees().titre
    doc.fermer()
    return titre


def test_ouverture_ratee_garde_le_document(tmp_path):
    doc = Document()
    bon = _pdf(tmp_path / "bon.pdf")
    doc.ouvrir(bon)
    _titrer(doc, "En cours")
    casse = tmp_path / "casse.pdf"
    casse.write_bytes(b"pas un pdf")
    with pytest.raises(DocumentError):
        doc.ouvrir(str(casse))
    assert doc.est_ouvert and doc.chemin == bon
    assert doc.lire_metadonnees().titre == "En cours"


def test_enregistrer_sous_le_meme_nom(tmp_path):
    chemin = _pdf(tmp_path / "a.pdf")
    doc = Document()
    doc.ouvrir(chemin)
    _titrer(doc, "Nouveau")
    assert doc.enregistrer_sous(chemin) == []
    assert _titre_sur_disque(chemin) == "Nouveau"


def test_bak_garde_la_version_d_avant_la_session(tmp_path):
    chemin = _pdf(tmp_path / "a.pdf")
    original = (tmp_path / "a.pdf").read_bytes()
    doc = Document()
    doc.ouvrir(chemin)
    for titre in ("Un", "Deux"):
        _titrer(doc, titre)
        doc.ecraser_original()
    assert (tmp_path / "a.pdf.bak").read_bytes() == original
    assert _titre_sur_disque(chemin) == "Deux"


@pytest.mark.parametrize("etape", ["replace", "relecture"])
def test_echec_sans_perte(tmp_path, monkeypatch, etape):
    chemin = _pdf(tmp_path / "a.pdf")
    original = (tmp_path / "a.pdf").read_bytes()
    doc = Document()
    doc.ouvrir(chemin)
    _titrer(doc, "En cours")

    def refuser(*args):
        raise PermissionError("fichier verrouillé")

    with monkeypatch.context() as m:
        if etape == "replace":
            m.setattr(mod_document.os, "replace", refuser)
        else:
            m.setattr(mod_document, "_ouvrir_octets", refuser)
        with pytest.raises(DocumentError):
            doc.ecraser_original()

    assert (tmp_path / "a.pdf").read_bytes() == original
    assert not [n for n in os.listdir(tmp_path) if n.endswith(".tmp")]
    # Le travail est intact : on peut réessayer.
    doc.ecraser_original()
    assert _titre_sur_disque(chemin) == "En cours"


def test_validations_non_ecrites_donnent_un_avertissement(
        tmp_path, monkeypatch):
    doc = Document()
    doc.ouvrir(_pdf(tmp_path / "a.pdf"))

    def refuser(chemin):
        raise PermissionError("refusé")

    monkeypatch.setattr(doc.validations, "enregistrer", refuser)
    assert len(doc.enregistrer_sous(str(tmp_path / "b.pdf"))) == 1
    assert (tmp_path / "b.pdf").exists()


def test_auteurs_multiples_conserves(tmp_path):
    chemin = _pdf(tmp_path / "a.pdf")
    auteurs = ["Diop, Awa", "Jean Martin"]
    with pikepdf.open(chemin, allow_overwriting_input=True) as pdf:
        with pdf.open_metadata() as xmp:
            xmp["dc:creator"] = auteurs
        pdf.save(chemin)

    def lire():
        with pikepdf.open(chemin) as pdf, pdf.open_metadata() as xmp:
            return list(xmp["dc:creator"])

    doc = Document()
    doc.ouvrir(chemin)
    _titrer(doc, "Titre seul modifié")
    doc.ecraser_original()
    assert lire() == auteurs

    meta = doc.lire_metadonnees()
    assert meta.auteur == "Diop, Awa; Jean Martin"
    meta.auteur += "; Lina Roy"
    doc.appliquer_metadonnees(meta)
    doc.ecraser_original()
    assert lire() == auteurs + ["Lina Roy"]
