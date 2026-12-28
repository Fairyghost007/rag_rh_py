# Le chunk : un passage d'un document, assez court pour être vectorisé, et qui sait d'où il vient
from dataclasses import dataclass


@dataclass
class Chunk:
    id: str  # l'identifiant du document, puis le rang du chunk : POL-NF-01#4
    document: str  # l'identifiant du document, celui que Rhéa citera
    titres: list[str]  # le chemin de titres de sa section, du titre du document jusqu'au plus proche
    texte: str  # en Markdown
    taille: int  # mesurée comme le modèle d'embedding la mesure, en tokens
    contexte: str | None = None  # une ou deux phrases qui situent le chunk dans son document, rédigées par un LLM

    def vers_json(self) -> dict:
        donnees = {
            "id": self.id,
            "document": self.document,
            "titres": self.titres,
            "texte": self.texte,
            "taille": self.taille,
        }
        if self.contexte is not None:
            donnees["contexte"] = self.contexte
        return donnees
