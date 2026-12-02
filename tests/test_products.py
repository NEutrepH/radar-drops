import unittest

from radar.products import category, fits, gender, size_tokens

PREFS = {"taille_haut": "XL", "taille_bas": None, "pointure": None}


class TestTailles(unittest.TestCase):
    def test_lettres(self):
        self.assertEqual(size_tokens("X-Large"), {"XL"})
        self.assertEqual(size_tokens("L/XL"), {"L", "XL"})
        self.assertEqual(size_tokens("XL / Black"), {"XL"})
        self.assertEqual(size_tokens("Extra Large"), {"XL"})
        self.assertEqual(size_tokens("2XL"), {"XXL"})

    def test_taille_unique(self):
        self.assertEqual(size_tokens("One size"), {"TU"})
        self.assertEqual(size_tokens("Taille unique"), {"TU"})
        self.assertEqual(size_tokens("O/S"), {"TU"})

    def test_pantalons(self):
        self.assertEqual(size_tokens("W32 L32"), {"W32"})
        self.assertEqual(size_tokens("32"), {"32"})

    def test_ce_qui_lui_va(self):
        self.assertEqual(fits({"L", "XL"}, "haut", PREFS), "XL")
        self.assertIsNone(fits({"S", "M"}, "haut", PREFS))
        self.assertEqual(fits({"TU"}, "accessoire", PREFS), "TU")
        self.assertEqual(fits({"M", "L", "XL"}, "bas", PREFS), "XL")  # jogging en lettres
        self.assertIsNone(fits({"30", "32"}, "bas", PREFS))          # taille de pantalon pas réglée
        self.assertEqual(fits({"W32", "W34"}, "bas", {**PREFS, "taille_bas": "W32"}), "W32")


class TestCategories(unittest.TestCase):
    def test_categories(self):
        self.assertEqual(category("T-Shirts", "Logo tee"), "haut")
        self.assertEqual(category("", "Short sleeve shirt"), "haut")
        self.assertEqual(category("", "Cargo shorts"), "bas")
        self.assertEqual(category("", "Sweatpants grey"), "bas")
        self.assertEqual(category("", "Coach jacket"), "veste")
        self.assertEqual(category("", "Beanie wool"), "accessoire")
        self.assertEqual(category("", "Carte cadeau 50 €"), "autre")
        self.assertEqual(category("Footwear", "Runner"), "chaussures")

    def test_rayon(self):
        self.assertEqual(gender("", "Womens Hoodie"), "femme")
        self.assertEqual(gender("", "Hoodie", ["men"]), "homme")
        self.assertEqual(gender("", "Jupe-culotte en denim"), "femme")
        self.assertEqual(gender("", "Kids tee"), "enfant")
        self.assertEqual(gender("", "Unisex hoodie", ["women"]), "unisexe")


if __name__ == "__main__":
    unittest.main()
