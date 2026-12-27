"""
Intégration de veraPDF, le validateur de référence PDF/UA.

veraPDF (https://verapdf.org) est développé par l'Open Preservation Foundation
et la PDF Association — les organisations qui maintiennent les normes ISO
qu'il vérifie. C'est la référence pour la conformité PDF/UA (ISO 14289),
couvrant les contrôles « machine » du Protocole Matterhorn.

TagWright l'invoque comme outil EXTERNE en ligne de commande (sous-processus)
et lit son rapport XML. Cette approche a deux vertus :
  - Juridique : veraPDF est sous licence GPLv3+/MPLv2+. L'appeler comme
    exécutable externe (et non l'inclure dans le code) n'impose aucune
    contrainte de licence à TagWright.
  - Technique : on s'appuie sur le verdict AUTORITAIRE de la norme, sans
    réimplémenter des centaines de règles.

veraPDF nécessite Java. Ce module détecte sa présence et donne des messages
clairs s'il manque, plutôt que d'échouer brutalement.

Commande type :
    verapdf -f ua1 --format xml mondocument.pdf
"""

import os
import shutil
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Optional


# Profils veraPDF utiles pour l'accessibilité.
PROFIL_PDFUA1 = "ua1"   # PDF/UA-1 (ISO 14289-1) — le plus courant
PROFIL_PDFUA2 = "ua2"   # PDF/UA-2 (ISO 14289-2)


class VeraPDFIndisponible(Exception):
    """veraPDF (ou Java) n'est pas installé ou introuvable."""


@dataclass
class RegleEchouee:
    """Une règle PDF/UA non respectée, telle que rapportée par veraPDF."""
    specification: str = ""   # ex. "ISO 14289-1:2014"
    clause: str = ""          # ex. "7.1"
    test_number: str = ""     # numéro de test dans la clause
    description: str = ""     # explication de la règle
    objet: str = ""           # type d'objet concerné
    nb_echecs: int = 0        # nombre de fois où la règle a échoué
    contextes: list = field(default_factory=list)  # localisations des échecs


@dataclass
class RapportVeraPDF:
    """Résultat de validation veraPDF pour un fichier."""
    conforme: bool = False
    profil: str = ""              # nom du profil utilisé
    enonce: str = ""              # phrase de synthèse de veraPDF
    regles_passees: int = 0
    regles_echouees: int = 0
    checks_passes: int = 0
    checks_echoues: int = 0
    regles: list = field(default_factory=list)  # liste de RegleEchouee
    version_verapdf: str = ""     # version de l'outil
    erreur: str = ""              # message si la validation a échoué à tourner
    diagnostic: str = ""          # trace technique (commande, sortie brute)


# ----------------------------------------------------------------- détection

def trouver_verapdf(chemin_explicite: Optional[str] = None) -> Optional[str]:
    """
    Localise l'exécutable veraPDF.

    Cherche dans l'ordre :
      1. le chemin explicite fourni (réglage utilisateur) ;
      2. la variable d'environnement VERAPDF_PATH ;
      3. le PATH du système (verapdf, verapdf.bat).

    Renvoie le chemin trouvé, ou None.
    """
    candidats = []
    if chemin_explicite:
        candidats.append(chemin_explicite)
    # Chemin enregistré par l'utilisateur dans les réglages de TagWright.
    try:
        from . import reglages
        enr = reglages.lire("verapdf_path")
        if enr:
            candidats.append(enr)
    except Exception:
        pass
    env = os.environ.get("VERAPDF_PATH")
    if env:
        candidats.append(env)

    # Un fichier explicitement désigné (réglage, env) : il suffit qu'il
    # existe. On NE teste PAS le drapeau exécutable, car un .bat Windows ne
    # l'a pas, et os.access(X_OK) le rejetterait à tort.
    for c in candidats:
        if c and os.path.isfile(c):
            return c

    # Recherche dans le PATH (noms selon la plateforme).
    for nom in ("verapdf", "verapdf.bat", "verapdf.exe"):
        trouve = shutil.which(nom)
        if trouve:
            return trouve

    # Emplacements d'installation typiques (auto-détection, pour éviter à
    # l'utilisateur d'avoir à indiquer le chemin manuellement). Couvre
    # l'installation par notre script (C:\veraPDF) et les emplacements
    # habituels sur chaque plateforme.
    candidats_auto = []
    if os.name == "nt":
        import glob
        candidats_auto += [
            r"C:\veraPDF\verapdf.bat",
            r"C:\Program Files\veraPDF\verapdf.bat",
            r"C:\Program Files (x86)\veraPDF\verapdf.bat",
        ]
        # Dossier utilisateur (ex. installé dans le profil).
        home = os.path.expanduser("~")
        candidats_auto += glob.glob(os.path.join(home, "veraPDF", "verapdf.bat"))
        candidats_auto += glob.glob(
            os.path.join(home, "*", "veraPDF", "verapdf.bat"))
    else:
        candidats_auto += [
            "/opt/verapdf/verapdf",
            os.path.expanduser("~/verapdf/verapdf"),
            "/usr/local/verapdf/verapdf",
        ]
    for c in candidats_auto:
        if c and os.path.isfile(c):
            return c

    return None


def java_disponible() -> bool:
    """Vrai si une machine Java est accessible (requise par veraPDF)."""
    return trouver_java() is not None


def trouver_java() -> Optional[str]:
    """
    Localise le dossier 'bin' de Java de façon robuste.

    Cherche dans l'ordre : réglage TagWright (java_home), JAVA_HOME, PATH,
    puis emplacements d'installation typiques sous Windows. Renvoie le dossier
    contenant java(.exe), ou None.
    """
    import glob

    try:
        from . import reglages
        enr = reglages.lire("java_home")
        if enr:
            b = os.path.join(enr, "bin")
            if _a_java(b):
                return b
            if _a_java(enr):
                return enr
    except Exception:
        pass

    jh = os.environ.get("JAVA_HOME")
    if jh:
        b = os.path.join(jh, "bin")
        if _a_java(b):
            return b

    java = shutil.which("java")
    if java:
        return os.path.dirname(java)

    if os.name == "nt":
        motifs = [
            r"C:\Program Files\Eclipse Adoptium\jdk*\bin",
            r"C:\Program Files\Eclipse Adoptium\jre*\bin",
            r"C:\Program Files\Java\jdk*\bin",
            r"C:\Program Files\Java\jre*\bin",
            r"C:\Program Files\Microsoft\jdk*\bin",
            r"C:\Program Files (x86)\Eclipse Adoptium\jdk*\bin",
        ]
        for motif in motifs:
            for b in sorted(glob.glob(motif), reverse=True):
                if _a_java(b):
                    return b
    return None


def _a_java(dossier) -> bool:
    if not dossier or not os.path.isdir(dossier):
        return False
    for nom in ("java.exe", "java"):
        if os.path.isfile(os.path.join(dossier, nom)):
            return True
    return False


def _env_avec_java():
    """
    Construit un environnement où Java est trouvable, pour que le .bat de
    veraPDF puisse faire « java -jar ... » même si le PATH du processus
    parent ne contient pas Java.
    """
    env = dict(os.environ)
    bin_java = trouver_java()
    if bin_java:
        env["PATH"] = bin_java + os.pathsep + env.get("PATH", "")
        if not env.get("JAVA_HOME"):
            env["JAVA_HOME"] = os.path.dirname(bin_java)
    return env


# ----------------------------------------------------------------- validation

def valider(chemin_pdf: str,
            profil: str = PROFIL_PDFUA1,
            chemin_verapdf: Optional[str] = None,
            timeout: int = 120) -> RapportVeraPDF:
    """
    Valide un PDF avec veraPDF et renvoie un RapportVeraPDF.

    Lève VeraPDFIndisponible si veraPDF est introuvable. Si veraPDF tourne
    mais signale une erreur (fichier illisible…), le rapport est renvoyé avec
    le champ .erreur renseigné.
    """
    if not os.path.isfile(chemin_pdf):
        raise FileNotFoundError(f"Fichier introuvable : {chemin_pdf}")

    exe = trouver_verapdf(chemin_verapdf)
    if exe is None:
        raise VeraPDFIndisponible(
            "veraPDF est introuvable. Installez-le depuis verapdf.org, ou "
            "indiquez son emplacement dans les réglages (VERAPDF_PATH)."
        )

    cmd = [exe, "-f", profil, "--format", "xml", chemin_pdf]
    diag = [f"Exécutable : {exe}", f"PDF : {chemin_pdf}",
            f"Commande : {' '.join(cmd)}"]

    # Construire un environnement où Java est trouvable : le .bat de veraPDF
    # fait « java -jar ... », mais le sous-processus n'hérite pas toujours du
    # PATH contenant Java (surtout si Java est au PATH utilisateur). On
    # injecte donc le dossier de Java dans le PATH du sous-processus.
    env = _env_avec_java()
    bin_java = trouver_java()
    diag.append(f"Java détecté : {bin_java or 'NON TROUVÉ'}")

    try:
        kwargs = dict(capture_output=True, text=True, timeout=timeout,
                      encoding="utf-8", errors="replace", env=env)
        # Sous Windows, un .bat se lance de façon fiable avec shell=True :
        # cela laisse cmd.exe résoudre le script ET gérer correctement les
        # chemins contenant espaces ou apostrophes (à condition de bien
        # citer les arguments, ce que fait subprocess.list2cmdline).
        est_bat = exe.lower().endswith((".bat", ".cmd"))
        if est_bat and os.name == "nt":
            import subprocess as sp
            ligne = sp.list2cmdline(cmd)
            diag.append(f"Mode : shell Windows (.bat)")
            diag.append(f"Ligne shell : {ligne}")
            proc = subprocess.run(ligne, shell=True, **kwargs)
        else:
            diag.append("Mode : exécution directe")
            proc = subprocess.run(cmd, **kwargs)
    except subprocess.TimeoutExpired:
        rap = RapportVeraPDF(profil=profil)
        rap.erreur = (f"veraPDF n'a pas répondu dans le délai imparti "
                      f"({timeout}s). Le fichier est peut-être très volumineux.")
        rap.diagnostic = "\n".join(diag) + "\n(délai dépassé)"
        return rap
    except Exception as e:
        rap = RapportVeraPDF(profil=profil)
        rap.erreur = f"Échec du lancement de veraPDF : {e}"
        rap.diagnostic = "\n".join(diag) + f"\nException : {e!r}"
        return rap

    sortie = proc.stdout or ""
    err = proc.stderr or ""
    diag.append(f"Code de retour : {proc.returncode}")
    diag.append(f"Taille sortie standard : {len(sortie)} caractères")
    diag.append(f"Taille sortie erreur : {len(err)} caractères")
    if err.strip():
        diag.append(f"Sortie d'erreur (début) : {err.strip()[:500]}")
    if sortie.strip():
        diag.append(f"Sortie standard (début) : {sortie.strip()[:300]}")

    if not sortie.strip():
        rap = RapportVeraPDF(profil=profil)
        rap.erreur = ("veraPDF n'a produit aucun rapport sur la sortie "
                      "standard. Voir le diagnostic pour le détail.")
        rap.diagnostic = "\n".join(diag)
        return rap

    rap = _parser_rapport_xml(sortie, profil)
    rap.diagnostic = "\n".join(diag)
    return rap


# ------------------------------------------------------------------- parsing

def _parser_rapport_xml(xml_texte: str, profil: str) -> RapportVeraPDF:
    """Transforme le rapport XML de veraPDF en RapportVeraPDF."""
    rap = RapportVeraPDF(profil=profil)

    # Un .bat Windows ou des logs peuvent ajouter des lignes AVANT le XML.
    # On isole le document XML en cherchant le début de la balise <report
    # (ou la déclaration <?xml). Sinon le parseur échoue sur les parasites.
    texte = xml_texte
    debut = texte.find("<?xml")
    if debut == -1:
        debut = texte.find("<report")
    if debut > 0:
        texte = texte[debut:]
    # Couper d'éventuelles lignes APRÈS le </report>.
    fin = texte.rfind("</report>")
    if fin != -1:
        texte = texte[:fin + len("</report>")]

    try:
        racine = ET.fromstring(texte)
    except ET.ParseError as e:
        # On garde un extrait de la sortie brute pour aider au diagnostic.
        extrait = xml_texte.strip()[:200]
        rap.erreur = (f"Rapport veraPDF illisible (XML invalide) : {e}. "
                      f"Début de la sortie reçue : {extrait}")
        return rap

    # Version de l'outil (buildInformation/releaseDetails id="core").
    for rd in racine.iter("releaseDetails"):
        if rd.get("id") == "core":
            rap.version_verapdf = rd.get("version", "")
            break

    # Le rapport de validation.
    vr = racine.find(".//validationReport")
    if vr is None:
        rap.erreur = "Aucun rapport de validation dans la sortie veraPDF."
        return rap

    rap.conforme = (vr.get("isCompliant", "false").lower() == "true")
    rap.enonce = vr.get("statement", "")
    nom_profil = vr.get("profileName")
    if nom_profil:
        rap.profil = nom_profil

    details = vr.find("details")
    if details is not None:
        rap.regles_passees = _int(details.get("passedRules"))
        rap.regles_echouees = _int(details.get("failedRules"))
        rap.checks_passes = _int(details.get("passedChecks"))
        rap.checks_echoues = _int(details.get("failedChecks"))

        for r in details.findall("rule"):
            if r.get("status") == "failed":
                regle = RegleEchouee(
                    specification=r.get("specification", ""),
                    clause=r.get("clause", ""),
                    test_number=r.get("testNumber", ""),
                    nb_echecs=_int(r.get("failedChecks")),
                )
                desc = r.find("description")
                if desc is not None and desc.text:
                    regle.description = " ".join(desc.text.split())
                obj = r.find("object")
                if obj is not None and obj.text:
                    regle.objet = obj.text.strip()
                for chk in r.findall("check"):
                    ctx = chk.find("context")
                    if ctx is not None and ctx.text:
                        regle.contextes.append(ctx.text.strip())
                rap.regles.append(regle)

    return rap


def _int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def objgen_depuis_contexte(contexte: str):
    """
    Extrait l'objgen (num, gen) de l'élément fautif depuis un contexte veraPDF.

    veraPDF donne des chemins comme :
      root/.../K[4](171 0 obj SEFigure Figure)
    où le DERNIER motif « (NUM GEN obj ...) » désigne l'élément concerné par
    l'échec. Ce numéro d'objet correspond au _objgen stocké dans l'arbre
    TagWright, ce qui permet de sauter directement à l'élément à corriger.

    Renvoie (num, gen) ou None si le contexte ne contient pas de référence.
    """
    import re
    if not contexte:
        return None
    matches = re.findall(r'\((\d+)\s+(\d+)\s+obj', contexte)
    if matches:
        num, gen = matches[-1]
        return (int(num), int(gen))
    return None
