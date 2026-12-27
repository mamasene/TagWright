"""
Test minimal de Phase 0 : la structure factice de l'arbre est cohérente.

Ce test n'a PAS besoin de wxPython : il vérifie juste la donnée.
Lancer avec : python -m pytest tests/   (ou simplement python tests/test_structure_factice.py)
"""
import ast
import os

def charger_faux_arbre():
    chemin = os.path.join(
        os.path.dirname(__file__), "..", "tagwright", "ui", "tag_tree_panel.py"
    )
    src = open(chemin, encoding="utf-8").read()
    arbre = ast.parse(src)
    for node in arbre.body:
        if isinstance(node, ast.Assign):
            cible = node.targets[0]
            if getattr(cible, "id", "") == "FAUX_ARBRE":
                return ast.literal_eval(node.value)
    raise AssertionError("FAUX_ARBRE introuvable")

def test_racine_est_document():
    role, libelle, enfants = charger_faux_arbre()
    assert role == "Document"
    assert len(enfants) > 0

def test_structure_bien_formee():
    """Chaque noeud est un triplet (role:str, libelle:str, enfants:list)."""
    def verifier(noeud):
        assert isinstance(noeud, tuple) and len(noeud) == 3
        role, libelle, enfants = noeud
        assert isinstance(role, str) and role
        assert isinstance(libelle, str) and libelle
        assert isinstance(enfants, list)
        for e in enfants:
            verifier(e)
    verifier(charger_faux_arbre())

if __name__ == "__main__":
    test_racine_est_document()
    test_structure_bien_formee()
    print("OK : tous les tests de Phase 0 passent.")
