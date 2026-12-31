# Tests de la lecture des documents scannés : les contrôles d'une note de frais lue par OCR+LLM, sur trois lectures
# gardées ici (scan net, flou, très flou), et le circuit des transcriptions (fichier Markdown, empreinte, chargement).
# L'OCR et le LLM ne sont pas appelés. Lancement : python -m unittest
import unittest

from src.ingestion.chargeurs import charger
from src.ingestion.markdown import separer_entete
from src.ingestion.metadonnees import lire_entete_yaml, valider
from src.vision.note_de_frais import NoteDeFrais, LigneNote, controler, lire_date
from src.vision.transcrire import empreinte_transcrite, fichier_transcription


def ligne(date, nature, detail, montant):
    return LigneNote(date=date, nature=nature, detail=detail, montant=montant)


nette = NoteDeFrais(
    nom="Moreau", prenom="Morgane", matricule="K0101", objet="Atelier client à Paris",
    lignes=[
        ligne("06/10/26", "Transport", "TGV Lyon - Paris A/R", 112),
        ligne("06/10/26", "Hôtel", "1 nuit, petit déj. inclus", 148),
        ligne("06/10/26", "Repas", "Dîner seul", 24.5),
        ligne("07/10/26", "Repas", "Déjeuner client (2 pers.)", 82),
        ligne("07/10/26", "Transport", "Métro", 4.2),
    ],
    total=370.7,
)
jour = {"date": "2026-10-17", "matricule": "K0101"}
niveaux = lambda cs: [f"{niveau} : {texte}".replace("\u202f", " ").replace("\u00a0", " ") for niveau, texte in cs]  # noqa: E731


class TestVision(unittest.TestCase):
    def test_une_note_lue_sans_erreur_seuls_les_depassements_resortent(self):
        c = niveaux(controler(nette, **jour))
        self.assertEqual(len(c), 2)
        self.assertRegex(c[0], r"^dépassement : ligne 2 \(1 nuit\(s\) d'hôtel à Paris\) : 148,00 € pour un plafond de 130,00 €, 18,00 €")
        self.assertRegex(c[1], r"^dépassement : ligne 3 \(repas seul\) : 24,50 € pour un plafond de 20,00 €")
        self.assertFalse(any("ligne 4" in t for t in c))

    def test_scan_flou_un_montant_mal_lu_se_voit_a_la_somme(self):
        floue = nette.model_copy(update={
            "prenom": None, "matricule": "KD101",
            "lignes": [
                ligne("06/10/20", "Transport", "TGV Lyon - Paris A/R", 112),
                ligne("06/10/2", "Hôtel", "1 nuit, petit déj. inclus", 146),
                *[ligne(l.date[:7], l.nature, l.detail, l.montant) for l in nette.lignes[2:]],
            ],
        })
        c = niveaux(controler(floue, **jour))
        self.assertIn("à relire : matricule illisible ou mal lu (KD101)", c)
        self.assertTrue(any(t.startswith("anomalie : ligne 1 : dépense du 2020-10-06, plus de 30 jours") for t in c))
        self.assertIn("à relire : ligne 2 : date illisible (06/10/2)", c)
        self.assertTrue(any("anomalie : la somme des lignes (368,70 €) ne fait pas le total écrit (370,70 €)" in t for t in c))

    def test_scan_tres_flou_une_note_inventee_se_trahit_par_ses_dates(self):
        inventee = NoteDeFrais(
            nom="KALYO", prenom=None, matricule=None, objet="Note de frais",
            lignes=[
                ligne("24/03/2023", "Transport", "Train Lyon - Paris", 112),
                ligne("24/03/2023", "Repas", "Restaurant", 45),
                ligne("24/03/2023", "Hébergement", "Hotel", 150),
                ligne("25/03/2023", "Transport", "Taxi", 25),
            ],
            total=332,
        )
        c = niveaux(controler(inventee, **jour))
        self.assertFalse(any("la somme des lignes" in t for t in c))
        self.assertIn("à relire : matricule illisible ou mal lu (vide)", c)
        self.assertEqual(sum(1 for t in c if "plus de 30 jours" in t), 4)

    def test_controle_note_dun_autre_salarie_et_date_future(self):
        c = niveaux(controler(nette.model_copy(update={"lignes": [ligne("20/10/26", "Transport", "Métro", 4.2)], "total": 4.2}),
                              date="2026-10-17", matricule="K0042"))
        self.assertIn("anomalie : la note est au matricule K0101, pas à celui du salarié connecté (K0042)", c)
        self.assertIn("anomalie : ligne 1 : date dans le futur (2026-10-20)", c)
        lyon = nette.model_copy(update={
            "objet": "Formation à Lyon",
            "lignes": [ligne("06/10/26", "Transport", "TGV Nantes - Paris - Lyon", 90), ligne("06/10/26", "Hôtel", "1 nuit à Lyon", 120)],
            "total": 210,
        })
        self.assertTrue(any("dépassement : ligne 2 (1 nuit(s) d'hôtel) : 120,00 € pour un plafond de 95,00 €" in t
                            for t in niveaux(controler(lyon, **jour))))

    def test_lire_date(self):
        self.assertEqual(lire_date("06/10/26"), "2026-10-06")
        self.assertEqual(lire_date("6/10/2026"), "2026-10-06")
        self.assertIsNone(lire_date("06/10/2"))
        self.assertIsNone(lire_date("31/02/26"))
        self.assertIsNone(lire_date(None))

    def test_une_transcription_en_tete_valide_empreinte_relisible_relue_false(self):
        metadonnees = {"id": "NS-TEST-01", "titre": "Essai", "type": "intranet", "date_effet": "2026-10-12", "acces": "tous", "langue": "fr", "site": ["nantes"]}
        empreinte = "a" * 64
        fichier = fichier_transcription(metadonnees, {"image": "corpus/scans/essai.jpg", "empreinte": empreinte, "modele": "modele-test", "date": "2026-10-17"}, "# Titre\n\nTexte.")
        entete, texte = separer_entete(fichier)
        brutes = lire_entete_yaml(entete)
        self.assertEqual(valider(brutes, "essai").id, "NS-TEST-01")
        self.assertIs(brutes["relue"], False)
        self.assertEqual(empreinte_transcrite(fichier), empreinte)
        self.assertEqual(texte, "# Titre\n\nTexte.")

    def test_la_note_de_service_scannee_relue_se_charge_comme_document(self):
        docs = charger("corpus/scans/NS-NA-2026-07.md")
        self.assertEqual(len(docs), 1)
        doc = docs[0]
        self.assertEqual(doc.id, "NS-NA-2026-07")
        self.assertEqual(doc.metadonnees.type, "intranet")
        self.assertEqual(doc.metadonnees.site, ["nantes"])
        self.assertIn("l'abri à vélos de la cour est fermé", doc.texte)
        self.assertIn("du lundi 2 novembre au vendredi 13 novembre 2026", doc.texte)


if __name__ == "__main__":
    unittest.main()
