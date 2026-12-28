"""Un texte s'accorde avec ses nombres."""
import pytest

from tagwright.core.mots import accorder


@pytest.mark.parametrize("avant, apres", [
    ("0 image(s)", "0 image"),
    ("1 image(s) à décrire", "1 image à décrire"),
    ("2 image(s) non testée(s)", "2 images non testées"),
    ("1 page(s), 3 titre(s)", "1 page, 3 titres"),
    ("2 NON TESTÉ(S)", "2 NON TESTÉS"),
    ("page(s) laissée(s) : 4", "page(s) laissée(s) : 4"),
])
def test_accorder(avant, apres):
    assert accorder(avant) == apres
