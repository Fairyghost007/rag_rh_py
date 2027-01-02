# Limiter le nombre de questions traitées en même temps et la taille de la file d'attente.
import threading


class Limiteur:
    def __init__(self, simultanees: int, en_attente: int):
        self.simultanees = simultanees
        self.en_attente_max = en_attente
        self._en_cours = 0
        self._file_len = 0
        self._verrou = threading.Lock()
        self._condition = threading.Condition(self._verrou)

    @property
    def occupation(self) -> dict:
        with self._verrou:
            return {"enCours": self._en_cours, "enAttente": self._file_len,
                    "simultanees": self.simultanees, "enAttenteMax": self.en_attente_max}

    def entrer(self):
        """Retourne une fonction de sortie, ou lève RuntimeError si la file est pleine."""
        with self._condition:
            if self._en_cours < self.simultanees:
                self._en_cours += 1
                return self.sortie
            if self._file_len >= self.en_attente_max:
                raise RuntimeError("Trop de questions en attente")
            self._file_len += 1
            try:
                self._condition.wait()
                self._file_len -= 1
                self._en_cours += 1
            except Exception:
                self._file_len -= 1
                raise
            return self.sortie

    def sortie(self):
        with self._condition:
            self._en_cours -= 1
            self._condition.notify()
