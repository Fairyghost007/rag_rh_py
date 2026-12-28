# Tests du rangement des chunks dans PostgreSQL, avec une fausse base qui note les requêtes. Lancement : python -m unittest
import unittest

from src.decoupage.chunk import Chunk
from src.ingestion.document import Document
from src.ingestion.metadonnees import Metadonnees
from src.stockage.chunks import date_de_fin, empreintes, inserer_par_lots, ligne, parametres


def document(id_: str, titre: str, date_effet: str, **extra) -> Document:
    return Document(
        id_, f"corpus/accords/{id_}.pdf", titre, "…",
        Metadonnees(
            id=id_, titre=titre, type="accord", date_effet=date_effet,
            acces="tous", langue="fr", site=["lyon", "nantes"], **extra,
        ),
    )


# L'accord télétravail et l'avenant qui le remplace, réduits à leurs métadonnées
accord = document("POL-TT-01", "Accord d'entreprise relatif au télétravail", "2024-01-01", remplace_par="POL-TT-02")
avenant = document("POL-TT-02", "Avenant n° 2 à l'accord télétravail", "2026-03-01", remplace="POL-TT-01")


class FausseBase:
    def __init__(self):
        self.requetes = []

    def query(self, sql, parametres=()):
        self.requetes.append(list(parametres))
        return []


class TestStockage(unittest.TestCase):
    def test_parametres_numérote_les_valeurs_d_un_lot_ligne_apres_ligne(self):
        self.assertEqual(parametres(2, 3), "(%s, %s, %s), (%s, %s, %s)")

    def test_ligne_met_le_chunk_les_metadonnees_et_le_vecteur_dans_l_ordre_des_colonnes(self):
        chunk = Chunk("POL-TT-02#4", "POL-TT-02", ["Avenant n° 2 à l'accord télétravail"], "…", 80)
        valeurs = ligne(chunk, avenant, [0.5, -0.25], None)
        self.assertEqual(len(valeurs), 14)
        self.assertEqual(valeurs[5:11], ["accord", "tous", "fr", ["lyon", "nantes"], "2026-03-01", None])
        self.assertRegex(str(valeurs[11]), r"^[0-9a-f]{64}$")  # les deux empreintes, en SHA-256
        self.assertRegex(str(valeurs[12]), r"^[0-9a-f]{64}$")
        self.assertEqual(valeurs[13], "[0.5,-0.25]")

    def test_empreintes_un_changement_de_metadonnees_ne_touche_pas_l_empreinte_du_texte(self):
        chunk = Chunk("POL-TT-01#8", "POL-TT-01", ["Accord d'entreprise relatif au télétravail"], "…", 80)
        avant = empreintes(chunk, accord, None)
        apres = empreintes(chunk, accord, "2026-03-01")  # l'avenant arrive : l'accord reçoit une date de fin
        self.assertEqual(apres["empreinte"], avant["empreinte"])
        self.assertNotEqual(apres["empreinte_meta"], avant["empreinte_meta"])

    def test_date_de_fin_un_document_remplace_cesse_de_s_appliquer_quand_son_remplacant_entre_en_vigueur(self):
        documents = {accord.id: accord, avenant.id: avenant}
        self.assertEqual(date_de_fin(accord, documents), "2026-03-01")
        self.assertIsNone(date_de_fin(avenant, documents))

    def test_inserer_par_lots_envoie_une_requete_insert_par_lot(self):
        base = FausseBase()
        lignes = [[i] * 14 for i in range(5)]
        self.assertEqual(inserer_par_lots(base, lignes, 2), 3)
        self.assertEqual([len(valeurs) for valeurs in base.requetes], [28, 28, 14])


if __name__ == "__main__":
    unittest.main()
