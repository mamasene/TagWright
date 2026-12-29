"""L'assistant Gemini, sans jamais appeler Google."""
import base64
import io
import json
import sys
import urllib.error
import uuid

import pytest

from tagwright.core import coffre, gemini
from tagwright.core.structure import NoeudStructure


def _repondre(monkeypatch, corps, vues=None):
    def ouvrir(requete):
        if vues is not None:
            vues.append(requete)
        if isinstance(corps, Exception):
            raise corps
        return io.BytesIO(json.dumps(corps).encode())
    monkeypatch.setattr(gemini, "_ouvrir", ouvrir)


def _sortie(texte, status="completed"):
    return {"status": status, "steps": [
        {"type": "thought", "summary": [{"type": "text", "text": "secret"}]},
        {"type": "model_output",
         "content": [{"type": "text", "text": texte}]}]}


def test_ce_qui_est_envoye(monkeypatch):
    vues: list = []
    _repondre(monkeypatch, _sortie("« Une carte\n du parc »"), vues)
    r = gemini.decrire(b"PNG", "cle-secrete", "gemini-3.8-flash", "fr-FR",
                       "avant [image] " + "x" * 2000)
    assert r == "Une carte du parc"
    requete = vues[0]
    corps = json.loads(requete.data)
    assert corps["store"] is False                  # rien n'est conservé
    assert base64.b64decode(corps["input"][0]["data"]) == b"PNG"
    assert len(corps["input"][1]["text"]) < gemini.CONTEXTE + 200
    assert "fr-FR" in corps["system_instruction"]
    assert requete.full_url.startswith(
        "https://generativelanguage.googleapis.com/")
    assert "cle-secrete" not in requete.full_url
    assert "cle-secrete" not in requete.data.decode()


@pytest.mark.parametrize("code, mot", [
    (401, "refuse cette clé"), (429, "limite"), (404, "modèle"),
    (402, "crédit"), (503, "indisponible"), (418, "418")])
def test_erreurs_expliquees(monkeypatch, code, mot):
    _repondre(monkeypatch, urllib.error.HTTPError(
        "https://x", code, "", {}, io.BytesIO(b'{"error":{"code":"x"}}')))
    with pytest.raises(gemini.GeminiError, match=mot) as e:
        gemini.decrire(b"", "cle-secrete", "m")
    assert "cle-secrete" not in str(e.value)


def test_cle_invalide_en_400(monkeypatch):
    _repondre(monkeypatch, urllib.error.HTTPError(
        "https://x", 400, "", {}, io.BytesIO(
            b'[{"error":{"code":400,"details":[{"reason":"API_KEY_INVALID"}]}}]'
        )))
    with pytest.raises(gemini.GeminiError, match="refuse cette clé"):
        gemini.verifier("abc", "m")


def test_reponses_inutilisables(monkeypatch):
    for corps in ({}, {"steps": None}, _sortie("  "), [],
                  _sortie("coupé", "incomplete")):
        _repondre(monkeypatch, corps)
        with pytest.raises(gemini.GeminiError):
            gemini.decrire(b"", "c", "m")
    _repondre(monkeypatch, urllib.error.URLError("x"))
    with pytest.raises(gemini.GeminiError, match="Internet"):
        gemini.decrire(b"", "c", "m")


def test_cle_et_modele_mal_ecrits():
    for cle, modele in (("", "m"), ("a b", "m"), ("clé", "m"),
                        ("abc", "../x"), ("abc", "")):
        with pytest.raises(gemini.GeminiError):
            gemini.verifier(cle, modele)


def test_texte_autour():
    image = NoeudStructure("Figure")
    racine = NoeudStructure("Document", enfants=[
        NoeudStructure("P", "un"), NoeudStructure("P", "deux"), image,
        NoeudStructure("P", "trois")])
    assert gemini.texte_autour(racine, image) == "un deux [image] trois"
    assert gemini.texte_autour(racine, NoeudStructure("P")) == ""


def test_seule_l_image_est_decoupee():
    import pikepdf
    from PIL import Image
    pdf = pikepdf.new()
    page = pdf.add_blank_page(page_size=(200, 100))
    page.Contents = pdf.make_stream(
        b"1 0 0 rg 0 0 200 100 re f 0 0 1 rg 50 20 40 30 re f")
    tampon = io.BytesIO()
    pdf.save(tampon)
    image = Image.open(io.BytesIO(gemini.image_de(
        tampon.getvalue(), 0, (50, 20, 90, 50), (0, 0, 200, 100))))
    assert image.width / image.height == pytest.approx(4 / 3, abs=.05)
    assert image.getpixel((5, 5)) == (0, 0, 255)
    assert image.getpixel((image.width - 5, image.height - 5)) == (0, 0, 255)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows seulement")
def test_coffre():
    nom = f"TagWright/essai-{uuid.uuid4()}"
    assert coffre.lire(nom) == ""
    try:
        coffre.ecrire(nom, "valeur d'essai é")
        assert coffre.lire(nom) == "valeur d'essai é"
    finally:
        coffre.effacer(nom)
    assert coffre.lire(nom) == ""
    coffre.effacer(nom)                             # déjà effacée : sans effet
