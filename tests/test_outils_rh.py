# Tests des outils métier de Rhéa : le barème kilométrique, et le solde et les tickets sur une base PostgreSQL isolée
# chargée avec corpus/soldes/soldes.sql. Lancement : python -m unittest (la base du projet doit tourner)
import unittest

from src.agent.boucle import AppelOutil, executer
from src.agent.outils_rh import calculer_indemnite_km, consulter_profil, consulter_solde, ouvrir_ticket
from src.rh.bareme import indemnite
from src.rh.donnees import mois_revolus
from tests.base_essai import base_soldes

contexte = {"date": "2026-10-13", "profil": "salarie"}


class TestOutilsRh(unittest.TestCase):
    def test_indemnite_applique_la_tranche_de_la_distance_annuelle(self):
        self.assertEqual(indemnite(320, 6), 212.8)
        self.assertEqual(indemnite(200, 5), 127.2)
        self.assertEqual(indemnite(320, 6, 4900), 150.78)
        self.assertEqual(indemnite(100, 2), indemnite(100, 3))
        self.assertEqual(indemnite(100, 11), indemnite(100, 7))

    def test_calculer_indemnite_km_donne_le_montant_et_rappelle_la_tranche(self):
        outil = calculer_indemnite_km()
        r = outil.executer(outil.valider({"km": 320, "puissance_cv": 6}), contexte)
        self.assertIn("212,80", r.texte)
        self.assertIn("320 × 0,665", r.texte)
        self.assertIn("Au-delà de 5 000 km dans l'année", r.texte)

    def test_consulter_solde_et_profil_lisent_la_session_jamais_un_autre_salarie(self):
        with base_soldes() as base:
            outil = consulter_solde(base)
            r = outil.executer(outil.valider({}), {**contexte, "matricule": "K0101"})
            self.assertIn("matricule K0101", r.texte)
            self.assertIn("9 jours restants (10 acquis, 1 pris)", r.texte)
            self.assertIn("12 jours, à poser avant le 31 mai 2027", r.texte)
            self.assertIn("Aucun salarié n'est connecté", outil.executer({}, contexte).texte)
            self.assertIn("pas au forfait jours", consulter_solde(base).executer({}, {**contexte, "matricule": "K0012"}).texte)
            # Un matricule écrit par le LLM est refusé par Pydantic (champ en trop)
            execution = executer(AppelOutil("a", "consulter_solde", {"matricule": "K0042"}), [outil], {**contexte, "matricule": "K0101"})
            self.assertTrue(execution.erreur)
            profil_outil = consulter_profil(base)
            p = profil_outil.executer(profil_outil.valider({}), {**contexte, "matricule": "K0022"})
            self.assertIn("manager : Marine Marchand", p.texte)
            self.assertIn("5 mois d'ancienneté révolus au 2026-10-13", p.texte)

    def test_ouvrir_ticket_enregistre_la_demande_et_refuse_une_categorie_inconnue(self):
        with base_soldes() as base:
            outil = ouvrir_ticket(base)
            ctx = {**contexte, "matricule": "K0101"}
            args = {
                "categorie": "Paie", "objet": "Astreintes absentes de la paie",
                "message": "Mes deux astreintes de septembre n'apparaissent pas sur ma fiche de paie.",
            }
            r = outil.executer(outil.valider(args), ctx)
            self.assertRegex(r.texte, r"^Ticket n° 1 ouvert dans la catégorie « Paie »")
            lignes = base.query("SELECT matricule, statut FROM demandes_rh")
            self.assertEqual(lignes, [{"matricule": "K0101", "statut": "ouverte"}])
            execution = executer(AppelOutil("t", "ouvrir_ticket", {**args, "categorie": "Salaires"}), [outil], ctx)
            self.assertTrue(execution.erreur)
            self.assertIn("categorie", execution.resultat.texte)

    def test_mois_revolus(self):
        self.assertEqual(mois_revolus("2026-04-29", "2026-10-13"), 5)
        self.assertEqual(mois_revolus("2026-04-29", "2026-10-29"), 6)
        self.assertEqual(mois_revolus("2025-08-19", "2026-10-13"), 13)
        self.assertEqual(mois_revolus("2026-01-31", "2026-02-28"), 1)
        self.assertEqual(mois_revolus("2026-04-29", "2026-01-01"), 0)


if __name__ == "__main__":
    unittest.main()
