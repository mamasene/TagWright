"""
Une police du système, réduite à quelques lettres, à incorporer dans un PDF.

Un PDF ne contient souvent que les lettres qu'il utilise déjà. Pour en écrire
une autre, il faut une police de remplacement. On ne prend que des polices dont
la licence permet l'incorporation dans un document modifiable (champ fsType).
"""

import os
import struct

import pikepdf
from pikepdf import Array, Dictionary, Name, String

SANS, SERIF, FIXE = "sans", "serif", "fixe"
# (normal, gras, italique, gras italique), par ordre de préférence.
_FICHIERS = {
    SANS: (("arial", "arialbd", "ariali", "arialbi"),
           ("LiberationSans-Regular", "LiberationSans-Bold",
            "LiberationSans-Italic", "LiberationSans-BoldItalic"),
           ("DejaVuSans", "DejaVuSans-Bold", "DejaVuSans-Oblique",
            "DejaVuSans-BoldOblique")),
    SERIF: (("times", "timesbd", "timesi", "timesbi"),
            ("LiberationSerif-Regular", "LiberationSerif-Bold",
             "LiberationSerif-Italic", "LiberationSerif-BoldItalic"),
            ("DejaVuSerif", "DejaVuSerif-Bold", "DejaVuSerif-Italic",
             "DejaVuSerif-BoldItalic")),
    FIXE: (("cour", "courbd", "couri", "courbi"),
           ("LiberationMono-Regular", "LiberationMono-Bold",
            "LiberationMono-Italic", "LiberationMono-BoldItalic"),
           ("DejaVuSansMono", "DejaVuSansMono-Bold", "DejaVuSansMono-Oblique",
            "DejaVuSansMono-BoldOblique")),
}


def _dossiers():
    windows = os.environ.get("SYSTEMROOT") or os.environ.get("WINDIR")
    if windows:
        yield os.path.join(windows, "Fonts")
    for base in ("/usr/share/fonts", "/Library/Fonts",
                 "/System/Library/Fonts/Supplemental"):
        for dossier, _, _ in os.walk(base):
            yield dossier


def trouver(genre=SANS, gras=False, italique=False):
    """La Police du système la plus proche, ou None."""
    dossiers = list(_dossiers())
    for noms in _FICHIERS[genre]:
        nom = noms[gras + 2 * italique] + ".ttf"
        for dossier in dossiers:
            chemin = os.path.join(dossier, nom)
            if os.path.isfile(chemin):
                try:
                    police = Police(chemin)
                except (OSError, ValueError, KeyError, struct.error):
                    continue
                if police.incorporable:
                    return police
    return None


class Police:
    """Une police TrueType lue juste assez pour écrire quelques lettres."""

    def __init__(self, chemin):
        with open(chemin, "rb") as f:
            self._d = d = f.read()
        if d[:4] not in (b"\0\1\0\0", b"true"):
            raise ValueError("police non TrueType")
        self._tables = {}
        for i in range(struct.unpack(">H", d[4:6])[0]):
            nom, _, debut, taille = struct.unpack_from(">4sLLL", d, 12 + 16*i)
            self._tables[nom.decode("latin-1")] = d[debut:debut + taille]
        t = self._tables
        self.unites = struct.unpack_from(">H", t["head"], 18)[0]
        self.cadre = struct.unpack_from(">4h", t["head"], 36)
        self.haut, self.bas = struct.unpack_from(">2h", t["hhea"], 4)
        self._nb_largeurs = struct.unpack_from(">H", t["hhea"], 34)[0]
        self.nb = struct.unpack_from(">H", t["maxp"], 4)[0]
        droits = struct.unpack_from(">H", t["OS/2"], 8)[0]
        self.incorporable = not droits & 0x000F or bool(droits & 0x0008)
        long = struct.unpack_from(">h", t["head"], 50)[0]
        self._places = struct.unpack_from(f">{self.nb + 1}L", t["loca"]) \
            if long else [2 * v for v in struct.unpack_from(
                f">{self.nb + 1}H", t["loca"])]
        self._cmap = self._lire_cmap()
        self.nom = os.path.splitext(os.path.basename(chemin))[0]

    def _lire_cmap(self) -> dict:
        t = self._tables["cmap"]
        for i in range(struct.unpack_from(">H", t, 2)[0]):
            plateforme, codage, debut = struct.unpack_from(">HHL", t, 4 + 8*i)
            if (plateforme, codage) in ((3, 1), (0, 3)) \
                    and struct.unpack_from(">H", t, debut)[0] == 4:
                return _format4(t, debut)
        raise ValueError("table de caractères non prise en charge")

    def glyphe(self, lettre):
        """Le numéro du dessin de cette lettre, ou None."""
        return self._cmap.get(ord(lettre)) or None

    def largeur(self, glyphe) -> float:
        """En fraction de la taille du texte."""
        i = min(glyphe, self._nb_largeurs - 1)
        return struct.unpack_from(">H", self._tables["hmtx"], 4 * i)[0] \
            / self.unites

    # ------------------------------------------------------- incorporation
    def _dessin(self, glyphe) -> bytes:
        return self._tables["glyf"][
            self._places[glyphe]:self._places[glyphe + 1]]

    def _avec_composants(self, glyphes) -> set:
        """Une lettre accentuée est souvent faite de deux autres dessins."""
        vus, pile = set(), [0, *glyphes]
        while pile:
            g = pile.pop()
            if g in vus or g >= self.nb:
                continue
            vus.add(g)
            d = self._dessin(g)
            if len(d) < 10 or struct.unpack_from(">h", d)[0] >= 0:
                continue
            p, suite = 10, True
            while suite:
                drapeaux, composant = struct.unpack_from(">HH", d, p)
                pile.append(composant)
                p += 4 + (4 if drapeaux & 1 else 2)
                p += 2 if drapeaux & 8 else 4 if drapeaux & 0x40 \
                    else 8 if drapeaux & 0x80 else 0
                suite = bool(drapeaux & 0x20)
        return vus

    def reduire(self, glyphes) -> bytes:
        """Le fichier avec ces seuls dessins ; les numéros ne changent pas."""
        gardes = self._avec_composants(glyphes)
        dessins, places = bytearray(), []
        for g in range(self.nb):
            places.append(len(dessins))
            if g in gardes:
                dessins += self._dessin(g)
                dessins += b"\0" * (-len(dessins) % 4)
        places.append(len(dessins))
        tete = bytearray(self._tables["head"])
        struct.pack_into(">L", tete, 8, 0)
        struct.pack_into(">h", tete, 50, 1)
        tables = {n: self._tables[n] for n in (
            "cvt ", "fpgm", "hhea", "hmtx", "maxp", "prep")
            if n in self._tables}
        tables |= {"glyf": bytes(dessins), "head": bytes(tete),
                   "loca": struct.pack(f">{len(places)}L", *places)}
        return _assembler(tables)

    def objet(self, pdf, lettres) -> pikepdf.Object:
        """
        La police à mettre dans les ressources d'une page. Le texte s'y écrit
        avec le numéro de chaque dessin, sur deux octets.
        """
        dessins = {self.glyphe(x): x for x in sorted(lettres)}
        nom = Name("/" + _prefixe(dessins) + "+" + self.nom)
        fichier = self.reduire(dessins)
        m = 1000 / self.unites
        gras, italique = "bd" in self.nom.lower() or "Bold" in self.nom, \
            self.nom.lower().endswith(("i", "bi", "italic", "oblique"))
        serif = any(self.nom.startswith(f[0][:5]) or "Serif" in self.nom
                    for f in _FICHIERS[SERIF])
        fixe = self.nom.startswith("cour") or "Mono" in self.nom
        flux = pdf.make_stream(fichier)
        flux.Length1 = len(fichier)
        description = pdf.make_indirect(Dictionary(
            Type=Name.FontDescriptor, FontName=nom,
            Flags=32 + 64 * italique + 2 * serif + fixe,
            FontBBox=Array([round(v * m) for v in self.cadre]),
            ItalicAngle=-12 if italique else 0, Ascent=round(self.haut * m),
            Descent=round(self.bas * m), CapHeight=round(self.haut * m * .8),
            StemV=140 if gras else 80, FontFile2=flux))
        largeurs = Array()
        for g in sorted(dessins):
            largeurs.append(g)
            largeurs.append(Array([round(self.largeur(g) * 1000)]))
        descendant = pdf.make_indirect(Dictionary(
            Type=Name.Font, Subtype=Name.CIDFontType2, BaseFont=nom,
            CIDSystemInfo=Dictionary(Registry=String("Adobe"),
                                     Ordering=String("Identity"),
                                     Supplement=0),
            FontDescriptor=description, W=largeurs, DW=1000,
            CIDToGIDMap=Name.Identity))
        return pdf.make_indirect(Dictionary(
            Type=Name.Font, Subtype=Name.Type0, BaseFont=nom,
            Encoding=Name("/Identity-H"), DescendantFonts=Array([descendant]),
            ToUnicode=pdf.make_stream(_vers_unicode(dessins))))


def _format4(t, debut) -> dict:
    n = struct.unpack_from(">H", t, debut + 6)[0] // 2
    fins = struct.unpack_from(f">{n}H", t, debut + 14)
    p = debut + 16 + 2 * n
    debuts = struct.unpack_from(f">{n}H", t, p)
    ecarts = struct.unpack_from(f">{n}H", t, p + 2 * n)
    base = p + 4 * n
    renvois = struct.unpack_from(f">{n}H", t, base)
    resultat = {}
    for i in range(n):
        for c in range(debuts[i], min(fins[i], 0xFFFE) + 1):
            if renvois[i]:
                ou = base + 2 * i + renvois[i] + 2 * (c - debuts[i])
                g = struct.unpack_from(">H", t, ou)[0]
                g = (g + ecarts[i]) & 0xFFFF if g else 0
            else:
                g = (c + ecarts[i]) & 0xFFFF
            if g:
                resultat[c] = g
    return resultat


def _somme(d) -> int:
    d += b"\0" * (-len(d) % 4)
    return sum(struct.unpack(f">{len(d) // 4}L", d)) & 0xFFFFFFFF


def _assembler(tables) -> bytes:
    n = len(tables)
    puissance = n.bit_length() - 1
    entete = struct.pack(">LHHHH", 0x10000, n, 16 << puissance, puissance,
                         16 * n - (16 << puissance))
    index, corps, debut = b"", b"", 12 + 16 * n
    place_tete = 0
    for nom in sorted(tables):
        d = tables[nom]
        if nom == "head":
            place_tete = debut + len(corps)
        index += struct.pack(">4sLLL", nom.encode(), _somme(d),
                             debut + len(corps), len(d))
        corps += d + b"\0" * (-len(d) % 4)
    fichier = bytearray(entete + index + corps)
    struct.pack_into(">L", fichier, place_tete + 8,
                     (0xB1B0AFBA - _somme(bytes(fichier))) & 0xFFFFFFFF)
    return bytes(fichier)


def _prefixe(dessins) -> str:
    n = sum((i + 1) * g for i, g in enumerate(sorted(dessins)))
    return "".join(chr(65 + n // 26 ** i % 26) for i in range(6))


def _vers_unicode(dessins) -> bytes:
    lignes = [f"<{g:04X}> <{x.encode('utf-16-be').hex().upper()}>"
              for g, x in sorted(dessins.items())]
    blocs = "\n".join(
        f"{len(bloc)} beginbfchar\n" + "\n".join(bloc) + "\nendbfchar"
        for i in range(0, len(lignes), 100) for bloc in [lignes[i:i + 100]])
    return (
        "/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >>"
        " def\n/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
        "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
        f"{blocs}\nendcmap\nCMapName currentdict /CMap defineresource pop\n"
        "end\nend\n").encode("ascii")
