# Tests de la recherche sur une vraie base PostgreSQL avec pgvector, dans un schéma à part (pas de Docker à installer,
# mais la base du projet doit tourner : docker compose up -d --wait).
# Les vecteurs viennent de test/exemples/recherche.json (python -m src.outils.enregistrer_exemples).
# Lancement : python -m unittest
import json
from pathlib import Path
import unittest

import psycopg

from src.db import BasePostgres, connecter
from src.decoupage.chunk import Chunk
from src.ingestion.document import Document
from src.ingestion.metadonnees import Metadonnees
from src.recherche.vectorielle import Filtres, chercher
from src.stockage.chunks import empreintes, inserer_par_lots, ligne, metadonnees
from src.stockage.incremental import Empreintes, Voulu, mettre_a_jour, planifier, supprimer
from src.stockage.schema import Indexation, basculer, creer_index, creer_table, ecrire_indexation, lire_indexation

EXEMPLES = json.loads(Path("test/exemples/recherche.json").read_text(encoding="utf-8"))
TELETRAVAIL = "Combien de jours de télétravail par semaine ?"
REPAS = "Quel est le plafond pour un repas avec un client à Lyon ?"
ids = lambda resultats: [r["id"] for r in resultats]  # noqa: E731


def document_de(exemple: dict) -> Document:
    donnees = exemple["document"]
    return Document(
        donnees["id"], donnees["source"], donnees["titre"], donnees["texte"],
        Metadonnees.model_validate(donnees["metadonnees"]),
    )


class TestRecherche(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.connexion = connecter()
        except psycopg.OperationalError as erreur:
            raise unittest.SkipTest(f"PostgreSQL indisponible : {erreur}") from None
        cls.base = BasePostgres(cls.connexion)
        cls.base.query("CREATE EXTENSION IF NOT EXISTS vector")
        cls.base.query("CREATE SCHEMA IF NOT EXISTS essai_recherche")
        cls.base.query("SET search_path TO essai_recherche, public")

    def setUp(self):
        # Chaque test repart de la même table : l'ordre des tests (alphabétique pour unittest) n'importe pas
        self.base.query("DROP TABLE IF EXISTS chunks")
        self.base.query("DROP TABLE IF EXISTS indexation")
        creer_table(self.base, len(EXEMPLES["chunks"][0]["vecteur"]))
        inserer_par_lots(
            self.base,
            [
                ligne(Chunk(**e["chunk"]), document_de(e), e["vecteur"], e["dateFin"])
                for e in EXEMPLES["chunks"]
            ],
        )
        creer_index(self.base)

    @classmethod
    def tearDownClass(cls):
        cls.base.query("SET search_path TO public")
        cls.base.query("DROP SCHEMA IF EXISTS essai_recherche CASCADE")
        cls.connexion.close()

    def question(self, texte: str) -> list[float]:
        return EXEMPLES["questions"][texte]

    def test_les_chunks_les_plus_proches_arrivent_du_plus_proche_au_moins_proche(self):
        resultats = chercher(self.base, self.question(TELETRAVAIL), 3, Filtres(acces=["tous"]))
        # des passages sur le nombre de jours de télétravail : la FAQ, le guide, l'article 4 de l'accord ou de l'avenant.
        # Leurs scores sont proches : on ne fige pas leur ordre exact, qui peut changer d'un enregistrement à l'autre
        attendus = ["FAQ-RH#2", "POL-TTG-01#3", "POL-TT-01#8", "POL-TT-02#10"]
        self.assertEqual(len(resultats), 3)
        self.assertTrue(all(r["id"] in attendus for r in resultats), ids(resultats))
        self.assertGreaterEqual(resultats[0]["score"], resultats[1]["score"])
        self.assertGreaterEqual(resultats[1]["score"], resultats[2]["score"])

    def test_en_octobre_2026_l_accord_de_2023_remplace_ne_sort_plus(self):
        resultats = chercher(self.base, self.question(TELETRAVAIL), 5, Filtres(acces=["tous"], en_vigueur_le="2026-10-01"))
        self.assertIn("POL-TT-02#10", ids(resultats))
        self.assertNotIn("POL-TT-01#8", ids(resultats))

    def test_en_janvier_2026_c_est_l_accord_de_2023_qui_s_appliquait(self):
        resultats = chercher(self.base, self.question(TELETRAVAIL), 3, Filtres(acces=["tous"], en_vigueur_le="2026-01-15"))
        self.assertEqual(resultats[0]["id"], "POL-TT-01#8")
        self.assertNotIn("POL-TT-02#10", ids(resultats))

    def test_le_jour_meme_ou_l_avenant_entre_en_vigueur_c_est_lui_qui_s_applique(self):
        resultats = chercher(
            self.base, self.question(TELETRAVAIL), 5, Filtres(acces=["tous"], types=["accord"], en_vigueur_le="2026-03-01")
        )
        self.assertIn("POL-TT-02#10", ids(resultats))
        self.assertNotIn("POL-TT-01#8", ids(resultats))

    def test_les_filtres_de_type_et_de_site_s_appliquent_avant_de_garder_les_k_meilleurs(self):
        self.assertEqual(
            ids(chercher(self.base, self.question(REPAS), 3, Filtres(acces=["tous"], types=["faq"]))),
            ["FAQ-RH#19", "FAQ-RH#20", "FAQ-RH#21"],
        )
        # trois tickets de Lyon et un de Nantes : à Nantes, il ne reste que le ticket nantais
        self.assertEqual(
            ids(chercher(self.base, self.question(REPAS), 10, Filtres(acces=["tous", "rh"], types=["ticket"], sites=["nantes"]))),
            ["TK-2026-0027#1"],
        )
        self.assertEqual(
            len(chercher(self.base, self.question(REPAS), 10, Filtres(acces=["tous", "rh"], types=["ticket"], sites=["lyon"]))), 3
        )

    def test_index_force_et_filtre_selectif_sans_parcours_iteratif_il_manque_des_resultats(self):
        self.base.query("SET enable_seqscan = off")  # passer par l'index, comme sur une grande table
        self.base.query("SET hnsw.ef_search = 4")  # l'index ne propose que 4 candidats
        try:
            self.base.query("SET hnsw.iterative_scan = off")
            sans = chercher(self.base, self.question(REPAS), 3, Filtres(acces=["tous"], langue="en"))
            self.base.query("SET hnsw.iterative_scan = strict_order")
            avec = chercher(self.base, self.question(REPAS), 3, Filtres(acces=["tous"], langue="en"))
            self.assertLess(len(sans), 2, f"sans parcours itératif : {len(sans)} résultats")
            self.assertEqual(set(ids(avec)), {"GRP-TRV-01#16", "GRP-TRV-01#2"})  # les deux seuls chunks en anglais
        finally:
            self.base.query("RESET enable_seqscan")
            self.base.query("RESET hnsw.ef_search")
            self.base.query("SET hnsw.iterative_scan = strict_order")

    def test_reconstruction_la_nouvelle_table_remplace_l_ancienne_et_accepte_un_upsert(self):
        # Un schéma à part : celui des autres tests ne change pas
        self.base.query("CREATE SCHEMA IF NOT EXISTS essai_reconstruction")
        self.base.query("SET search_path TO essai_reconstruction, public")
        try:
            creer_table(self.base, 768)
            creer_table(self.base, 2, "vector", "chunks_nouveau")
            creer_index(self.base, "vector", "chunks_nouveau")
            basculer(self.base)
            ecrire_indexation(self.base, Indexation("un autre modèle", 2, "vector"))

            index = self.base.query(
                "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema() "
                "AND tablename = 'chunks' ORDER BY indexname"
            )
            self.assertEqual([l["indexname"] for l in index], ["chunks_embedding_idx", "chunks_pkey"])
            self.assertEqual(lire_indexation(self.base), Indexation("un autre modèle", 2, "vector"))

            exemple = EXEMPLES["chunks"][0]
            chunk, document = Chunk(**exemple["chunk"]), document_de(exemple)
            inserer_par_lots(self.base, [ligne(chunk, document, [1, 0], None)])
            inserer_par_lots(self.base, [ligne(chunk, document, [0, 1], None)])  # même id : la ligne est remplacée
            self.assertEqual(
                self.base.query("SELECT embedding::text FROM chunks"), [{"embedding": "[0,1]"}]
            )
        finally:
            self.base.query("SET search_path TO essai_recherche, public")
            self.base.query("DROP SCHEMA IF EXISTS essai_reconstruction CASCADE")

    # Ce test modifie la base de cette classe : il reste le dernier
    def test_indexation_incrementale_mise_a_jour_des_metadonnees_et_suppression(self):
        en_base = [
            Empreintes(**l) for l in self.base.query("SELECT id, empreinte, empreinte_meta FROM chunks")
        ]
        # L'avenant disparaît du corpus, et l'accord de 2023 redevient en vigueur : plus de date de fin
        voulus = []
        for exemple in EXEMPLES["chunks"]:
            if exemple["chunk"]["document"] == "POL-TT-02":
                continue
            date_fin = None if exemple["chunk"]["document"] == "POL-TT-01" else exemple["dateFin"]
            chunk, document = Chunk(**exemple["chunk"]), document_de(exemple)
            e = empreintes(chunk, document, date_fin)
            voulus.append(Voulu(chunk.id, e["empreinte"], e["empreinte_meta"], chunk=chunk, document=document, date_fin=date_fin))
        plan = planifier(voulus, en_base)
        self.assertEqual([len(plan.a_vectoriser), [v.id for v in plan.a_mettre_a_jour], plan.a_supprimer],
                         [0, ["POL-TT-01#8"], ["POL-TT-02#10"]])

        for v in plan.a_mettre_a_jour:
            mettre_a_jour(self.base, v.id, metadonnees(v.document, v.date_fin), v.empreinte_meta)
        supprimer(self.base, plan.a_supprimer)
        resultats = chercher(
            self.base, self.question(TELETRAVAIL), 3, Filtres(acces=["tous"], types=["accord"], en_vigueur_le="2026-10-01")
        )
        self.assertEqual(ids(resultats), ["POL-TT-01#8"])


if __name__ == "__main__":
    unittest.main()
