# Poser une question à Rhéa : la recherche, le prompt augmenté, puis la réponse du LLM choisi dans .env
# Lancement : python -m src.outils.repondre ["votre question"] [--k 8] [--budget 1500] [--date 2026-01-15]
#             [--json] (une réponse structurée, validée par Pydantic) [--seuil 0.33] (le seuil d'abstention)
import argparse
import re
import sys
import time

from src.config import config
from src.db import BasePostgres, connecter
from src.embeddings.fournisseurs import nom_du_modele
from src.generation.abstention import MESSAGE_ABSTENTION, MODELE_DU_SEUIL, SEUIL, appuyee, hors_corpus
from src.generation.citations import ligne_de_source, numeros_des_sources, verifier_citations
from src.generation.generateur import Citation, Generation, creer_generateur
from src.generation.prompt import BUDGET_PASSAGES, PASSAGES_DEMANDES, assembler, estimer_tokens
from src.generation.structure import DemandeJson, repondre_en_json
from src.generation.systeme import lire_prompt_systeme
from src.llm import Usage
from src.recherche.passages import aujourdhui, trouver_passages

parser = argparse.ArgumentParser(description="Poser une question à Rhéa.")
parser.add_argument("question", nargs="?", default="Combien de jours de télétravail ai-je par semaine ?")
parser.add_argument("--k", type=int, default=PASSAGES_DEMANDES)
parser.add_argument("--budget", type=int, default=BUDGET_PASSAGES)
parser.add_argument("--date", default=aujourdhui())
parser.add_argument("--json", action="store_true", dest="en_json")
parser.add_argument("--seuil", type=float, default=SEUIL)
args = parser.parse_args()

question = args.question.strip()
if (
    not question
    or args.k < 1
    or args.budget < 1
    or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date)
    or not (0 <= args.seuil < 1)
):
    sys.exit("Attendu : une question, --k et --budget entiers positifs, --date au format AAAA-MM-JJ, --seuil entre 0 et 1")
if nom_du_modele() != MODELE_DU_SEUIL:
    print(
        f"Attention : le seuil d'abstention a été mesuré avec {MODELE_DU_SEUIL}, "
        f"pas avec {nom_du_modele()}. Relancez python -m src.outils.seuils",
        file=sys.stderr,
    )

generer = creer_generateur()
systeme = lire_prompt_systeme()
connexion = connecter()
base = BasePostgres(connexion)
try:
    resultats = trouver_passages(base, question, args.k, "salarie", args.date)
finally:
    connexion.close()
prompt = assembler(
    question, resultats, systeme=systeme.texte, budget=args.budget, mesure=estimer_tokens, date=args.date
)

# Avant le LLM : une question trop loin de tous les passages, ou sans aucun passage gardé, n'est pas envoyée
if hors_corpus(resultats, args.seuil) or not prompt.passages:
    raison = (
        f"le meilleur passage n'a qu'un score de {(resultats[0]['score'] if resultats else 0):.3f}, "
        f"sous le seuil de {args.seuil}"
        if hors_corpus(resultats, args.seuil)
        else "aucun passage ne tient dans le budget"
    )
    print(f"« {question} »\nRhéa s'abstient sans appeler le LLM : {raison}\n")
    print(MESSAGE_ABSTENTION)
    sys.exit(0)


def apercu(texte: str) -> str:
    ligne = re.sub(r"\s+", " ", texte)
    return f"{ligne[:90]}…" if len(ligne) > 90 else ligne


debut = time.perf_counter()
print(f"« {question} »")
if args.en_json:
    # En JSON : la réponse, ses sources et la confiance arrivent dans un objet validé par Pydantic
    resultat_json = repondre_en_json(
        lambda consigne: generer(prompt, DemandeJson(consigne)), len(prompt.passages)
    )
    reponse = resultat_json.reponse
    print(f"JSON valide {'du premier coup' if resultat_json.essais == 1 else 'au second essai'} :\n")
    print(reponse.model_dump_json(indent=2) + "\n")
    generation = Generation(
        reponse.reponse,
        resultat_json.usage,
        [Citation(s.passage, s.citation) for s in reponse.sources],
    )
else:
    generation = generer(prompt)

texte, usage = generation.texte, generation.usage
citations = generation.citations or []
duree = f"{time.perf_counter() - debut:.1f}".replace(".", ",")
print(
    f"Rhéa ({config.LLM_PROVIDER}, prompt v{systeme.version} {systeme.empreinte}, "
    f"{len(prompt.passages)} passages) en {duree} s :\n"
)
print(texte.strip())
cites = numeros_des_sources(texte, citations, prompt.passages)
# En JSON, chaque citation donne l'extrait qu'elle dit tirer du passage : on vérifie qu'il y figure
verifiees = verifier_citations(citations, prompt.passages)
print("\nSources citées :" + (" aucune" if not cites else ""))
for n in cites:
    print(f"  {ligne_de_source(n, prompt.passages[n - 1])}")
    siennes = [c for c in verifiees if c.numero == n]
    if not siennes:
        print("      (aucun extrait cité : seul le numéro est connu)")
    for c in siennes:
        print(f"      {'vérifiée   ' if c.trouvee else 'INTROUVABLE'} « {apercu(c.texte_cite)} »")
if verifiees:
    trouvees = sum(1 for c in verifiees if c.trouvee)
    print(f"Citations retrouvées dans leur passage : {trouvees} sur {len(verifiees)}")
# Après le LLM : une réponse qui ne s'appuie sur aucune source vérifiable est remplacée par le message d'abstention
if not appuyee(cites, verifiees):
    print(f"\nRéponse écartée, faute de source vérifiable. Rhéa répond à la place :\n{MESSAGE_ABSTENTION}")
print(
    f"\nTokens : {usage.entree} en entrée, dont {usage.en_cache} relus dans le cache ; {usage.sortie} en sortie"
)
