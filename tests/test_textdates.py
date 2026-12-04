import unittest
from datetime import date, datetime, time

from radar.textdates import PARIS, countdown_targets, find_dates

# Mercredi 2 décembre 2026, 6h du matin
NOW = datetime(2026, 12, 2, 6, 0, tzinfo=PARIS)


def first(text):
    f = find_dates(text, NOW)
    return (f[0].d, f[0].t) if f else None


class TestDates(unittest.TestCase):
    def test_francais_complet(self):
        self.assertEqual(first("Drop vendredi 5 décembre à 18h"), (date(2026, 12, 5), time(18, 0)))

    def test_numerique_et_heure(self):
        self.assertEqual(first("NEXT DROP 05.12 — 18:00"), (date(2026, 12, 5), time(18, 0)))
        self.assertEqual(first("sortie le 12/12 à 19h30"), (date(2026, 12, 12), time(19, 30)))

    def test_anglais(self):
        self.assertEqual(first("Dropping December 6th, 6PM GMT"), (date(2026, 12, 6), time(18, 0)))
        f = find_dates("Dropping December 6th, 6PM GMT", NOW)[0]
        self.assertEqual(f.as_datetime().hour, 19)  # 18h à Londres = 19h à Paris

    def test_am_pm_avec_points(self):
        self.assertEqual(first("Launch on December 10 at 11 a.m"), (date(2026, 12, 10), time(11, 0)))
        self.assertEqual(first("drop Friday 6 p.m."), (date(2026, 12, 4), time(18, 0)))

    def test_jour_seul_et_relatif(self):
        self.assertEqual(first("drop samedi 18h"), (date(2026, 12, 5), time(18, 0)))
        self.assertEqual(first("restock demain 12h"), (date(2026, 12, 3), time(12, 0)))
        self.assertEqual(first("drop ce soir 19h"), (date(2026, 12, 2), time(19, 0)))
        self.assertTrue(find_dates("drop samedi", NOW)[0].weak)

    def test_annee_suivante(self):
        self.assertEqual(first("drop le 9 janvier"), (date(2027, 1, 9), None))

    def test_pas_de_faux_positifs(self):
        self.assertIsNone(first("Hoodie 19.99€ — livraison 48h"))
        self.assertIsNone(first("100% coton, 2/3 jours ouvrés"))
        self.assertIsNone(first("Prix : €10.12"))
        self.assertIsNone(first("ouvert 24/7"))

    def test_heure_avant_la_date(self):
        self.assertEqual(first("18h, le 5 décembre"), (date(2026, 12, 5), time(18, 0)))

    def test_iso(self):
        self.assertEqual(first('data-date="2026-12-05T18:00:00+01:00"'), (date(2026, 12, 5), time(18, 0)))
        self.assertEqual(first("2026-12-05T17:00:00Z"), (date(2026, 12, 5), time(18, 0)))

    def test_compte_a_rebours(self):
        html = '<div class="countdown" data-end="2026-12-05T18:00:00+01:00"></div>'
        self.assertEqual(countdown_targets(html, NOW)[0].hour, 18)
        html2 = '<script>var countdownDate = new Date("December 6, 2026 19:00:00");</script>'
        self.assertEqual(countdown_targets(html2, NOW)[0].day, 6)
        self.assertEqual(countdown_targets('<div data-launch="1796576400"></div>', NOW)[0].year, 2026)


if __name__ == "__main__":
    unittest.main()
