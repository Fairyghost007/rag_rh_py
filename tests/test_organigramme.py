# Tests de l'organigramme en graphe : requêtes récursives et outil de Rhéa, sur la base PostgreSQL du projet
# (corpus/soldes/soldes.sql chargé par python -m src.outils.charger_donnees_rh). Sans LLM. Lancement : python -m unittest
import unittest

from src.agent.boucle import executer
from src.agent.organigramme import consulter_organigramme
from src.db import BasePostgres, connecter
from src.graphe.organigramme import chaine, equipe, trouver, verifier


class TestOrganigramme(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.connexion = connecter()
        except Exception:
            raise unittest.SkipTest("base PostgreSQL indisponible")
        cls.base = BasePostgres(cls.connexion)

    @classmethod
    def tearDownClass(cls):
        cls.connexion.close()

    def test_chaine_remonte_du_salarie_jusqua_la_direction(self):
        self.assertEqual([(p["matricule"], p["niveau"]) for p in chaine(self.base, "K0042")],
                         [("K0042", 0), ("K0035", 1), ("K0001", 2)])
        self.assertEqual([p["matricule"] for p in chaine(self.base, "K0001")], ["K0001"])
        self.assertEqual(chaine(self.base, "K9999"), [])

    def test_equipe_directe_et_total_en_descendant(self):
        directs, total = equipe(self.base, "K0035")
        self.assertEqual(len(directs), 9)
        self.assertEqual(total, 9)
        directs_dir, total_dir = equipe(self.base, "K0001")
        self.assertEqual(len(directs_dir), 14)
        self.assertGreater(total_dir, len(directs_dir))
        self.assertEqual(equipe(self.base, "K0042")[0], [])

    def test_trouver_matricule_nom_sans_accent_et_homonymes(self):
        self.assertEqual([p["matricule"] for p in trouver(self.base, "k0042")], ["K0042"])
        self.assertEqual([p["matricule"] for p in trouver(self.base, "eva guerin")], ["K0035"])
        self.assertEqual([p["matricule"] for p in trouver(self.base, "Guérin Eva")], ["K0035"])
        self.assertGreaterEqual(len(trouver(self.base, "Lucas")), 2)
        self.assertTrue(all(p["nom"] != "Chevalier" for p in trouver(self.base, "Eva")))
        self.assertEqual(trouver(self.base, "Personne Inconnue"), [])

    def test_verifier_trouve_la_direction_et_une_boucle_sans_laisser_de_trace(self):
        sain = verifier(self.base)
        self.assertEqual([p["matricule"] for p in sain["racines"]], ["K0001", "K0002", "K0003", "K0004"])
        self.assertEqual(sain["managersInconnus"], [])
        self.assertEqual(sain["boucles"], [])
        # Eva Guérin devient, par erreur, la subordonnée d'Adèle Lucas : on annule la modification en fin d'essai
        try:
            with self.connexion.transaction():
                self.base.query("UPDATE salaries SET manager = 'K0042' WHERE matricule = 'K0035'")
                casse = verifier(self.base)
                self.assertEqual(len(casse["boucles"]), 1)
                self.assertEqual(sorted(casse["boucles"][0]), ["K0035", "K0042"])
                self.assertEqual([p["matricule"] for p in chaine(self.base, "K0042")], ["K0042", "K0035"])
                self.assertEqual(equipe(self.base, "K0035")[1], 10)
                raise _Annuler()
        except _Annuler:
            pass

    def test_consulter_organigramme_donne_manager_et_fiche_citable(self):
        outil = consulter_organigramme(self.base)
        moi = outil.executer(outil.valider({"personne": None}), {"date": "2026-10-17", "matricule": "K0042", "profil": "salarie"})
        self.assertIn("Le salarié connecté : Adèle Lucas (K0042)", moi.texte)
        self.assertIn("Manager : Eva Guérin (K0035), Responsable projets clients", moi.texte)
        self.assertIn("Au-dessus : Noémie Millet (K0001)", moi.texte)
        self.assertRegex(moi.texte, r'^<passage source="ORGANIGRAMME-K0042#1"')
        self.assertEqual([p["id"] for p in moi.passages], ["ORGANIGRAMME-K0042#1"])
        eva = outil.executer(outil.valider({"personne": "Eva Guerin"}), {"date": "2026-10-17", "profil": "salarie"})
        self.assertIn("Équipe directe (9 personnes)", eva.texte)
        direction = outil.executer(outil.valider({"personne": "Noémie Millet"}), {"date": "2026-10-17", "profil": "salarie"})
        self.assertIn("fait partie de la direction", direction.texte)
        self.assertIn("Équipe directe (14 personnes)", direction.texte)
        self.assertNotIn("autres", direction.texte)
        self.assertRegex(direction.texte, r"En tout, \d+ personnes dépendent de cette personne")

    def test_champ_facultatif_omis_vaut_null_et_nom_ambigu_ou_inconnu(self):
        outil = consulter_organigramme(self.base)
        r = executer(__import__("src.agent.llm_agent", fromlist=["AppelOutil"]).AppelOutil("a", "consulter_organigramme", {}),
                     [outil], {"date": "2026-10-17", "matricule": "K0042", "profil": "salarie"})
        self.assertFalse(r.erreur)
        self.assertIn("Le salarié connecté : Adèle Lucas", r.resultat.texte)
        self.assertIn("Plusieurs personnes correspondent", outil.executer(outil.valider({"personne": "Lucas"}), {"date": "2026-10-17", "profil": "salarie"}).texte)
        inconnu = outil.executer(outil.valider({"personne": "référente handicap"}), {"date": "2026-10-17", "profil": "salarie"}).texte
        self.assertIn("Personne ne s'appelle « référente handicap »", inconnu)
        self.assertIn("cherchez d'abord son nom dans la documentation", inconnu)
        self.assertIn("Aucun salarié n'est connecté", outil.executer(outil.valider({"personne": None}), {"date": "2026-10-17", "profil": "salarie"}).texte)


class _Annuler(Exception):
    pass


if __name__ == "__main__":
    unittest.main()
