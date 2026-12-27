"""Ligne de commande, lots, API et formats JSON."""
import json
import os
import re
import time
from html.parser import HTMLParser
from pathlib import Path

import pikepdf
import pytest
from pikepdf import Array, Dictionary, Name, String
from test_corrections import TROIS, Atelier

import tagwright
from tagwright import api, cli, lots
from tagwright.core.document import DocumentError

SCHEMAS = Path(tagwright.__file__).parent / "schemas"
_TYPES = {"object": dict, "array": list, "string": str, "integer": int,
          "number": (int, float), "boolean": bool, "null": type(None)}


def valider(valeur, schema, ou="$"):
    """La partie de JSON Schema que nos schémas utilisent."""
    connus = {"$schema", "title", "description", "type", "properties",
              "required", "items", "enum", "const", "anyOf", "minimum",
              "additionalProperties"}
    assert not set(schema) - connus, set(schema) - connus
    if "anyOf" in schema:
        fautes = []
        for s in schema["anyOf"]:
            try:
                return valider(valeur, s, ou)
            except AssertionError as e:
                fautes.append(str(e))
        raise AssertionError(fautes)
    if "const" in schema:
        assert valeur == schema["const"], ou
    if "enum" in schema:
        assert valeur in schema["enum"], (ou, valeur)
    if "type" in schema:
        types = schema["type"]
        types = [types] if isinstance(types, str) else types
        assert any(isinstance(valeur, _TYPES[t]) and not (
            isinstance(valeur, bool) and t in ("integer", "number"))
            for t in types), (ou, valeur, types)
    if "minimum" in schema and valeur is not None:
        assert valeur >= schema["minimum"], ou
    if isinstance(valeur, dict):
        for cle in schema.get("required", []):
            assert cle in valeur, f"{ou}.{cle} manque"
        for cle, v in valeur.items():
            s = schema.get("properties", {}).get(
                cle, schema.get("additionalProperties"))
            assert s is not None or "properties" not in schema, \
                f"{ou}.{cle} absent du schéma"
            if s:
                valider(v, s, f"{ou}.{cle}")
    if isinstance(valeur, list) and "items" in schema:
        for i, v in enumerate(valeur):
            valider(v, schema["items"], f"{ou}[{i}]")


def schema(nom):
    return json.loads((SCHEMAS / f"tagwright-{nom}-1.json").read_text(
        encoding="utf-8"))


@pytest.fixture
def dossier(tmp_path):
    """Deux documents non balisés, un illisible, et un fichier étranger."""
    d = tmp_path / "docs"
    (d / "sous dossier").mkdir(parents=True)
    a = Atelier(tmp_path, TROIS, baliser=False)
    a.pdf.save(d / "un.pdf")
    a.pdf.save(d / "sous dossier" / "été & #1.PDF")
    a.doc.fermer()
    (d / "abime.pdf").write_bytes(b"pas un PDF")
    (d / "notes.txt").write_text("rien")
    return d


# --------------------------------------------------------------- audit

def test_audit_codes_et_texte(dossier, capsys):
    assert cli.main(["audit", str(dossier / "un.pdf")]) == cli.ERREURS
    sortie, suivi = capsys.readouterr()
    assert "DOC-01" in sortie and "à juger par une personne" in sortie
    assert "1 sur 1 : un.pdf" in suivi
    assert cli.main(["audit", str(dossier), "--silencieux"]) == cli.ECHEC
    sortie, suivi = capsys.readouterr()
    assert "3 documents, 2 avec des erreurs certaines, 1 en échec" in sortie
    assert suivi == ""


def test_audit_n_ecrit_rien(dossier):
    avant = {p: p.read_bytes() for p in dossier.rglob("*") if p.is_file()}
    cli.main(["audit", str(dossier), "--silencieux"])
    assert {p: p.read_bytes() for p in dossier.rglob("*")
            if p.is_file()} == avant


def test_audit_json_conforme_aux_schemas(dossier, capsys):
    cli.main(["audit", str(dossier), "--json"])
    texte = capsys.readouterr().out
    assert texte.isascii()          # lisible quel que soit l'encodage
    lot = json.loads(texte)
    valider(lot, schema("lot"))
    entiers = [d["audit"] for d in lot["documents"] if "audit" in d]
    assert len(entiers) == 2
    for audit in entiers:
        valider(audit, schema("audit"))
    assert [d["fichier"] for d in lot["documents"]] == [
        "abime.pdf", "un.pdf", "sous dossier/été & #1.PDF"]


def test_sans_erreur_certaine_code_zero(tmp_path, capsys):
    a = Atelier(tmp_path, TROIS)
    a.doc.appliquer_metadonnees(_meta("Titre", "fr-FR"))
    a.pdf.save(tmp_path / "bon.pdf")
    a.doc.fermer()
    assert cli.main(["audit", str(tmp_path / "bon.pdf")]) == cli.OK
    assert "critère(s) à juger" in capsys.readouterr().out


def _meta(titre, langue):
    from tagwright.core.metadata import Metadonnees
    return Metadonnees(titre=titre, langue=langue, afficher_titre=True)


@pytest.mark.parametrize("arguments", [
    ["audit"], ["inconnue"], ["audit", "x", "--delai", "0"],
    ["fix", "x"], ["fix", "x", "-o", "y", "--langue", "français"], ["report", "x"], ["--silencieux"]])
def test_commande_incorrecte(arguments):
    with pytest.raises(SystemExit) as e:
        cli.main(arguments)
    assert e.value.code == cli.USAGE


def test_cible_absente_ou_vide(tmp_path, capsys):
    assert cli.main(["audit", str(tmp_path / "rien.pdf")]) == cli.USAGE
    assert cli.main(["audit", str(tmp_path)]) == cli.USAGE
    assert "Aucun PDF" in capsys.readouterr().err


def test_verapdf_absent_dit_avant_de_commencer(dossier, monkeypatch, capsys):
    from tagwright.core import verapdf
    monkeypatch.setattr(verapdf, "trouver_verapdf", lambda c=None: None)
    assert cli.main(["audit", str(dossier), "--verapdf"]) == cli.USAGE
    assert "veraPDF" in capsys.readouterr().err


# ---------------------------------------------------------- tableau de bord

class _Page(HTMLParser):
    def __init__(self, texte):
        super().__init__()
        self.liens, self.balises = [], []
        self.feed(texte)

    def handle_starttag(self, balise, attributs):
        self.balises.append((balise, dict(attributs)))
        if balise == "a":
            self.liens.append(dict(attributs)["href"])


def test_rapports_et_tableau_de_bord(dossier, tmp_path):
    from urllib.parse import unquote
    sortie = tmp_path / "bilan"
    commande = ["report", str(dossier), "-o", str(sortie), "--silencieux"]
    assert cli.main(commande) == cli.ECHEC
    page = _Page((sortie / "index.html").read_text(encoding="utf-8"))
    assert ("html", {"lang": "fr"}) in page.balises
    assert len(page.liens) == 2
    for lien in page.liens:
        assert (sortie / unquote(lien)).is_file()
    assert [b for b, _ in page.balises].count("h1") == 1
    lot = json.loads((sortie / "resultats.json").read_text(encoding="utf-8"))
    valider(lot, schema("lot"))
    csv = (sortie / "resultats.csv").read_text(encoding="utf-8-sig")
    assert len(csv.splitlines()) == 4

    # On ne remplace rien sans le demander.
    assert cli.main(commande) == cli.USAGE
    assert cli.main([*commande, "--remplacer"]) == cli.ECHEC


def test_nom_de_fichier_hostile_dans_le_tableau():
    from tagwright.core import tableau_de_bord
    donnees = {"date_iso": "2026-12-27T10:00:00+00:00", "resume": dict.fromkeys(
        ("documents", "echecs", "avec_erreurs", "non_balises", "erreurs",
         "a_verifier", "pages"), 1), "documents": [
        {"fichier": "=<script>.pdf", "etat": "échec",
         "message": "<b>", "rapport": None}]}
    from tagwright.core.rapport_audit import Lien, _en_html, page_html
    html = page_html("x", tableau_de_bord.plan(donnees))
    assert "<script>" not in html and "<b>" not in html
    assert "'=<script>" in tableau_de_bord.generer_csv(donnees)
    assert 'href="./javascript%3Aalert%281%29"' in _en_html(
        Lien("a", "javascript:alert(1)"))


def test_resultats_dans_le_dossier_audite_ignores(dossier):
    sortie = dossier / "resultats"
    sortie.mkdir()
    (sortie / "copie.pdf").write_bytes((dossier / "un.pdf").read_bytes())
    _, chemins = lots.trouver([str(dossier)], str(sortie))
    assert len(chemins) == 3


# --------------------------------------------------------------- correction

def test_fix_dossier(dossier, tmp_path, capsys):
    original = (dossier / "un.pdf").read_bytes()
    sortie = tmp_path / "corriges"
    commande = ["fix", str(dossier), "-o", str(sortie), "--tout",
                "--langue", "fr-FR", "--json", "--silencieux"]
    assert cli.main(commande) == cli.ECHEC          # abime.pdf
    donnees = json.loads(capsys.readouterr().out)
    valider(donnees, schema("correction"))
    un = donnees["documents"][1]
    assert un["avant"]["erreurs"] > 0 and un["apres"]["erreurs"] == 0
    assert any(a["a_relire"] for a in un["actions"])
    assert (dossier / "un.pdf").read_bytes() == original
    with pikepdf.open(sortie / "sous dossier" / "été & #1.PDF") as pdf:
        assert "/StructTreeRoot" in pdf.Root and pdf.Root.Lang == "fr-FR"
        from tagwright.core.metadata import lire_marqueur_pdfua
        assert lire_marqueur_pdfua(pdf) == 0
    assert cli.main(commande) == cli.USAGE          # copies déjà présentes


def test_fix_sans_option_ne_detecte_rien(dossier, tmp_path):
    sortie = tmp_path / "copie.pdf"
    r = api.corriger(str(dossier / "un.pdf"), str(sortie), titre="Mon titre")
    assert not any(a.a_relire for a in r.actions)
    with pikepdf.open(sortie) as pdf:
        assert "/StructTreeRoot" not in pdf.Root
    assert api.auditer(str(sortie)).donnees["metadonnees"]["titre"] \
        == "Mon titre"


def test_metadonnees_presentes_respectees(tmp_path):
    a = Atelier(tmp_path, TROIS)
    a.doc.appliquer_metadonnees(_meta("Ancien", "en-US"))
    a.pdf.save(tmp_path / "b.pdf")
    a.doc.fermer()
    r = api.corriger(str(tmp_path / "b.pdf"), str(tmp_path / "c.pdf"),
                     langue="fr-FR", titre="Nouveau")
    assert r.actions == []
    assert r.apres.donnees["metadonnees"]["langue"] == "en-US"


def test_original_jamais_remplace(dossier, tmp_path):
    un = str(dossier / "un.pdf")
    for sortie in (un, str(dossier)):
        assert cli.main(["fix", un, "-o", sortie, "--remplacer"]) == cli.USAGE
    with pytest.raises(DocumentError):
        api.corriger(un, un, remplacer=True)


def test_document_signe_refuse(dossier, tmp_path):
    chemin = tmp_path / "signe.pdf"
    with pikepdf.open(dossier / "un.pdf") as pdf:
        champ = pdf.make_indirect(Dictionary(
            FT=Name.Sig, T=String("s"), V=Dictionary(Type=Name.Sig)))
        pdf.Root.AcroForm = Dictionary(Fields=Array([
            Dictionary(T=String("groupe"), Kids=Array([champ]))]))
        pdf.save(chemin)
    with pytest.raises(DocumentError, match="signature"):
        api.corriger(str(chemin), str(tmp_path / "x.pdf"))
    assert not (tmp_path / "x.pdf").exists()


def test_titre_pour_un_seul_document(dossier, tmp_path):
    with pytest.raises(lots.LotError, match="seul"):
        lots.corriger([str(dossier)], str(tmp_path / "s"), titre="x")


# --------------------------------------------------- isolement des documents

def _travail(action):
    if action == "bloque":
        time.sleep(60)
    if action == "tombe":
        os._exit(3)
    if action == "erreur":
        raise ValueError("raison")
    return {"etat": "audité", "message": action}


def test_un_document_piege_n_arrete_pas_le_lot():
    actions = ["a", "bloque", "b", "tombe", "erreur", "c", "d"]
    suivi = []
    debut = time.monotonic()
    r = lots.repartir(_travail, [{"action": a} for a in actions], processus=2,
                      delai=4, suivi=lambda *x: suivi.append(x[0]))
    assert time.monotonic() - debut < 30
    assert [x["etat"] for x in r] == [
        "audité", "échec", "audité", "échec", "échec", "audité", "audité"]
    assert "Arrêté" in r[1]["message"] and "brutalement" in r[3]["message"]
    assert r[4]["message"] == "raison"
    assert suivi == list(range(1, 8))


# ----------------------------------------------------------- documentation

def test_options_documentees():
    texte = (Path(__file__).parent.parent / "docs"
             / "LIGNE_DE_COMMANDE.md").read_text(encoding="utf-8")
    p = cli.analyseur()
    commandes = p._subparsers._group_actions[0].choices
    assert set(commandes) == {"audit", "fix", "report"}
    for c in commandes.values():
        for action in c._actions:
            for option in action.option_strings:
                if option.startswith("--"):
                    assert re.search(re.escape(option) + r"\b", texte), option
