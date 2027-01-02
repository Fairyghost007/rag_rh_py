# Le disjoncteur (circuit breaker) : après plusieurs échecs du fournisseur, on cesse de l'appeler pendant
# un délai de repos, puis on tente une reprise.
import re
import time


def du_fournisseur(erreur: object) -> bool:
    statut = getattr(erreur, "status", None) or getattr(erreur, "status_code", None)
    if statut in (402, 408, 429) or (statut is not None and statut >= 500):
        return True
    if statut == 400 and re.search(r"plafond|credit|quota|spending|billing", str(erreur), re.I):
        return True
    return statut is None  # erreur réseau


class Disjoncteur:
    def __init__(self, seuil: int = 5, repos_s: float = 30.0, maintenant=None):
        self.seuil = seuil
        self.repos_s = repos_s
        self.maintenant = maintenant or time.time
        self._echecs = 0
        self._ouvert_jusqua = 0.0
        self._essai_en_cours = False

    @property
    def etat(self) -> str:
        if self.maintenant() < self._ouvert_jusqua:
            return "ouvert"
        return "demi-ouvert" if self._essai_en_cours else "ferme"

    def appeler(self, fn):
        if self.etat == "ouvert":
            raise RuntimeError("Fournisseur temporairement écarté (disjoncteur ouvert)")
        demi_ouvert = self.etat == "demi-ouvert"
        if demi_ouvert:
            self._essai_en_cours = True
        try:
            resultat = fn()
            self._echecs, self._ouvert_jusqua = 0, 0
            return resultat
        except Exception as erreur:
            if du_fournisseur(erreur):
                self._echecs += 1
                if demi_ouvert or self._echecs >= self.seuil:
                    self._ouvert_jusqua = self.maintenant() + self.repos_s
            raise
        finally:
            self._essai_en_cours = False
