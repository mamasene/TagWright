"""
Lecture et écriture des métadonnées d'accessibilité d'un PDF.

Ce module ne connaît RIEN de l'interface. Il prend un objet pikepdf.Pdf
et lit/écrit les métadonnées. On peut le tester seul, sans wxPython.

Points d'accessibilité importants gérés ici :

1. Le TITRE doit exister (exigence PDF/UA). On l'écrit dans XMP (dc:title)
   ET dans DocumentInfo — pikepdf synchronise les deux via open_metadata().

2. La LANGUE est un cas À PART. Les lecteurs d'écran la lisent depuis
   l'entrée /Lang du catalogue racine du PDF, PAS depuis XMP. C'est une
   exigence PDF/UA. Beaucoup d'outils l'oublient. On l'écrit donc
   directement sur pdf.Root.Lang.

3. La métadonnée "ViewerPreferences /DisplayDocTitle = true" demande au
   lecteur d'afficher le TITRE plutôt que le nom de fichier dans la barre
   de titre. C'est recommandé PDF/UA. On le lit et on l'expose.
"""

from dataclasses import dataclass
import pikepdf


@dataclass
class Metadonnees:
    """Conteneur simple des métadonnées éditables."""
    titre: str = ""
    langue: str = ""
    auteur: str = ""
    sujet: str = ""
    mots_cles: str = ""
    afficher_titre: bool = False  # ViewerPreferences/DisplayDocTitle


def lire_metadonnees(pdf: pikepdf.Pdf) -> Metadonnees:
    """Lit les métadonnées du PDF et les renvoie dans un objet Metadonnees."""
    meta = Metadonnees()

    with pdf.open_metadata() as xmp:
        meta.titre = _premier(xmp.get("dc:title", ""))
        meta.auteur = _joindre(xmp.get("dc:creator", ""))
        meta.sujet = _premier(xmp.get("dc:description", ""))
        # Les mots-clés vivent dans pdf:Keywords (chaîne) côté XMP.
        meta.mots_cles = _texte(xmp.get("pdf:Keywords", ""))

    # Repli sur DocumentInfo si XMP est vide (vieux PDF sans XMP).
    info = pdf.docinfo
    if not meta.titre and "/Title" in info:
        meta.titre = str(info["/Title"])
    if not meta.auteur and "/Author" in info:
        meta.auteur = str(info["/Author"])
    if not meta.sujet and "/Subject" in info:
        meta.sujet = str(info["/Subject"])
    if not meta.mots_cles and "/Keywords" in info:
        meta.mots_cles = str(info["/Keywords"])

    # Langue : lue depuis le catalogue racine, pas XMP.
    if "/Lang" in pdf.Root:
        meta.langue = str(pdf.Root.Lang)

    # DisplayDocTitle dans ViewerPreferences.
    meta.afficher_titre = _lire_display_doc_title(pdf)

    return meta


def ecrire_metadonnees(pdf: pikepdf.Pdf, meta: Metadonnees) -> None:
    """
    Écrit les métadonnées dans le PDF (en mémoire ; il faudra ensuite save()).

    Met à jour XMP + DocumentInfo (titre, auteur, sujet, mots-clés) de façon
    synchronisée, plus /Lang sur le catalogue et DisplayDocTitle.
    """
    with pdf.open_metadata(update_docinfo=True) as xmp:
        # dc:title et dc:description sont des "Lang Alt" : pikepdf les gère
        # mieux en scalaire. dc:creator est un "Seq" (liste ordonnée d'auteurs).
        _poser_ou_effacer(xmp, "dc:title", meta.titre)
        # Auteurs inchangés : on n'y touche pas, pour garder la liste exacte.
        if meta.auteur.strip() != _joindre(xmp.get("dc:creator", "")).strip():
            auteurs = separer_auteurs(meta.auteur)
            if auteurs:
                xmp["dc:creator"] = auteurs
            elif "dc:creator" in xmp:
                del xmp["dc:creator"]
        _poser_ou_effacer(xmp, "dc:description", meta.sujet)
        _poser_ou_effacer(xmp, "pdf:Keywords", meta.mots_cles)

    # Langue : on l'écrit sur le catalogue racine (exigence lecteur d'écran).
    if meta.langue.strip():
        pdf.Root.Lang = pikepdf.String(meta.langue.strip())
    elif "/Lang" in pdf.Root:
        del pdf.Root.Lang

    # DisplayDocTitle : afficher le titre plutôt que le nom de fichier.
    _ecrire_display_doc_title(pdf, meta.afficher_titre)


# ----------------------------------------------------------------- utilitaires

def _lire_display_doc_title(pdf: pikepdf.Pdf) -> bool:
    try:
        vp = pdf.Root.get("/ViewerPreferences")
        if vp is not None and "/DisplayDocTitle" in vp:
            return bool(vp["/DisplayDocTitle"])
    except Exception:
        pass
    return False


def _ecrire_display_doc_title(pdf: pikepdf.Pdf, valeur: bool) -> None:
    if "/ViewerPreferences" not in pdf.Root:
        pdf.Root.ViewerPreferences = pdf.make_indirect(pikepdf.Dictionary())
    pdf.Root.ViewerPreferences.DisplayDocTitle = valeur


def _poser_ou_effacer(xmp, cle, valeur):
    """Pose la valeur si non vide, sinon supprime la clé."""
    valeur = (valeur or "").strip()
    if valeur:
        xmp[cle] = valeur
    elif cle in xmp:
        del xmp[cle]


def _premier(v):
    """XMP renvoie parfois une liste ; on prend le premier élément."""
    if isinstance(v, (list, tuple)):
        return str(v[0]) if v else ""
    return str(v) if v else ""


def _joindre(v):
    """
    dc:creator est une liste d'auteurs ; on les joint par des points-virgules,
    car une virgule peut faire partie d'un nom (« Diop, Awa »).
    """
    if isinstance(v, (list, tuple)):
        return "; ".join(str(x) for x in v)
    return str(v) if v else ""


def separer_auteurs(texte: str) -> list:
    """« Awa Diop; Jean Martin » -> ["Awa Diop", "Jean Martin"]"""
    return [a.strip() for a in (texte or "").split(";") if a.strip()]


def _texte(v):
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    return str(v) if v else ""


# --------------------------------------------------------------------------
# Marqueur d'identification PDF/UA (clause 5 du Protocole Matterhorn).
#
# Ce marqueur est une métadonnée XMP qui DÉCLARE la conformité PDF/UA. Les
# validateurs (veraPDF, PAC) le cherchent AVANT de lancer leurs tests : s'il
# manque, le document ne peut pas être traité comme PDF/UA, même parfaitement
# balisé.
#
# IMPORTANT (déontologie d'auditeur) : ce marqueur ATTESTE la conformité. Il
# ne doit être posé qu'en ÉTAPE FINALE, une fois le reste corrigé — sinon le
# document « ment » sur sa conformité. L'interface doit le rappeler.
# --------------------------------------------------------------------------

# Namespace officiel du schéma d'identification PDF/UA.
_PDFUA_NS_URI = "http://www.aiim.org/pdfua/ns/id/"
_PDFUA_NS_PREFIXE = "pdfuaid"


def lire_marqueur_pdfua(pdf: pikepdf.Pdf) -> int:
    """
    Renvoie le numéro de partie PDF/UA déclaré (1 ou 2), ou 0 si absent.
    """
    try:
        with pdf.open_metadata() as xmp:
            val = xmp.get("pdfuaid:part", "")
            val = _premier(val).strip()
            if val.isdigit():
                return int(val)
    except Exception:
        pass
    return 0


def definir_marqueur_pdfua(pdf: pikepdf.Pdf, partie: int = 1) -> None:
    """
    Pose le marqueur d'identification PDF/UA (par défaut PDF/UA-1).

    partie=1 -> PDF/UA-1 (ISO 14289-1), le cas courant.
    partie=2 -> PDF/UA-2 (ISO 14289-2).
    """
    if partie not in (1, 2):
        raise ValueError("La partie PDF/UA doit être 1 ou 2.")
    with pdf.open_metadata() as xmp:
        try:
            xmp.register_xml_namespace(_PDFUA_NS_URI, _PDFUA_NS_PREFIXE)
        except Exception:
            pass
        xmp["pdfuaid:part"] = str(partie)


def retirer_marqueur_pdfua(pdf: pikepdf.Pdf) -> None:
    """Retire le marqueur d'identification PDF/UA, s'il est présent."""
    try:
        with pdf.open_metadata() as xmp:
            if "pdfuaid:part" in xmp:
                del xmp["pdfuaid:part"]
    except Exception:
        pass
