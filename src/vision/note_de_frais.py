# Lire une note de frais scannée (formulaire NDF-03) et la contrôler. L'OCR local (Tesseract) reconnaît le texte,
# puis un LLM (Groq) range les champs dans un schéma JSON ; l'OCR comme le LLM peuvent lire de travers un chiffre
# manuscrit, et rien ne le signale. Le code vérifie donc ce qui se vérifie : la somme des lignes contre le total écrit,
# la vraisemblance (matricule, dates, identité), les champs illisibles et les plafonds de la politique notes de frais.
# Sur un scan trop flou, un modèle peut inventer une note entière, avec un total cohérent ; seules les dates et
# l'identité trahissent alors l'invention. Le résultat est une aide à la relecture : la note reste validée par le
# manager, puis contrôlée par le service finance et paie (POL-NF-01, article 4)
import json
import re
from datetime import date as Date

from pydantic import BaseModel, Field

from src.llm import Usage, creer_llm

CONSIGNE_NOTE = """Voici le texte reconnu par l'OCR d'une note de frais scannée (formulaire NDF-03). Rends ses champs en un seul objet JSON, sans texte autour.
Recopie les textes tels qu'ils sont écrits. Les montants en nombres : « 57,30 € » donne 57.3.
Une ligne du tableau des dépenses par ligne remplie. Un champ illisible ou vide : null. Ne devine jamais une valeur."""


class LigneNote(BaseModel):
    date: str | None = Field(description="Telle qu'écrite, par exemple 21/03/25")
    nature: str | None = Field(description="Transport, Hôtel, Repas…")
    detail: str | None = None
    montant: float | None = Field(description="En euros, sans le symbole : 57,30 € donne 57.3")


class NoteDeFrais(BaseModel):
    nom: str | None = None
    prenom: str | None = None
    matricule: str | None = None
    objet: str | None = Field(description="L'objet de la mission", default=None)
    lignes: list[LigneNote] = Field(default_factory=list)
    total: float | None = Field(description="Le total écrit sur le formulaire, en euros", default=None)


def lire_note(texte_ocr: str, llm=None) -> tuple[NoteDeFrais, int, Usage]:
    """Extrait les champs du texte OCR, avec une seconde chance si le JSON n'est pas conforme."""
    from pydantic import ValidationError

    llm = llm or creer_llm()
    schema = json.dumps(NoteDeFrais.model_json_schema(), ensure_ascii=False)
    debut = f"{CONSIGNE_NOTE}\n\nSchéma JSON :\n{schema}\n\nTexte OCR :"
    usage = Usage(0, 0, 0)
    consigne = ""
    for essai in (1, 2):
        r = llm(debut, f"{consigne}\n{texte_ocr}")
        usage.entree += r.usage.entree
        usage.en_cache += r.usage.en_cache
        usage.sortie += r.usage.sortie
        try:
            return NoteDeFrais.model_validate_json(r.texte), essai, usage
        except (ValidationError, ValueError) as erreur:
            consigne = f"Attention : la réponse précédente était invalide ({str(erreur).splitlines()[0]}). Rends uniquement l'objet JSON attendu."
    raise ValueError(f"Lecture de la note non conforme après deux essais. {consigne}")


# Les plafonds de la politique notes de frais (POL-NF-01, article 5), par personne et par repas, ou par nuit, en euros
PLAFONDS = {
    "nuitParis": 130,
    "nuitAilleurs": 95,
    "repasSeul": 20,
    "repasClientParis": 45,
    "repasClientAilleurs": 35,
}

Controle = tuple[str, str]  # (niveau, texte)
euros = lambda n: f"{n:,.2f} €".replace(",", " ").replace(".", ",")  # noqa: E731


def lire_date(texte: str | None) -> str | None:
    """Une date du formulaire, 06/10/26 ou 06/10/2026, en AAAA-MM-JJ ; null si elle n'est pas une vraie date."""
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})", (texte or "").strip())
    if not m:
        return None
    annee = f"20{m[3]}" if len(m[3]) == 2 else m[3]
    iso = f"{annee}-{m[2].zfill(2)}-{m[1].zfill(2)}"
    try:
        return iso if Date.fromisoformat(iso).isoformat() == iso else None
    except ValueError:
        return None


def controler(note: NoteDeFrais, date: str, matricule: str | None = None) -> list[Controle]:
    """Les contrôles : date, identité, plafonds, somme des lignes. Une aide à la relecture."""
    controles: list[Controle] = []
    if not note.matricule or not re.fullmatch(r"K\d{4}", note.matricule):
        controles.append(("à relire", f"matricule illisible ou mal lu ({note.matricule or 'vide'})"))
    elif matricule and note.matricule != matricule:
        controles.append(("anomalie", f"la note est au matricule {note.matricule}, pas à celui du salarié connecté ({matricule})"))
    # « Paris » se cherche dans l'objet et dans les lignes d'hôtel ou de repas, pas dans un trajet (Nantes - Paris - Lyon)
    sejour = [l for l in note.lignes if re.search(r"h[oô]tel|nuit|repas|d[eé]jeuner|d[iî]ner", f"{l.nature or ''} {l.detail or ''}", re.I)]
    paris = bool(re.search(r"paris", f"{note.objet or ''} {' '.join(l.detail or '' for l in sejour)}", re.I))
    for i, l in enumerate(note.lignes):
        n = f"ligne {i + 1}"
        jour = lire_date(l.date)
        if not jour:
            controles.append(("à relire", f"{n} : date illisible ({l.date or 'vide'})"))
        elif jour > date:
            controles.append(("anomalie", f"{n} : date dans le futur ({jour})"))
        elif (Date.fromisoformat(date) - Date.fromisoformat(jour)).days > 30:
            controles.append(("anomalie", f"{n} : dépense du {jour}, plus de 30 jours avant le {date} : la note peut être refusée (POL-NF-01, article 3)"))
        if l.montant is None:
            controles.append(("à relire", f"{n} : montant illisible"))
            continue
        texte = f"{l.nature or ''} {l.detail or ''}".lower()
        plafond: float | None = None
        quoi = ""
        if re.search(r"h[oô]tel|nuit", texte):
            nuits = int(re.search(r"(\d+)\s*nuit", texte).group(1)) if re.search(r"(\d+)\s*nuit", texte) else 1
            plafond = (PLAFONDS["nuitParis"] if paris else PLAFONDS["nuitAilleurs"]) * nuits
            quoi = f"{nuits} nuit(s) d'hôtel{' à Paris' if paris else ''}"
        elif re.search(r"repas|d[eé]jeuner|d[iî]ner", texte) and re.search(r"client|invit", texte):
            convives = int(re.search(r"(\d+)\s*pers", texte).group(1)) if re.search(r"(\d+)\s*pers", texte) else 1
            plafond = (PLAFONDS["repasClientParis"] if paris else PLAFONDS["repasClientAilleurs"]) * convives
            quoi = f"repas avec un client, {convives} personne(s){' à Paris' if paris else ''}"
        elif re.search(r"repas|d[eé]jeuner|d[iî]ner", texte):
            plafond = PLAFONDS["repasSeul"]
            quoi = "repas seul"
        if plafond is not None and l.montant > plafond + 0.005:
            controles.append(("dépassement", f"{n} ({quoi}) : {euros(l.montant)} pour un plafond de {euros(plafond)}, {euros(l.montant - plafond)} resteraient à la charge du salarié (POL-NF-01, article 5)"))
    montants = [l.montant for l in note.lignes]
    if note.total is None:
        controles.append(("à relire", "total illisible"))
    elif all(m is not None for m in montants):
        somme = round(sum(m or 0 for m in montants), 2)
        if abs(somme - note.total) > 0.005:
            controles.append(("anomalie", f"la somme des lignes ({euros(somme)}) ne fait pas le total écrit ({euros(note.total)}) : un montant a pu être mal lu"))
    if not note.lignes:
        controles.append(("à relire", "aucune ligne de dépense lue"))
    return controles
