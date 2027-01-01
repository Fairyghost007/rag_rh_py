# Les secrets dans les documents. Un salarié colle une clé d'API dans un ticket, un intranet garde un mot de passe :
# indexé, le secret peut ressortir dans une réponse. On le cherche à l'ingestion, avant le découpage, et on le remplace
# par [secret retiré]. Un secret trouvé est réputé compromis, il faut le révoquer (le bilan d'ingestion le rappelle).
import regex

SECRETS: dict[str, regex.Pattern] = {
    "clé Anthropic": regex.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}"),
    "clé OpenAI": regex.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{32,}"),
    "clé AWS": regex.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "jeton GitHub": regex.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|ghs_\d+_[\w-]+\.[\w-]+\.[\w-]+)\b"),
    "jeton Slack": regex.compile(r"\b(?:xox[abeprs]|xapp|xwfp)-[A-Za-z0-9-]{10,}"),
    "clé privée": regex.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"),
    "jeton JWT": regex.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    "chaîne de connexion": regex.compile(r"\b[a-z][a-z0-9+.-]*://[^\s:/@[]*:(?!\d+[/?#])[^\s@]+@[^\s/]+", regex.I),
    "mot de passe": regex.compile(r"\b(?:mot de passe|mdp|password|passwd|pwd)\b[^:=\n]{0,30}[:=]\s*\S*\d\S*", regex.I),
}


def caviarder(texte: str) -> tuple[str, list[str]]:
    """Le texte caviardé et les noms des règles qui ont réagi, jamais le secret."""
    regles: list[str] = []
    resultat = texte
    for nom, motif in SECRETS.items():
        resultat = motif.sub(lambda _m, n=nom: (regles.append(n) if n not in regles else None, "[secret retiré]")[1], resultat)
    return resultat, regles


def pour_le_terminal(erreur: object) -> str:
    """Une erreur mise en forme comme dans un terminal, puis caviardée."""
    return caviarder(f"{erreur!r}\nCause : {getattr(erreur, '__cause__', None)!r}")[0]
