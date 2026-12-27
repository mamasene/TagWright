"""
Traiter beaucoup de documents.

Chaque document passe dans un processus à part : un PDF abîmé ou piégé qui
bloque ou fait tomber son processus n'arrête pas le lot.
"""

import json
import logging
import multiprocessing
import os
import time
import warnings
from collections import deque
from datetime import datetime
from multiprocessing import connection

from . import __version__
from .core import regles, tableau_de_bord

FORMAT = "tagwright-lot-1"
DELAI = 600                    # secondes par document


class LotError(Exception):
    """Le lot ne peut pas commencer."""


# --------------------------------------------------------------- fichiers

def trouver(cibles, exclu=None) -> tuple:
    """
    (dossier commun, [chemins]). Les dossiers sont parcourus en entier ; exclu
    (le dossier des résultats) est ignoré, sauf s'il est lui-même une cible.
    """
    trouves: list = []
    bases = []
    exclu = os.path.normcase(os.path.abspath(exclu)) if exclu else None
    for cible in map(os.path.abspath, cibles):
        if os.path.isfile(cible):
            bases.append(os.path.dirname(cible))
            trouves.append(cible)
        elif os.path.isdir(cible):
            bases.append(cible)
            for racine, dossiers, fichiers in os.walk(cible):
                dossiers[:] = sorted(
                    d for d in dossiers if not d.startswith(".")
                    and os.path.normcase(os.path.join(racine, d)) != exclu)
                trouves += [os.path.join(racine, f) for f in sorted(fichiers)
                            if f.lower().endswith(".pdf")
                            and not f.startswith(".")]
        else:
            raise LotError(f"Introuvable : {cible}")
    trouves = list(dict.fromkeys(trouves))
    if not trouves:
        raise LotError("Aucun PDF trouvé.")
    try:
        return os.path.commonpath(bases), trouves
    except ValueError:
        raise LotError("Les documents doivent être sur le même disque.") \
            from None


def verifier_libres(destinations, remplacer) -> None:
    if remplacer:
        return
    occupes = [d for d in destinations if os.path.lexists(d)]
    if occupes:
        raise LotError(
            f"{len(occupes)} fichier(s) existent déjà, dont {occupes[0]}. "
            "Choisissez un autre dossier, ou autorisez le remplacement "
            "(--remplacer).")


# -------------------------------------------------------------- processus

def _ouvrier(tuyau, travail):
    # Les remarques techniques des bibliothèques brouilleraient l'avancement.
    warnings.simplefilter("ignore")
    logging.disable(logging.WARNING)
    while (tache := tuyau.recv()) is not None:
        try:
            resultat = travail(**tache)
        except Exception as e:
            resultat = {"etat": "échec", "message": str(e) or repr(e)}
        tuyau.send(resultat)


class _Ouvrier:
    def __init__(self, travail):
        contexte = multiprocessing.get_context("spawn")
        self.tuyau, autre = contexte.Pipe()
        self.processus = contexte.Process(
            target=_ouvrier, args=(autre, travail), daemon=True)
        self.processus.start()
        autre.close()
        self.rang = None
        self.limite = 0.0

    def arreter(self):
        self.processus.kill()
        self.processus.join()
        self.tuyau.close()


def repartir(travail, taches, processus=None, delai=DELAI, suivi=None) -> list:
    """
    Exécute travail(**tache) pour chaque tâche et renvoie les résultats, des
    dictionnaires, dans l'ordre. suivi(faits, total, tâche, résultat) est
    appelé après chaque document.
    """
    resultats: list = [None] * len(taches)
    attente = deque(range(len(taches)))
    nombre = min(processus or max(1, min(4, (os.cpu_count() or 2) // 2)),
                 len(taches))
    ouvriers = [_Ouvrier(travail) for _ in range(nombre)]
    faits = 0

    def confier(ouvrier):
        ouvrier.rang = attente.popleft() if attente else None
        if ouvrier.rang is not None:
            ouvrier.limite = time.monotonic() + delai
            ouvrier.tuyau.send(taches[ouvrier.rang])

    try:
        for o in ouvriers:
            confier(o)
        while actifs := [o for o in ouvriers if o.rang is not None]:
            prets = connection.wait([o.tuyau for o in actifs], timeout=max(
                0.0, min(o.limite for o in actifs) - time.monotonic()))
            for i, o in enumerate(ouvriers):
                if o.rang is None:
                    continue
                if o.tuyau in prets:
                    try:
                        resultat = o.tuyau.recv()
                        perdu = False
                    except (EOFError, OSError):
                        resultat = {"etat": "échec", "message":
                                    "Le traitement s'est arrêté brutalement."}
                        perdu = True
                elif time.monotonic() >= o.limite:
                    resultat = {"etat": "échec", "message":
                                f"Arrêté après {delai} secondes."}
                    perdu = True
                else:
                    continue
                rang = resultats[o.rang] = resultat
                faits += 1
                if suivi:
                    suivi(faits, len(taches), taches[o.rang], rang)
                if perdu:
                    o.arreter()
                    o.rang = None
                    if not attente:
                        continue
                    o = ouvriers[i] = _Ouvrier(travail)
                confier(o)
        return resultats
    finally:
        for o in ouvriers:
            if not o.tuyau.closed:
                o.arreter()


# ------------------------------------------------------------------ audit

def _auditer_un(chemin, verapdf, delai, rapport, complet) -> dict:
    from . import api
    audit = api.auditer(chemin, verapdf, delai)
    if rapport:
        os.makedirs(os.path.dirname(rapport), exist_ok=True)
        audit.enregistrer(rapport)
    resultat = {**resumer(audit), "etat": "audité", "message": ""}
    if audit.verapdf_erreur:
        resultat.update(etat="échec", message="veraPDF n'a pas pu valider ce "
                                              "document : "
                                              + audit.verapdf_erreur)
    if complet:
        resultat["audit"] = audit.en_dict()
    return resultat


def resumer(audit) -> dict:
    d = audit.donnees
    par_regle: dict = {}
    for p in d["erreurs"]:
        par_regle[p.regle] = par_regle.get(p.regle, 0) + 1
    v = d["verapdf"]
    return {
        "pages": d["pages"], "est_balise": d["est_balise"],
        "erreurs": len(d["erreurs"]),
        "bloquantes": sum(p.priorite == regles.BLOQUANT
                          for p in d["erreurs"]),
        "a_verifier": len(d["a_verifier"]),
        "criteres_a_juger": d["couverture"].a_juger,
        "controles_non_testes": d["couverture"].non_testes,
        "taux": d["taux"],
        "verapdf": None if v is None else v["conforme"],
        "erreurs_par_regle": dict(sorted(par_regle.items()))}


def auditer(cibles, sortie=None, format="html", verapdf=False, processus=None,
            delai=DELAI, remplacer=False, complet=False, suivi=None) -> dict:
    """
    Audite des fichiers et des dossiers. Renvoie les données du format
    tagwright-lot-1.

    sortie : dossier où écrire un rapport par document, au format voulu, et le
    tableau de bord (index.html, resultats.csv, resultats.json).
    complet : joindre l'audit entier de chaque document.
    """
    base, chemins = trouver(cibles, sortie)
    noms = [os.path.relpath(c, base) for c in chemins]
    rapports = [os.path.join(os.path.abspath(sortie), "documents",
                             f"{n}.{format}") if sortie else None
                for n in noms]
    tableaux = [os.path.join(sortie, n) for n in tableau_de_bord.FICHIERS] \
        if sortie else []
    if sortie:
        if os.path.exists(sortie) and not os.path.isdir(sortie):
            raise LotError(f"Ce n'est pas un dossier : {sortie}")
        verifier_libres(rapports + tableaux, remplacer)
    if verapdf:
        exiger_verapdf()
    resultats = repartir(
        _auditer_un,
        [{"chemin": c, "verapdf": verapdf, "delai": delai, "rapport": r,
          "complet": complet} for c, r in zip(chemins, rapports, strict=True)],
        processus, delai * 2 if verapdf else delai, suivi)
    documents = [
        {"fichier": n.replace(os.sep, "/"), **r,
         "rapport": os.path.relpath(p, sortie).replace(os.sep, "/")
         if p and os.path.isfile(p) and "pages" in r else None}
        for n, r, p in zip(noms, resultats, rapports, strict=True)]
    donnees = {
        "format": FORMAT, "version": __version__,
        "date_iso": datetime.now().astimezone().isoformat(timespec="seconds"),
        "resume": _resume(documents), "documents": documents}
    if sortie:
        os.makedirs(sortie, exist_ok=True)
        tableau_de_bord.enregistrer(donnees, sortie)
    return donnees


def _resume(documents) -> dict:
    lus = [d for d in documents if "pages" in d]
    return {
        "documents": len(documents),
        "echecs": sum(d["etat"] == "échec" for d in documents),
        "avec_erreurs": sum(d["erreurs"] > 0 for d in lus),
        "non_balises": sum(not d["est_balise"] for d in lus),
        "erreurs": sum(d["erreurs"] for d in lus),
        "a_verifier": sum(d["a_verifier"] for d in lus),
        "pages": sum(d["pages"] for d in lus)}


def exiger_verapdf() -> None:
    from .core import verapdf
    if verapdf.trouver_verapdf() is None or not verapdf.java_disponible():
        raise LotError("veraPDF ou Java est introuvable. Installez veraPDF "
                       "depuis verapdf.org, ou indiquez son emplacement dans "
                       "VERAPDF_PATH.")


# ------------------------------------------------------------- correction

def _corriger_un(chemin, sortie, operations, langue, titre, remplacer) -> dict:
    from . import api
    os.makedirs(os.path.dirname(sortie), exist_ok=True)
    r = api.corriger(chemin, sortie, operations, langue, titre, remplacer)
    return {"etat": "corrigé", "message": " ".join(r.avertissements),
            "sortie": sortie, "actions": [vars(a) for a in r.actions],
            "avant": resumer(r.avant), "apres": resumer(r.apres)}


def corriger(cibles, sortie, operations=(), langue="", titre="",
             processus=None, delai=DELAI, remplacer=False,
             suivi=None) -> dict:
    """
    Écrit une copie corrigée de chaque document, sous le même nom, dans le
    dossier sortie. Pour un seul document, sortie peut être un fichier .pdf.
    """
    base, chemins = trouver(cibles, sortie)
    sortie = os.path.abspath(sortie)
    if len(chemins) == 1 and sortie.lower().endswith(".pdf") \
            and not os.path.isdir(sortie):
        sorties = [sortie]
    else:
        if os.path.exists(sortie) and not os.path.isdir(sortie):
            raise LotError(f"Ce n'est pas un dossier : {sortie}")
        sorties = [os.path.join(sortie, os.path.relpath(c, base))
                   for c in chemins]
    originaux = {os.path.normcase(os.path.realpath(c)) for c in chemins}
    if any(os.path.normcase(os.path.realpath(s)) in originaux
           for s in sorties):
        raise LotError("Les copies corrigées doivent aller ailleurs que les "
                       "originaux, qui ne sont jamais remplacés.")
    if titre and len(chemins) > 1:
        raise LotError("Un titre ne peut être donné que pour un seul "
                       "document.")
    verifier_libres(sorties, remplacer)
    resultats = repartir(
        _corriger_un,
        [{"chemin": c, "sortie": s, "operations": list(operations),
          "langue": langue, "titre": titre, "remplacer": remplacer}
         for c, s in zip(chemins, sorties, strict=True)],
        processus, delai, suivi)
    return {
        "format": "tagwright-correction-1", "version": __version__,
        "date_iso": datetime.now().astimezone().isoformat(timespec="seconds"),
        "documents": [
            {"fichier": os.path.relpath(c, base).replace(os.sep, "/"), **r}
            for c, r in zip(chemins, resultats, strict=True)]}


def en_json(donnees: dict, ascii=False) -> str:
    return json.dumps(donnees, ensure_ascii=ascii, indent=2)
