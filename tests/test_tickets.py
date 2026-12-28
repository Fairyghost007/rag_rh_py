# Tests de l'ingestion des tickets RH. Lancement : python -m unittest
import unittest

from src.ingestion.tickets import Ticket, charger_tickets, donnees_personnelles, nettoyer, texte_du_ticket

TICKET: Ticket = {
    "id": "TK-TEST",
    "date": "2026-05-04",
    "site": "lyon",
    "demandeur": {"matricule": "K0999", "prenom": "Léa", "nom": "Martin"},
    "categorie": "Congés et absences",
    "sujet": "enfant malade",
    "message": "Bjr, mon fils a de la fievre, je pose quoi ? Merci d'avance. Léa\n\nEnvoyé depuis mon téléphone",
    "reponse": "Bonjour Léa,\n\nPosez le code EMA dans l'espace RH.\n\nBien cordialement,\nNora Leblanc, service RH",
    "traite_par": "K0006",
    "statut": "clos",
}


class TestTickets(unittest.TestCase):
    def test_seules_la_question_et_la_reponse_sont_indexees_sans_formules_ni_signatures(self):
        self.assertEqual(
            texte_du_ticket(TICKET),
            "Question : mon fils a de la fievre, je pose quoi ?\n\nRéponse du service RH : Posez le code EMA dans l'espace RH.",
        )
        # Sans virgule après « Bonjour », avec « remercie » (pas « merci ») et un prénom accentué en signature
        eloise = {**TICKET, "demandeur": {**TICKET["demandeur"], "prenom": "Éloïse"}}
        self.assertEqual(
            nettoyer("Bonjour je voudrais poser des CP. Je vous remercie. Éloïse", eloise),
            "je voudrais poser des CP. Je vous remercie",
        )
        # un mot à majuscule sans ponctuation n'est pas un prénom
        self.assertEqual(nettoyer("Bonjour Je pose quoi ?", TICKET), "Je pose quoi ?")

    def test_les_donnees_personnelles_sont_reperees(self):
        self.assertEqual(
            donnees_personnelles("Léa, joignable au 06 39 98 27 14, arrêt de travail", TICKET),
            ["nom", "téléphone", "santé"],
        )
        self.assertEqual(donnees_personnelles(texte_du_ticket(TICKET), TICKET), ["santé"])  # le prénom est parti avec les formules

    def test_les_vrais_tickets_95_a_indexer_sans_le_nom_de_leur_demandeur(self):
        tickets = charger_tickets()
        a_indexer = [t for t in tickets if t["statut"] == "clos" and t["reponse"]]
        self.assertEqual(len(tickets), 100)
        self.assertEqual(len(a_indexer), 95)
        self.assertTrue(all("nom" not in donnees_personnelles(texte_du_ticket(t), t) for t in a_indexer))


if __name__ == "__main__":
    unittest.main()
