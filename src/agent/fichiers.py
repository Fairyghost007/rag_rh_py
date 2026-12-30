# Chercher sans vecteurs : les outils d'un agent de code, sur le texte des documents de Kalyo rangé en fichiers
# (python -m src.outils.exporter_textes). Lister les fichiers, y chercher un mot comme grep, lire quelques lignes.
from pathlib import Path
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.agent.outil import ResultatOutil, definir_outil

DOSSIER_TEXTES = "donnees/textes"
LIGNES_MAX = 60
RESULTATS_MAX = 25


def normaliser(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn").lower()


class SansParametres(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ParamsMotif(BaseModel):
    model_config = ConfigDict(extra="forbid")

    motif: str = Field(min_length=2, max_length=80, description="Un ou deux mots à chercher, par exemple « pentecote » ou « repas client »")


class ParamsLire(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fichier: str = Field(description="Le nom du fichier, tel que le donnent lister_fichiers ou chercher_texte, par exemple FAQ-RH.md")
    debut: int = Field(ge=1, description="La première ligne à lire")
    fin: int = Field(ge=1, description="La dernière ligne à lire")

    @model_validator(mode="after")
    def ordre(self):
        if self.fin < self.debut:
            raise ValueError("fin doit être au moins égale à debut")
        return self


def outils_fichiers(dossier: str) -> list:
    # Seuls les fichiers .md du dossier se lisent : un nom venu du LLM (« ../../.env ») n'ouvre jamais rien d'autre
    def fichiers() -> list[str]:
        return sorted(f.name for f in Path(dossier).iterdir() if f.is_file() and f.name.endswith(".md"))

    def lire(fichier: str) -> list[str]:
        return (Path(dossier) / fichier).read_text(encoding="utf-8").rstrip("\n").split("\n")

    def executer_lister(args, contexte):
        return ResultatOutil("\n".join(f"{f}  {lire(f)[0]}" for f in fichiers()))

    def executer_chercher(args, contexte):
        mots = normaliser(args.motif).split()
        trouvees: list[str] = []
        for f in fichiers():
            for i, ligne in enumerate(lire(f)):
                texte = normaliser(ligne)
                if all(m in texte for m in mots):
                    trouvees.append(f"{f}:{i + 1}: {ligne.strip()[:200]}")
        if not trouvees:
            return ResultatOutil(f"Aucune ligne ne contient « {args.motif} ».")
        reste = f"\n… et {len(trouvees) - RESULTATS_MAX} lignes de plus : précisez le motif." if len(trouvees) > RESULTATS_MAX else ""
        return ResultatOutil("\n".join(trouvees[:RESULTATS_MAX]) + reste)

    def executer_lire(args, contexte):
        if args.fichier not in fichiers():
            return ResultatOutil(f"Fichier inconnu : {args.fichier}. Utilisez lister_fichiers.")
        lignes = lire(args.fichier)
        if args.debut > len(lignes):
            return ResultatOutil(f"{args.fichier} n'a que {len(lignes)} lignes.")
        derniere = min(args.fin, args.debut + LIGNES_MAX - 1, len(lignes))
        extrait = [f"{args.debut + i}: {l}" for i, l in enumerate(lignes[args.debut - 1 : derniere])]
        return ResultatOutil(f"{args.fichier}, lignes {args.debut} à {derniere} sur {len(lignes)} :\n" + "\n".join(extrait))

    lister = definir_outil(
        "lister_fichiers",
        "Liste les fichiers de la documentation RH de Kalyo (un par document), avec la première ligne de chacun.",
        SansParametres, executer_lister,
    )
    chercher = definir_outil(
        "chercher_texte",
        "Cherche des mots dans tous les fichiers, comme grep, sans tenir compte des accents ni des majuscules : une ligne est "
        "trouvée si elle contient tous les mots. Renvoie les lignes, avec le fichier et le numéro de ligne. Un ou deux mots "
        "suffisent ; si rien ne sort, essayez d'autres mots.",
        ParamsMotif, executer_chercher,
    )
    lire_fichier = definir_outil(
        "lire_fichier",
        f"Lit des lignes d'un fichier, numérotées ({LIGNES_MAX} au plus par appel). Citez ensuite le fichier entre crochets : [FAQ-RH.md].",
        ParamsLire, executer_lire,
    )
    return [lister, chercher, lire_fichier]
