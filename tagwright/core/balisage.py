"""
Création de balisage pour les PDF non balisés — étape 1 : le socle.

Un PDF « balisé » (tagged PDF) repose sur plusieurs pièces qui doivent être
cohérentes entre elles :

  - MarkInfo /Marked true : déclare que le document est balisé ;
  - StructTreeRoot : la racine de l'arbre de structure, dans le catalogue ;
  - un élément de groupement (Document) sous la racine — la norme interdit de
    placer du contenu directement sous StructTreeRoot ;
  - ParentTree : un arbre de nombres qui, pour chaque page, donne la liste des
    éléments de structure correspondant aux MCID de cette page. C'est l'index
    inverse qu'utilisent les technologies d'assistance ;
  - StructParents sur chaque page : la clé de cette page dans le ParentTree ;
  - ParentTreeNextKey : la prochaine clé libre du ParentTree.

Sans ParentTree cohérent, les lecteurs d'écran et les validateurs considèrent
le document comme invalide, même si l'arbre paraît correct.

Ce module pose ce socle. Le balisage du contenu lui-même (association des
MCID aux éléments) viendra dans une étape ultérieure.
"""

import re

import pikepdf
from pikepdf import Name, Dictionary, Array


class BalisageError(Exception):
    """Erreur lors de la création du balisage."""


def est_balise(pdf: pikepdf.Pdf) -> bool:
    """Vrai si le document possède déjà un arbre de structure."""
    try:
        return "/StructTreeRoot" in pdf.Root
    except Exception:
        return False


def creer_socle(pdf: pikepdf.Pdf, langue: str = None) -> dict:
    """
    Crée le socle d'un PDF balisé sur un document qui n'en a pas.

    Pose : MarkInfo, StructTreeRoot, un élément Document, un ParentTree vide
    mais valide, et un StructParents sur chaque page.

    Renvoie un petit rapport : {'pages': n, 'deja_balise': bool}.
    Ne fait rien (et le signale) si le document est déjà balisé.
    """
    if est_balise(pdf):
        return {"deja_balise": True, "pages": len(pdf.pages)}

    # 1. Déclarer le document comme balisé.
    pdf.Root.MarkInfo = Dictionary(Marked=True)

    # 2. Langue du document (exigée par PDF/UA). On la pose si fournie ou
    #    si elle manque, sans écraser une valeur existante.
    if langue:
        pdf.Root.Lang = pikepdf.String(langue)
    elif "/Lang" not in pdf.Root:
        pdf.Root.Lang = pikepdf.String("fr-FR")

    # 3. Élément de groupement racine : Document.
    #    La norme interdit de placer du contenu directement sous la racine
    #    de structure ; il faut un élément de groupement au-dessus.
    elem_document = pdf.make_indirect(Dictionary(
        Type=Name.StructElem,
        S=Name.Document,
        K=Array([]),
    ))

    # 4. ParentTree : arbre de nombres. Une entrée par page, chaque entrée
    #    étant un tableau (vide pour l'instant) des éléments de structure
    #    correspondant aux MCID de la page.
    nums = Array()
    for index_page, page in enumerate(pdf.pages):
        # StructParents = clé de la page dans le ParentTree.
        page.StructParents = index_page
        nums.append(index_page)
        # Tableau des parents par MCID : vide tant qu'aucun contenu n'est
        # marqué. Il sera rempli à l'étape de balisage du contenu.
        nums.append(pdf.make_indirect(Array([])))

    parent_tree = pdf.make_indirect(Dictionary(Nums=nums))

    # 5. Racine de l'arbre de structure.
    struct_root = pdf.make_indirect(Dictionary(
        Type=Name.StructTreeRoot,
        K=Array([elem_document]),
        ParentTree=parent_tree,
        ParentTreeNextKey=len(pdf.pages),
    ))
    # Rattacher le Document à sa racine (entrée /P, le parent).
    elem_document.P = struct_root

    pdf.Root.StructTreeRoot = struct_root

    return {"deja_balise": False, "pages": len(pdf.pages)}


def etat_balisage(pdf: pikepdf.Pdf) -> dict:
    """
    Diagnostique précisément l'état de balisage du document.

    Trois situations doivent être distinguées, car elles appellent des
    actions différentes :
      - pas de socle : le document n'a aucune structure ;
      - socle présent mais contenu non balisé : la structure existe mais
        aucun contenu n'y est rattaché (arbre vide, ou pas de marqueurs
        MCID dans les pages) ;
      - contenu balisé : des éléments de structure référencent du contenu.

    Renvoie {'socle': bool, 'contenu_balise': bool, 'nb_elements': int,
             'pages_marquees': int, 'total_pages': int}.
    """
    resultat = {
        "socle": False,
        "contenu_balise": False,
        "nb_elements": 0,
        "nb_titres": 0,
        "pages_marquees": 0,
        "total_pages": len(pdf.pages),
    }
    if not est_balise(pdf):
        return resultat
    resultat["socle"] = True

    # Compter les éléments sous la racine de structure, et parmi eux les
    # titres : un document balisé sans aucun titre peut être amélioré par la
    # détection automatique, même si son contenu est déjà marqué.
    try:
        sr = pdf.Root.StructTreeRoot
        k = sr.get("/K")
        if k is not None:
            racines = k if isinstance(k, pikepdf.Array) else [k]
            for r in racines:
                if isinstance(r, pikepdf.Dictionary):
                    enfants = r.get("/K")
                    if isinstance(enfants, pikepdf.Array):
                        resultat["nb_elements"] += len(enfants)
                        for i in range(len(enfants)):
                            e = enfants[i]
                            if isinstance(e, pikepdf.Dictionary):
                                role = str(e.get("/S") or "").lstrip("/")
                                if re.fullmatch(r"H[1-6]?", role):
                                    resultat["nb_titres"] += 1
                    elif enfants is not None:
                        resultat["nb_elements"] += 1
    except Exception:
        pass

    # Compter les pages contenant réellement des marqueurs de contenu.
    for page in pdf.pages:
        try:
            contenu = page.Contents.read_bytes()
            if b"BDC" in contenu:
                resultat["pages_marquees"] += 1
        except Exception:
            continue

    resultat["contenu_balise"] = (
        resultat["nb_elements"] > 0 and resultat["pages_marquees"] > 0
    )
    return resultat


def verifier_socle(pdf: pikepdf.Pdf) -> list:
    """
    Contrôle la cohérence du socle et renvoie la liste des anomalies
    trouvées (liste vide si tout est correct). Utile comme garde-fou et
    pour les tests.
    """
    anomalies = []

    mark = pdf.Root.get("/MarkInfo")
    if not (isinstance(mark, pikepdf.Dictionary) and bool(mark.get("/Marked"))):
        anomalies.append("MarkInfo/Marked absent ou faux")

    sr = pdf.Root.get("/StructTreeRoot")
    if sr is None:
        anomalies.append("StructTreeRoot absent")
        return anomalies

    if sr.get("/Type") != Name.StructTreeRoot:
        anomalies.append("StructTreeRoot sans /Type correct")

    k = sr.get("/K")
    if k is None:
        anomalies.append("StructTreeRoot sans /K (aucun élément racine)")

    pt = sr.get("/ParentTree")
    if pt is None:
        anomalies.append("ParentTree absent")
    else:
        nums = pt.get("/Nums")
        if nums is None:
            anomalies.append("ParentTree sans /Nums")
        else:
            # Le tableau Nums alterne clé, valeur : sa longueur est paire.
            if len(nums) % 2 != 0:
                anomalies.append("ParentTree/Nums mal formé (longueur impaire)")

    if sr.get("/ParentTreeNextKey") is None:
        anomalies.append("ParentTreeNextKey absent")

    # Chaque page doit avoir un StructParents.
    for i, page in enumerate(pdf.pages):
        if page.get("/StructParents") is None:
            anomalies.append(f"Page {i + 1} sans StructParents")

    return anomalies


# --------------------------------------------------------------------------
# Étape 2 : marquage du contenu.
#
# Baliser réellement un PDF suppose deux opérations coordonnées :
#
#   1. Dans le FLUX DE CONTENU de la page, entourer chaque morceau de contenu
#      d'une séquence marquée :
#          /P <</MCID 0>> BDC   … contenu …   EMC
#      Le MCID est un identifiant local à la page, qui commence à 0 et
#      s'incrémente. C'est lui qui relie le contenu visible à sa balise.
#
#   2. Dans l'ARBRE DE STRUCTURE, créer un élément (StructElem) par morceau,
#      qui référence la page (/Pg) et le MCID correspondant (/K). Ces éléments
#      doivent aussi être inscrits dans le ParentTree de la page, à l'index
#      correspondant à leur MCID.
#
# Les deux doivent rester parfaitement cohérents : un MCID présent dans le
# flux sans entrée correspondante dans le ParentTree (ou l'inverse) rend le
# document invalide.
# --------------------------------------------------------------------------

import re


def _blocs_texte(contenu: bytes):
    """
    Repère les blocs de texte (BT … ET) dans un flux de contenu.

    Renvoie une liste de tuples (debut, fin) en octets, où debut est l'index
    du « BT » et fin l'index juste après le « ET ».
    """
    positions = []
    for m in re.finditer(rb'\bBT\b.*?\bET\b', contenu, flags=re.DOTALL):
        positions.append((m.start(), m.end()))
    return positions


def marquer_contenu_page(pdf: pikepdf.Pdf, index_page: int,
                         role: str = "P") -> int:
    """
    Marque chaque bloc de texte d'une page et crée les balises correspondantes.

    Étape 2 (mécanisme) : un élément de structure par bloc de texte, avec le
    rôle donné (P par défaut). Le découpage fin (titres vs paragraphes) sera
    ajouté ensuite.

    Renvoie le nombre de blocs marqués.
    """
    if not est_balise(pdf):
        raise BalisageError(
            "Le document n'a pas de socle de balisage. Créez-le d'abord."
        )

    page = pdf.pages[index_page]
    contenu = page.Contents.read_bytes()

    # Garde-fou : ne jamais marquer deux fois la même page. Un double
    # marquage créerait des MCID en double et casserait la cohérence entre
    # le flux et la table des parents.
    if b"BDC" in contenu:
        return 0

    blocs = _blocs_texte(contenu)
    if not blocs:
        return 0

    # Reconstruire le flux en insérant les marqueurs autour de chaque bloc.
    morceaux = []
    curseur = 0
    for mcid, (debut, fin) in enumerate(blocs):
        morceaux.append(contenu[curseur:debut])
        ouverture = f"/{role} <</MCID {mcid}>> BDC\n".encode("latin-1")
        morceaux.append(ouverture)
        morceaux.append(contenu[debut:fin])
        morceaux.append(b"\nEMC\n")
        curseur = fin
    morceaux.append(contenu[curseur:])
    nouveau_contenu = b"".join(morceaux)

    # Remplacer le flux de la page.
    page.Contents = pdf.make_stream(nouveau_contenu)

    # Créer un élément de structure par bloc, rattaché au Document racine.
    sr = pdf.Root.StructTreeRoot
    elem_document = sr.K[0]
    parents_page = []

    for mcid in range(len(blocs)):
        elem = pdf.make_indirect(Dictionary(
            Type=Name.StructElem,
            S=Name("/" + role),
            P=elem_document,
            Pg=page.obj if hasattr(page, "obj") else page,
            K=mcid,
        ))
        elem_document.K.append(elem)
        parents_page.append(elem)

    # Mettre à jour le ParentTree : le tableau de la page contient, à l'index
    # de chaque MCID, l'élément de structure correspondant.
    _maj_parent_tree(pdf, page, parents_page)

    return len(blocs)


def _maj_parent_tree(pdf, page, elements):
    """Inscrit les éléments dans le tableau ParentTree de la page."""
    sr = pdf.Root.StructTreeRoot
    nums = sr.ParentTree.Nums
    cle_page = int(page.StructParents)
    # Nums alterne clé, valeur : on cherche la position de notre clé.
    for i in range(0, len(nums), 2):
        if int(nums[i]) == cle_page:
            nums[i + 1] = pdf.make_indirect(Array(elements))
            return
    # Si la clé n'existe pas encore, on l'ajoute.
    nums.append(cle_page)
    nums.append(pdf.make_indirect(Array(elements)))


def marquer_tout_le_document(pdf: pikepdf.Pdf, role: str = "P") -> dict:
    """
    Marque le contenu de toutes les pages. Renvoie un rapport
    {'pages': n, 'blocs': total}.
    """
    total = 0
    for i in range(len(pdf.pages)):
        total += marquer_contenu_page(pdf, i, role=role)
    return {"pages": len(pdf.pages), "blocs": total}


# --------------------------------------------------------------------------
# Étape 3 : détection des titres par taille de police.
#
# Principe : dans un document, la taille de police la plus fréquente est le
# corps de texte. Les tailles nettement supérieures correspondent aux titres,
# du plus grand (H1) au plus petit. Cette heuristique est simple mais efficace
# sur les documents produits par des générateurs (traitements de texte,
# convertisseurs HTML), qui appliquent des tailles cohérentes.
#
# Limite assumée : c'est une heuristique, pas une vérité. Un document peut
# utiliser une grande police pour autre chose qu'un titre (une citation, un
# chiffre mis en avant). L'auditeur doit relire et corriger dans l'onglet
# Structure. TagWright propose, l'humain décide.
# --------------------------------------------------------------------------


def analyser_tailles(pdf: pikepdf.Pdf) -> dict:
    """
    Analyse les tailles de police du document.

    Renvoie {'corps': taille_dominante, 'niveaux': {taille: role}} où role
    vaut H1, H2, H3… pour les tailles supérieures au corps.
    """
    from collections import Counter
    compteur = Counter()
    for page in pdf.pages:
        try:
            contenu = page.Contents.read_bytes().decode("latin-1", "replace")
        except Exception:
            continue
        for m in re.finditer(r'/\w+\s+([\d.]+)\s+Tf', contenu):
            try:
                compteur[round(float(m.group(1)), 1)] += 1
            except ValueError:
                continue

    if not compteur:
        return {"corps": None, "niveaux": {}}

    corps = compteur.most_common(1)[0][0]
    # Les tailles supérieures au corps, de la plus grande à la plus petite,
    # deviennent H1, H2, H3… (la norme s'arrête à H6).
    superieures = sorted((t for t in compteur if t > corps), reverse=True)
    niveaux = {}
    for i, taille in enumerate(superieures[:6]):
        niveaux[taille] = f"H{i + 1}"
    return {"corps": corps, "niveaux": niveaux}


def _segmenter_bloc(bloc: bytes):
    """
    Découpe un bloc de texte (contenu entre BT et ET) en segments.

    IMPORTANT : le découpage se fait sur les opérateurs de POSITIONNEMENT
    (Tm, Td, TD, T*), qui marquent le début d'une nouvelle ligne de texte —
    et non sur les changements de police. Un changement de police peut en
    effet survenir au milieu d'une ligne (un mot en gras, par exemple) :
    couper à cet endroit fragmenterait les mots et dégraderait la lecture.

    Chaque segment est associé à la taille de police qui y domine (la
    première rencontrée, ou celle héritée du segment précédent).

    Renvoie une liste de tuples (taille, debut, fin) relatifs au bloc.
    """
    # Positions des opérateurs de positionnement de ligne.
    depart_lignes = [m.start() for m in
                     re.finditer(rb'[\d.\-]+\s+[\d.\-]+\s+(?:Td|TD)\b'
                                 rb'|[\d.\-]+(?:\s+[\d.\-]+){5}\s+Tm\b'
                                 rb'|\bT\*', bloc)]
    if not depart_lignes:
        # Pas de positionnement : un seul segment.
        taille = _premiere_taille(bloc, 0, len(bloc))
        return [(taille, 0, len(bloc))]

    segments = []
    for i, debut in enumerate(depart_lignes):
        fin = depart_lignes[i + 1] if i + 1 < len(depart_lignes) else len(bloc)
        # Le tout premier segment part du début du bloc pour ne rien perdre.
        vrai_debut = 0 if i == 0 else debut
        # La taille applicable est celle active au moment où le texte est
        # RÉELLEMENT affiché (opérateur Tj / TJ) dans ce segment. Prendre la
        # taille en fin de segment serait faux : la déclaration de police de
        # la ligne suivante y figure déjà.
        taille = _taille_au_texte(bloc, vrai_debut, fin)
        segments.append((taille, vrai_debut, fin))
    return segments


def _taille_au_texte(bloc: bytes, debut: int, fin: int):
    """
    Taille de police active au moment du premier affichage de texte
    (Tj ou TJ) dans l'intervalle donné.
    """
    m = re.search(rb'\b(?:Tj|TJ)\b', bloc[debut:fin])
    if m:
        position_texte = debut + m.start()
    else:
        position_texte = fin
    derniere = None
    for mt in re.finditer(rb'/\w+\s+([\d.]+)\s+Tf', bloc[:position_texte]):
        try:
            derniere = round(float(mt.group(1)), 1)
        except ValueError:
            continue
    return derniere


def _premiere_taille(bloc: bytes, debut: int, fin: int):
    """Taille de police déclarée dans l'intervalle, ou None."""
    m = re.search(rb'/\w+\s+([\d.]+)\s+Tf', bloc[debut:fin])
    if m:
        try:
            return round(float(m.group(1)), 1)
        except ValueError:
            return None
    return None


def marquer_page_avec_titres(pdf: pikepdf.Pdf, index_page: int,
                             niveaux: dict, corps=None) -> dict:
    """
    Marque une page en attribuant un rôle selon la taille de police.

    niveaux : {taille: role} produit par analyser_tailles().
    Le découpage se fait au niveau du SEGMENT (changement de police), et non
    du bloc, car un même bloc peut contenir un titre suivi de son paragraphe.

    Renvoie {'segments': n, 'roles': {role: nb}}.
    """
    if not est_balise(pdf):
        raise BalisageError(
            "Le document n'a pas de socle de balisage. Créez-le d'abord."
        )

    page = pdf.pages[index_page]
    contenu = page.Contents.read_bytes()
    if b"BDC" in contenu:
        return {"segments": 0, "roles": {}}

    blocs = _blocs_texte(contenu)
    if not blocs:
        return {"segments": 0, "roles": {}}

    morceaux = []
    curseur = 0
    mcid = 0
    roles_segments = []  # rôle de chaque MCID, dans l'ordre

    for debut, fin in blocs:
        morceaux.append(contenu[curseur:debut])
        bloc = contenu[debut:fin]
        # Retirer BT/ET des bornes : on les réinsère autour de chaque segment
        # pour que chaque séquence marquée soit un bloc de texte complet.
        interne = bloc
        for taille, sd, sf in _segmenter_bloc(interne):
            role = niveaux.get(taille, "P") if taille is not None else "P"
            segment = interne[sd:sf]
            # Un segment doit être un bloc de texte valide : on l'encadre.
            morceaux.append(
                f"/{role} <</MCID {mcid}>> BDC\nBT\n".encode("latin-1")
            )
            # Retirer d'éventuels BT/ET résiduels dans le segment.
            segment = re.sub(rb'\b(BT|ET)\b', b'', segment)
            morceaux.append(segment)
            morceaux.append(b"\nET\nEMC\n")
            roles_segments.append(role)
            mcid += 1
        curseur = fin
    morceaux.append(contenu[curseur:])

    page.Contents = pdf.make_stream(b"".join(morceaux))

    # Créer les éléments de structure correspondants.
    sr = pdf.Root.StructTreeRoot
    elem_document = sr.K[0]
    parents = []
    compte_roles = {}
    for i, role in enumerate(roles_segments):
        elem = pdf.make_indirect(Dictionary(
            Type=Name.StructElem,
            S=Name("/" + role),
            P=elem_document,
            Pg=page.obj if hasattr(page, "obj") else page,
            K=i,
        ))
        elem_document.K.append(elem)
        parents.append(elem)
        compte_roles[role] = compte_roles.get(role, 0) + 1

    _maj_parent_tree(pdf, page, parents)
    return {"segments": len(roles_segments), "roles": compte_roles}


def baliser_avec_titres(pdf: pikepdf.Pdf) -> dict:
    """
    Balise tout le document en détectant les titres par taille de police.

    Renvoie {'pages': n, 'segments': total, 'roles': {role: nb},
             'corps': taille, 'niveaux': {taille: role}}.
    """
    analyse = analyser_tailles(pdf)
    niveaux = analyse["niveaux"]
    total = 0
    roles = {}
    for i in range(len(pdf.pages)):
        r = marquer_page_avec_titres(pdf, i, niveaux, analyse["corps"])
        total += r["segments"]
        for role, n in r["roles"].items():
            roles[role] = roles.get(role, 0) + n
    return {
        "pages": len(pdf.pages),
        "segments": total,
        "roles": roles,
        "corps": analyse["corps"],
        "niveaux": niveaux,
    }


# --------------------------------------------------------------------------
# Amélioration d'un document DÉJÀ balisé.
#
# Cas fréquent : un document a été balisé de façon sommaire (tous les éléments
# en paragraphe), soit par un autre outil, soit par une version antérieure de
# TagWright. Le contenu est déjà marqué (les MCID existent), il ne manque que
# l'attribution des rôles.
#
# Plutôt que de tout refaire — ce qui casserait les marqueurs existants — on
# se contente de RÉATTRIBUER les rôles des éléments de structure, en
# retrouvant pour chaque MCID la taille de police du contenu correspondant.
# --------------------------------------------------------------------------


def _tailles_par_mcid(pdf: pikepdf.Pdf) -> dict:
    """
    Pour chaque page, retrouve la taille de police de chaque séquence marquée.

    Renvoie {(index_page, mcid): taille}.
    """
    resultat = {}
    for index_page, page in enumerate(pdf.pages):
        try:
            contenu = page.Contents.read_bytes()
        except Exception:
            continue
        # Chaque séquence marquée : /Role <</MCID n>> BDC … EMC
        for m in re.finditer(
            rb'/\w+\s*<<\s*/MCID\s+(\d+)\s*>>\s*BDC(.*?)\bEMC\b',
            contenu, flags=re.DOTALL,
        ):
            try:
                mcid = int(m.group(1))
            except ValueError:
                continue
            corps = m.group(2)
            taille = _taille_au_texte(corps, 0, len(corps))
            if taille is None:
                # Police déclarée avant l'ouverture de la séquence : on
                # remonte dans le flux jusqu'à la dernière déclaration.
                taille = _taille_au_texte(contenu, 0, m.start(2))
            resultat[(index_page, mcid)] = taille
    return resultat


def ameliorer_roles(pdf: pikepdf.Pdf) -> dict:
    """
    Réattribue les rôles d'un document déjà balisé, en détectant les titres
    d'après la taille de police du contenu de chaque élément.

    Ne touche ni au flux de contenu, ni aux MCID : seuls les rôles (/S) des
    éléments de structure sont modifiés. Les éléments qui sont déjà des
    titres sont laissés tels quels.

    Renvoie {'modifies': n, 'roles': {role: nb}, 'corps': taille,
             'niveaux': {taille: role}}.
    """
    if not est_balise(pdf):
        raise BalisageError("Le document n'est pas balisé.")

    analyse = analyser_tailles(pdf)
    niveaux = analyse["niveaux"]
    if not niveaux:
        return {"modifies": 0, "roles": {}, "corps": analyse["corps"],
                "niveaux": {}}

    tailles = _tailles_par_mcid(pdf)

    # Associer chaque page à son index, pour retrouver (page, mcid).
    index_par_page = {}
    for i, page in enumerate(pdf.pages):
        try:
            index_par_page[page.objgen] = i
        except Exception:
            continue

    sr = pdf.Root.StructTreeRoot
    modifies = 0
    compte = {}

    def traiter(element):
        nonlocal modifies
        if not isinstance(element, pikepdf.Dictionary):
            return
        role_actuel = str(element.get("/S") or "").lstrip("/")
        k = element.get("/K")

        # Élément feuille rattaché à un MCID : on peut le requalifier.
        if isinstance(k, (int, pikepdf.Object)) and not isinstance(
                k, (pikepdf.Array, pikepdf.Dictionary)):
            try:
                mcid = int(k)
            except (TypeError, ValueError):
                mcid = None
            pg = element.get("/Pg")
            index_page = None
            if pg is not None:
                try:
                    index_page = index_par_page.get(pg.objgen)
                except Exception:
                    index_page = None
            if mcid is not None and index_page is not None:
                taille = tailles.get((index_page, mcid))
                nouveau = niveaux.get(taille) if taille is not None else None
                if nouveau and nouveau != role_actuel:
                    element.S = Name("/" + nouveau)
                    modifies += 1
                    compte[nouveau] = compte.get(nouveau, 0) + 1
                    return
            compte[role_actuel] = compte.get(role_actuel, 0) + 1
            return

        # Élément de groupement : on descend.
        if isinstance(k, pikepdf.Array):
            for i in range(len(k)):
                traiter(k[i])
        elif isinstance(k, pikepdf.Dictionary):
            traiter(k)

    racine = sr.get("/K")
    if isinstance(racine, pikepdf.Array):
        for i in range(len(racine)):
            traiter(racine[i])
    elif racine is not None:
        traiter(racine)

    return {
        "modifies": modifies,
        "roles": compte,
        "corps": analyse["corps"],
        "niveaux": niveaux,
    }


# --------------------------------------------------------------------------
# Marquage des artefacts (clause 7.1 du Protocole Matterhorn).
#
# La norme exige que TOUT le contenu dessiné sur une page soit soit balisé
# comme contenu réel, soit marqué comme artefact décoratif. Rien ne doit
# rester « orphelin ».
#
# Après le balisage du texte, il reste généralement des éléments graphiques :
# filets de séparation, fonds colorés, bordures. Ils n'apportent aucune
# information et doivent être marqués /Artifact, pour que les technologies
# d'assistance les ignorent explicitement.
#
# Prudence technique : on ne touche pas aux séquences déjà marquées, et on
# respecte les blocs q…Q (sauvegarde et restauration de l'état graphique) —
# insérer un marqueur au milieu d'un tel bloc corromprait le rendu.
# --------------------------------------------------------------------------


# Opérateurs qui produisent un tracé visible (donc du contenu à qualifier).
# L'ordre compte : les variantes avec astérisque doivent être testées AVANT
# les variantes simples, sinon « f* » serait coupé en « f » + « * », ce qui
# corromprait le flux de contenu.
_OPERATEURS_DESSIN = (rb'(?<![A-Za-z0-9*])'
                      rb'(?:f\*|F|f|B\*|B|b\*|b|S|s|sh|Do)'
                      rb'(?![A-Za-z0-9*])')


def _zones_deja_marquees(contenu: bytes):
    """Intervalles (debut, fin) des séquences déjà marquées BDC…EMC."""
    zones = []
    for m in re.finditer(rb'/\w+\s*<<[^>]*>>\s*BDC.*?\bEMC\b',
                         contenu, flags=re.DOTALL):
        zones.append((m.start(), m.end()))
    # Séquences marquées sans propriétés (ex. /Artifact BMC … EMC)
    for m in re.finditer(rb'/\w+\s+BMC\b.*?\bEMC\b', contenu, flags=re.DOTALL):
        zones.append((m.start(), m.end()))
    return sorted(zones)


def _dans_zone(position: int, zones) -> bool:
    for debut, fin in zones:
        if debut <= position < fin:
            return True
    return False


def marquer_artefacts_page(pdf: pikepdf.Pdf, index_page: int) -> int:
    """
    Marque comme artefacts les blocs graphiques non encore qualifiés.

    On repère les blocs « q … Q » (état graphique) qui contiennent au moins
    un opérateur de dessin et aucun texte, et qui ne sont pas déjà dans une
    séquence marquée. Ces blocs sont entourés de /Artifact BMC … EMC.

    Renvoie le nombre de blocs marqués comme artefacts.
    """
    page = pdf.pages[index_page]
    contenu = page.Contents.read_bytes()
    zones = _zones_deja_marquees(contenu)

    # Stratégie : parcourir le flux et isoler les SÉQUENCES DE DESSIN, c'est
    # à dire les portions qui se terminent par un opérateur de tracé (f, S, B…)
    # sans contenir de texte ni de marquage. On remonte jusqu'au début de la
    # séquence (après le dernier opérateur de tracé, marqueur ou q/Q) pour
    # englober la construction du chemin.
    #
    # Cette approche ne dépend pas de l'imbrication des blocs q…Q, qui peut
    # être profonde et entrecoupée de séquences déjà marquées.
    candidats = []
    dernier_fin = 0
    for m in re.finditer(_OPERATEURS_DESSIN, contenu):
        if _dans_zone(m.start(), zones):
            continue
        fin = m.end()
        # Début de la séquence : après le dernier point de rupture connu.
        debut = dernier_fin
        # Ne pas remonter avant une zone marquée qui précède.
        for z_debut, z_fin in zones:
            if z_fin <= fin and z_fin > debut:
                debut = z_fin
        segment = contenu[debut:fin]

        # Si le segment est déséquilibré en q/Q, resserrer : partir juste
        # après le dernier « q » non refermé, de façon à inclure le bloc
        # graphique complet sans déborder sur ce qui précède.
        nb_q = len(re.findall(rb'\bq\b', segment))
        nb_Q = len(re.findall(rb'\bQ\b', segment))
        if nb_q != nb_Q:
            positions_q = [mm.start() for mm in
                           re.finditer(rb'\bq\b', contenu[:fin])
                           if mm.start() >= debut]
            if positions_q:
                debut = positions_q[-1]
                segment = contenu[debut:fin]
                nb_q = len(re.findall(rb'\bq\b', segment))
                nb_Q = len(re.findall(rb'\bQ\b', segment))

        # Le « Q » qui referme le bloc suit souvent l'opérateur de tracé :
        # on étend la fin jusqu'à lui pour englober le bloc entier.
        if nb_q > nb_Q:
            suite = re.compile(rb'\bQ\b').search(contenu, fin)
            if suite and (suite.start() - fin) < 200:
                fin = suite.end()
                segment = contenu[debut:fin]
                nb_Q = len(re.findall(rb'\bQ\b', segment))

        # Sécurité : pas de texte ni de marqueur résiduel dans le segment.
        if re.search(rb'\bBT\b|\bBDC\b|\bBMC\b|\bEMC\b', segment):
            dernier_fin = fin
            continue
        # L'état graphique doit rester équilibré après ajustement.
        if nb_q != nb_Q:
            dernier_fin = fin
            continue
        if segment.strip():
            candidats.append((debut, fin))
        dernier_fin = fin

    if not candidats:
        return 0

    # Reconstruire le flux en entourant chaque candidat.
    morceaux = []
    curseur = 0
    for debut, fin in candidats:
        morceaux.append(contenu[curseur:debut])
        morceaux.append(b"/Artifact BMC\n")
        morceaux.append(contenu[debut:fin])
        morceaux.append(b"\nEMC\n")
        curseur = fin
    morceaux.append(contenu[curseur:])
    page.Contents = pdf.make_stream(b"".join(morceaux))
    return len(candidats)


def _est_operateur(contenu: bytes, position: int, longueur: int) -> bool:
    """
    Vrai si le token à cette position est un opérateur isolé (délimité par des
    espaces ou des bornes), et non une lettre au milieu d'un mot ou d'une
    chaîne. Évite de confondre le « q » de « quantity » avec l'opérateur q.
    """
    avant = contenu[position - 1:position] if position > 0 else b' '
    apres = contenu[position + longueur:position + longueur + 1] or b' '
    sep = b' \t\r\n[]<>/()'
    return avant in sep or avant == b'' or apres in sep or apres == b''


def marquer_artefacts(pdf: pikepdf.Pdf) -> dict:
    """
    Marque les artefacts de toutes les pages.
    Renvoie {'pages': n, 'artefacts': total}.
    """
    total = 0
    for i in range(len(pdf.pages)):
        total += marquer_artefacts_page(pdf, i)
    return {"pages": len(pdf.pages), "artefacts": total}
