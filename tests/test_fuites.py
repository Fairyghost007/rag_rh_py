# Tests des fuites par le contexte et la journalisation : aucun secret dans les prompts, caviardage avant l'index,
# erreurs du terminal caviardées, et journal qui ne garde que des références sous pseudonyme.
# Les fausses clés sont assemblées au moment du test. Lancement : python -m unittest
import json
from pathlib import Path
import re
import tempfile
import unittest

from src.agent.journal import journal_jsonl, purger_journal
from src.ingestion.pipeline import ingerer
from src.ingestion.secrets import caviarder, pour_le_terminal

x = lambda n: "Ab3" * (n // 3 + 1)  # noqa: E731
FAUSSES = {"clé OpenAI": f"sk-proj-{x(48)}", "jeton GitHub": f"ghp_{x(36)}", "mot de passe": "mot de passe : Ete2026!"}


class TestFuites(unittest.TestCase):
    def test_rien_de_secret_dans_les_prompts(self):
        for p in sorted(Path("prompts").glob("*.md")):
            self.assertEqual(caviarder(p.read_text(encoding="utf-8"))[1], [], f"{p} contient un secret")

    def test_caviarder_retire_les_secrets_connus(self):
        r, regles = caviarder(f"Voici ma clé {FAUSSES['clé OpenAI']} et {FAUSSES['jeton GitHub']}, {FAUSSES['mot de passe']}.")
        self.assertEqual(regles, ["clé OpenAI", "jeton GitHub", "mot de passe"])
        self.assertNotIn("Ab3Ab3", r)
        self.assertIn("[secret retiré]", r)
        self.assertEqual(caviarder("mot de passe : impossible de me connecter")[1], [])
        self.assertEqual(caviarder("mot de passe : soleilbleu")[1], [])
        self.assertEqual(caviarder("postgres://ghoste@localhost:5433/ghoste")[1], [])

    def test_pour_le_terminal_caviarde_la_cause(self):
        texte = pour_le_terminal(ValueError(f"401 Incorrect API key provided: {FAUSSES['clé OpenAI']}"))
        self.assertNotIn("Ab3Ab3", texte)
        self.assertIn("[secret retiré]", texte)

    def test_une_cle_collee_dans_un_ticket_est_caviardee_avant_l_index(self):
        with tempfile.TemporaryDirectory(prefix="fuites-") as racine:
            for dossier in ["politiques", "accords", "managers", "groupe", "intranet", "faq", "tickets"]:
                (Path(racine) / dossier).mkdir(parents=True, exist_ok=True)
            base = {"date": "2026-10-01", "site": "lyon", "demandeur": {"matricule": "K0101", "prenom": "Yanis", "nom": "Boucher"},
                    "categorie": "Paie", "traite_par": "K0008", "statut": "clos", "reponse": "Réponse RH"}
            (Path(racine) / "tickets" / "tickets.json").write_text(json.dumps([
                {**base, "id": "TK-2026-9201", "sujet": f"Accès à l'outil ({FAUSSES['jeton GitHub']})",
                 "message": f"Voici ma clé {FAUSSES['clé OpenAI']}, qu'est-ce qui ne va pas ? {FAUSSES['mot de passe']}"},
            ]), encoding="utf-8")
            sortie = str(Path(racine) / "documents.jsonl")
            journal = str(Path(racine) / "ingestion.log")
            bilan = ingerer(racine=racine, sortie=sortie, journal=journal)
            self.assertEqual(bilan.secrets, [{"id": "TK-2026-9201", "regles": ["jeton GitHub", "clé OpenAI", "mot de passe"]}])
            self.assertIn("voici ma clé [secret retiré]", bilan.documents[0].texte.lower())
            self.assertEqual(bilan.documents[0].titre, "Accès à l'outil ([secret retiré])")
            ecrit = Path(sortie).read_text(encoding="utf-8") + Path(journal).read_text(encoding="utf-8")
            self.assertNotIn(FAUSSES["clé OpenAI"], ecrit)
            self.assertNotIn(FAUSSES["jeton GitHub"], ecrit)
            self.assertIn("SECRET TK-2026-9201", ecrit)

    def test_journal_ne_garde_que_des_references_sous_pseudonyme(self):
        with tempfile.TemporaryDirectory(prefix="journal-fuites-") as dossier:
            ecrire = journal_jsonl(dossier, cle=str(Path(dossier) / "cle"))
            entree = {
                "horodatage": "2026-10-13T12:00:00.000Z", "matricule": "K0101", "profil": "salarie",
                "tour": 1, "outil": "chercher_documents", "champs": ["requete"], "statut": "ok",
                "duree_ms": 2239, "passages": ["FAQ-RH#2", "ORGANIGRAMME-K0101#1"],
            }
            ecrire(entree)
            ecrire({**entree, "tour": 2, "outil": "inconnu", "champs": ["cagibula"]})
            brut = (Path(dossier) / "agent-2026-10-13.jsonl").read_text(encoding="utf-8")
            lignes = [json.loads(l) for l in brut.strip().split("\n")]
            self.assertEqual([l["tour"] for l in lignes], [1, 2])
            self.assertNotRegex(brut, r"K0101")
            self.assertIsNotNone(re.fullmatch(r"[0-9a-f]{16}", lignes[0]["salarie"]))
            self.assertEqual(lignes[0]["salarie"], lignes[1]["salarie"])
            self.assertEqual(lignes[0]["champs"], ["requete"])
            self.assertEqual(lignes[0]["passages"], ["FAQ-RH#2", f"ORGANIGRAMME-{lignes[0]['salarie']}#1"])
            self.assertEqual(lignes[1]["outil"], "inconnu")
            self.assertEqual(lignes[1]["champs"], ["cagibula"])
            (Path(dossier) / "agent-2025-01-01.jsonl").write_text("{}\n")
            self.assertEqual(purger_journal(dossier, "2026-10-13"), ["agent-2025-01-01.jsonl"])
            self.assertFalse((Path(dossier) / "agent-2025-01-01.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
