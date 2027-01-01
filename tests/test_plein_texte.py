# Tests de la recherche plein texte sur une base PostgreSQL isolée, avec la configuration rhea et unaccent.
# Lancement : python -m unittest (la base du projet doit tourner : docker compose up -d --wait)
import unittest

from src.recherche.plein_texte import chercher_plein_texte
from src.recherche.vectorielle import Filtres
from tests.base_essai import base_plein_texte, ligne_essai

LIGNES = [
    ligne_essai("CA#1", "Article 6. Le code EMA : un enfant malade, trois jours par an, avec un certificat médical.", [1, 0]),
    ligne_essai("CA#2", "Si votre enfant a de la fièvre, prévenez votre manager. Les congés payés se posent dans l'espace RH.", [1, 0]),
    ligne_essai("CA#3", "Article 2. Les congés payés : 25 jours ouvrés par an. Les congés se posent deux semaines à l'avance.", [1, 0]),
    ligne_essai("NF#1", "12.3 Perte : en cas de perte d'un justificatif, une attestation sur l'honneur le remplace.", [1, 0]),
    ligne_essai("NF#2", "Article 5 : les plafonds de repas. Article 7 : l'hébergement. Article 8 : le train.", [1, 0]),
    ligne_essai("MG#1", "Le code EMA figure aussi dans la grille des managers.", [1, 0], acces="manager"),
    ligne_essai("FU#1", "Le code EMA sera remplacé par un nouveau code.", [1, 0], date_effet="2027-01-01"),
]

ids = lambda resultats: [r["id"] for r in resultats]  # noqa: E731


class TestPleinTexte(unittest.TestCase):
    def test_un_code_exact_arrive_en_tete(self):
        with base_plein_texte(LIGNES) as base:
            resultats = chercher_plein_texte(base, "Que veut dire le code EMA ?", 3, Filtres(acces=["tous"], en_vigueur_le="2026-10-01"))
            self.assertEqual(resultats[0]["id"], "CA#1")
            self.assertGreater(resultats[0]["score"], 0)

    def test_les_accents_et_les_pluriels_ne_comptent_pas(self):
        with base_plein_texte(LIGNES) as base:
            self.assertEqual(ids(chercher_plein_texte(base, "fievre", 5, Filtres(acces=["tous", "manager", "rh"]))), ["CA#2"])
            self.assertEqual(set(ids(chercher_plein_texte(base, "conges", 5, Filtres(acces=["tous", "manager", "rh"])))), {"CA#2", "CA#3"})

    def test_un_mot_rare_pese_plus_qu_un_mot_repete_idf(self):
        with base_plein_texte(LIGNES) as base:
            self.assertEqual(ids(chercher_plein_texte(base, "Que dit l'article 12.3 ?", 2, Filtres(acces=["tous", "manager", "rh"]))), ["NF#1", "NF#2"])

    def test_les_filtres_acces_et_version_en_vigueur(self):
        with base_plein_texte(LIGNES) as base:
            tous = ids(chercher_plein_texte(base, "code EMA", 10, Filtres(acces=["tous", "manager", "rh"])))
            self.assertIn("MG#1", tous)
            self.assertIn("FU#1", tous)
            self.assertEqual(ids(chercher_plein_texte(base, "code EMA", 10, Filtres(acces=["tous"], en_vigueur_le="2026-10-01"))), ["CA#1"])

    def test_mots_vides_et_passage_ajoute_ensuite(self):
        with base_plein_texte(LIGNES) as base:
            self.assertEqual(chercher_plein_texte(base, "à été que de c'est", 5, Filtres(acces=["tous", "manager", "rh"])), [])
            from src.stockage.chunks import inserer_par_lots

            inserer_par_lots(base, [ligne_essai("TP#1", "Le forfait mobilités durables rembourse un vélo.", [1, 0])])
            self.assertEqual(ids(chercher_plein_texte(base, "velo", 5, Filtres(acces=["tous", "manager", "rh"]))), ["TP#1"])


if __name__ == "__main__":
    unittest.main()
