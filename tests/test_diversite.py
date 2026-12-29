# Tests de la diversité : MMR et fusion des passages voisins, avec des vecteurs écrits à la main. Lancement : python -m unittest
import unittest

from src.recherche.diversite import fusionner_voisins, ids_du_passage, mmr


def passage(id_: str, score: float = 0.5) -> dict:
    return {"id": id_, "document": id_.split("#")[0], "titres": [id_], "texte": f"texte de {id_}", "score": score}


ids = lambda resultats: [r["id"] for r in resultats]  # noqa: E731


class TestDiversite(unittest.TestCase):
    def test_mmr_un_passage_presque_identique_cede_sa_place_a_un_passage_different(self):
        candidats = [
            {**passage("A#1"), "vecteur": [1, 0]},
            {**passage("A2#1"), "vecteur": [0.999, 0.045]},
            {**passage("B#1"), "vecteur": [0, 1]},
        ]
        self.assertEqual(ids(mmr(candidats, 2, 1)), ["A#1", "A2#1"])
        self.assertEqual(ids(mmr(candidats, 2, 0.7)), ["A#1", "B#1"])
        self.assertNotIn("vecteur", mmr(candidats, 1, 0.7)[0])

    def test_mmr_la_pertinence_vient_du_rang_pas_du_score(self):
        candidats = [
            {**passage("L#1", 0.45), "vecteur": [1, 0]},
            {**passage("V#1", 0.72), "vecteur": [0, 1]},
        ]
        self.assertEqual(ids(mmr(candidats, 2, 1)), ["L#1", "V#1"])

    def test_fusion_des_voisins_deux_morceaux_qui_se_suivent_ne_font_plus_qu_un(self):
        fusion = fusionner_voisins([passage("CA#17", 0.8), passage("NF#3", 0.7), passage("CA#16", 0.6), passage("CA#19", 0.5)])
        self.assertEqual(ids(fusion), ["CA#16+17", "NF#3", "CA#19"])
        self.assertEqual(fusion[0]["texte"], "texte de CA#16\n\ntexte de CA#17")
        self.assertEqual(fusion[0]["score"], 0.8)
        self.assertEqual(ids_du_passage("CA#16+17"), ["CA#16", "CA#17"])
        self.assertEqual(ids_du_passage("POL-NF-01#4"), ["POL-NF-01#4"])

    def test_fusion_des_voisins_un_identifiant_sans_position_reste_tel_quel(self):
        self.assertEqual(
            ids(fusionner_voisins([passage("GUIDE"), passage("CA#16+17"), passage("CA#18")])),
            ["GUIDE", "CA#16+17", "CA#18"],
        )


if __name__ == "__main__":
    unittest.main()
