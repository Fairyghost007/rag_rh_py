# Le palier gratuit Groq limite à 10 requêtes/minute par modèle, et le réseau peut faillir : on réessaie quelques fois
# avant d'abandonner. Un quota journalier épuisé ne se résout pas par un nouvel essai.
import time


def avec_reprises(appel):
    import groq

    for essai in range(1, 9):
        try:
            return appel()
        except (groq.APIConnectionError, groq.RateLimitError, groq.APITimeoutError) as erreur:
            message = str(erreur)
            if essai == 8 or "requests per day" in message:
                raise
            delai = 1.5 * essai if isinstance(erreur, groq.RateLimitError) else min(10, 2 ** (essai - 1))
            time.sleep(delai)
