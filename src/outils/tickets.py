# Les tickets RH vus par l'ingestion : ce qu'on garde, ce qu'on écarte, les données personnelles qui restent
# Lancement : python -m src.outils.tickets [TK-2026-0038]
import json
import sys

from src.ingestion.tickets import charger_tickets, donnees_personnelles, texte_du_ticket

tickets = charger_tickets()
# Un ticket sans réponse n'apprend rien à Rhéa : on l'écarte
a_indexer = [t for t in tickets if t["statut"] == "clos" and t["reponse"]]
print(f"{len(tickets)} tickets : {len(a_indexer)} avec une réponse, {len(tickets) - len(a_indexer)} écartés\n")

# 1. Un ticket, brut puis tel qu'il sera indexé
identifiant = sys.argv[1] if len(sys.argv) > 1 else None
ticket = next((t for t in a_indexer if t["id"] == identifiant), a_indexer[0])
print(f"--- {ticket['id']}, brut\n{json.dumps(ticket, ensure_ascii=False, indent=2)}\n")
print(f"--- {ticket['id']}, indexé (titre : {ticket['sujet']})\n{texte_du_ticket(ticket)}\n")


# 2. Les données personnelles, dans le texte brut et dans le texte indexé
def compter(texte) -> dict[str, int]:
    nombres: dict[str, int] = {}
    for t in a_indexer:
        for donnee in donnees_personnelles(texte(t), t):
            nombres[donnee] = nombres.get(donnee, 0) + 1
    return nombres


avant = compter(lambda t: f"{t['sujet']} {t['message']} {t['reponse'] or ''}")
apres = compter(lambda t: f"{t['sujet']} {texte_du_ticket(t)}")
print("Tickets contenant des données personnelles   avant nettoyage   après")
for donnee, nombre in avant.items():
    print(f"  {donnee:<44} {nombre:>15} {apres.get(donnee, 0):>7}")
