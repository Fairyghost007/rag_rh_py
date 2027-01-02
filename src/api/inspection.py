# Les lectures d'inspection de l'interface (vues Sources, Boîte RH, Observations) : aucune ne calcule,
# elles lisent ce que Rhéa garde déjà, toujours avec les droits du salarié connecté.
import os

from src.config import config as configuration_chargee
from src.observabilite.observations import lire_observations
from src.recherche.droits import NIVEAUX, PROFILS
from src.rgpd.localisation import destinations
from src.sources.drive.synchroniser import ETAT_DRIVE, lien_du_fichier, lire_etat
from src.sources.gmail.api import ClientGmail


def _iso(valeur) -> str | None:
    return valeur.isoformat() if hasattr(valeur, "isoformat") else valeur


def lecteur_des_sources(base, fichiers: dict | None = None):
    fichiers = fichiers or {"drive": ETAT_DRIVE}

    def sources(profil: str) -> dict:
        drive = lire_etat(fichiers["drive"])
        tous = ([{
            "document": f"DRV-{id_.upper()}",
            "nom": f.get("name"),
            "acces": f.get("acces"),
            "refus": (drive.get("ecartes") or {}).get(id_),
            "modifie": f.get("modifie"),
            "lu": f.get("lu"),
            "version": f.get("version"),
            "lien": lien_du_fichier(id_, f.get("mimeType")),
        } for id_, f in (drive.get("fichiers") or {}).items()] if drive else [])
        # Un fichier écarté ne montre même pas son titre hors service RH : un titre peut révéler un document réservé
        visibles = sorted(
            (f for f in tous if (f["acces"] in NIVEAUX[profil] if f["acces"] else profil == "rh")),
            key=lambda f: f["modifie"] or "", reverse=True,
        )
        existe = base.query("SELECT to_regclass('taches')::text AS existe")
        taches = []
        if existe and existe[0]["existe"]:
            lignes = base.query(
                """SELECT nom,
                          max(fini_le) FILTER (WHERE statut = 'terminee') AS derniere,
                          min(cree_le) FILTER (WHERE statut = 'en_attente') AS prochaine,
                          count(*) FILTER (WHERE statut = 'echec' AND fini_le > now() - interval '24 hours')::int AS echecs,
                          (array_agg(erreur ORDER BY id DESC) FILTER (WHERE erreur IS NOT NULL))[1] AS erreur
                     FROM taches WHERE nom IN ('drive', 'gmail', 'reindexer') GROUP BY nom ORDER BY nom"""
            )
            taches = [{
                "nom": l["nom"], "derniere": _iso(l["derniere"]), "prochaine": _iso(l["prochaine"]),
                "echecs": int(l["echecs"]), "erreur": l["erreur"],
            } for l in lignes]
        brouillons = 0
        try:
            brouillons = sum(1 for f in ClientGmail().fils() if f.get("brouillon"))
        except Exception:
            pass
        return {
            "drive": ({
                "dossier": drive.get("dossier"),
                "repere": drive.get("jeton") is not None,
                "dernier": drive.get("dernier"),
                "fichiers": visibles,
                "refuses": ([{"document": f"DRV-{id_.upper()}", "refus": refus}
                             for id_, refus in (drive.get("ecartes") or {}).items()] if profil == "rh" else []),
                "ecartes": len(drive.get("ecartes") or {}),
            } if drive else None),
            "gmail": {"boite": "RH", "dernier": None},
            "brouillons": brouillons,
            "taches": taches,
        }

    return {
        "sources": sources,
        "brouillons": lambda: ClientGmail().fils(),
        "observations": lambda jours=30: lire_observations(base, jours),
        "configuration": lambda: {
            "modele": f"{configuration_chargee.LLM_PROVIDER} {configuration_chargee.LLM_MODEL}",
            "embeddings": f"{configuration_chargee.EMBEDDING_PROVIDER} {configuration_chargee.EMBEDDING_MODEL}",
            "inspection": os.environ.get("INSPECTION") != "non",
            "destinations": destinations(configuration_chargee),
            "profils": list(PROFILS),
        },
    }
