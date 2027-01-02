# Les chargeurs : chaque fichier du corpus devient un ou plusieurs documents au format commun
from __future__ import annotations

import json
import os
from pathlib import Path

from src.ingestion.document import Document, normaliser
from src.ingestion.html import html_vers_markdown
from src.ingestion.markdown import separer_entete
from src.ingestion.metadonnees import (
    lire_balises_meta,
    lire_entete_yaml,
    lire_yaml_voisin,
    metadonnees_du_ticket,
    valider,
)
from src.ingestion.pdf import pdf_vers_markdown
from src.rgpd.minimisation import lire_annuaire, masquer
from src.ingestion.tickets import charger_tickets, texte_du_ticket

# Les dossiers du corpus à indexer. Les soldes de congés, en SQL, ne sont pas du texte à indexer. Dans scans,
# python -m src.outils.scans écrit, à côté de chaque image, sa transcription en Markdown (les images ne sont pas lues ici)
DOSSIERS = ["politiques", "accords", "managers", "groupe", "intranet", "faq", "tickets", "scans", "drive"]
FORMATS = [".pdf", ".html", ".md", ".json"]


def lister_fichiers(racine: str = "corpus") -> list[str]:
    fichiers: list[str] = []
    for dossier in DOSSIERS:
        try:
            noms = sorted(os.listdir(os.path.join(racine, dossier)))
        except FileNotFoundError:
            if dossier in ("scans", "drive"):
                continue  # un corpus sans document scanné n'a pas de dossier scans
            raise
        for nom in noms:
            if os.path.splitext(nom)[1] in FORMATS:
                fichiers.append(os.path.join(racine, dossier, nom))
    return fichiers


# Un document : son identifiant et son titre viennent de ses métadonnées, validées au passage
def document(source: str, markdown: str, brutes: object) -> Document:
    metadonnees = valider(brutes, source)
    return Document(
        id=metadonnees.id,
        source=source,
        titre=normaliser(metadonnees.titre),
        texte=normaliser(markdown),
        metadonnees=metadonnees,
    )


def charger(chemin: str) -> list[Document]:
    extension = os.path.splitext(chemin)[1]
    if extension == ".html":
        html = Path(chemin).read_text(encoding="utf-8")
        return [document(chemin, html_vers_markdown(html), lire_balises_meta(html))]
    if extension == ".md":
        entete, texte = separer_entete(Path(chemin).read_text(encoding="utf-8"))
        brutes = lire_entete_yaml(entete)
        # Une transcription faite par l'OCR se relit avant d'être crue
        if isinstance(brutes, dict) and brutes.get("relue") is False:
            print(f"{chemin} : transcription pas encore relue (relue: false)")
        return [document(chemin, texte, brutes)]
    if extension == ".pdf":
        markdown = pdf_vers_markdown(chemin)
        return [document(chemin, markdown, lire_yaml_voisin(chemin))]
    if extension == ".json":
        # Un fichier de tickets : un document par ticket clos qui a une réponse
        tickets = [t for t in charger_tickets(chemin) if t["statut"] == "clos" and t["reponse"]]
        noms = lire_annuaire(str(Path(chemin).parent.parent / "soldes" / "soldes.sql"))
        resultat = []
        for ticket in tickets:
            texte = masquer(normaliser(texte_du_ticket(ticket)), noms)[0]  # minimisation avant le découpage
            source = f"{chemin}#{ticket['id']}"
            brut = metadonnees_du_ticket(ticket, texte)
            resultat.append(document(source, texte, {**brut, "titre": masquer(brut["titre"], noms)[0]}))
        return resultat
    raise ValueError(f"{chemin} : format non pris en charge")
