# Le vocabulaire de Kalyo : sigles, abréviations et synonymes. La recherche plein texte ne connaît que les mots écrits :
# « tt » ne trouve pas « télétravail », ni « mutuelle » « complémentaire santé ». On enrichit donc la requête
import re
import unicodedata

LEXIQUE = [
    ["télétravail", "tt"],
    ["congés payés", "cp"],
    ["réduction du temps de travail", "rtt"],
    ["note de frais", "ndf"],
    ["enfant malade", "ema"],
    ["événement familial", "evf"],
    ["congé sans solde", "css"],
    ["comité social et économique", "cse"],
    ["compte personnel de formation", "cpf"],
    ["reconnaissance de la qualité de travailleur handicapé", "rqth"],
    ["voiture de transport avec chauffeur", "vtc"],
    ["complémentaire santé", "mutuelle"],
    ["titres-restaurant", "tickets resto"],
    ["repas", "déjeuner", "dej"],
    ["ergonomique", "ergo"],
]


# Pour comparer sans tenir compte des majuscules ni des accents : « Télétravail » et « teletravail » s'écrivent pareil
def simplifier(texte: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn").lower()


# Une forme est présente si elle apparaît en mots entiers : « cp » est dans « des cp ? », pas dans « cpf »
def presente(forme: str, question: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(simplifier(forme))}(?!\w)", question) is not None


# La question, suivie des formes équivalentes à celles qu'elle contient : « tt c'est combien ? » devient
# « tt c'est combien ? (télétravail) ». Une question sans terme du lexique reste telle quelle
def enrichir(question: str, lexique: list[list[str]] = LEXIQUE) -> str:
    q = simplifier(question)
    ajouts = [
        forme
        for groupe in lexique
        if any(presente(f, q) for f in groupe)
        for forme in groupe
        if not presente(forme, q)
    ]
    return f"{question} ({', '.join(ajouts)})" if ajouts else question
