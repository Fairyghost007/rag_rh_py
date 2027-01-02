# Synchroniser le dossier Drive de Kalyo dans le miroir corpus/drive/, que l'ingestion traite comme le reste
# du corpus. Le repère du journal est pris AVANT la liste complète pour ne rien manquer pendant le parcours.
import json
from pathlib import Path

from src.sources.drive.droits import acces_par_les_droits

MIRROIR = "corpus/drive"
ETAT_DRIVE = "donnees/drive.json"


def lire_etat(fichier: str = ETAT_DRIVE) -> dict | None:
    try:
        return json.loads(Path(fichier).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def ecrire_etat(etat: dict, fichier: str = ETAT_DRIVE) -> None:
    Path(fichier).parent.mkdir(parents=True, exist_ok=True)
    Path(fichier).write_text(json.dumps(etat, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ecrire_copie(fichier: dict, texte: str, acces: str, dossier: str) -> None:
    Path(MIRROIR).mkdir(parents=True, exist_ok=True)
    version = fichier.get("version") or fichier["modifiedTime"]
    entete = "\n".join([
        "---", f"id: DRV-{fichier['id'].upper()}", f"titre: {json.dumps(fichier['name'], ensure_ascii=False)}",
        "type: intranet", f"date_effet: {fichier['modifiedTime'][:10]}", f"acces: {acces}",
        "langue: fr", "site: [lyon, nantes]", f"source_drive: {fichier['id']}",
        f"version: {version}", f"dossier: {dossier}", "---", "",
    ])
    (Path(MIRROIR) / f"DRV-{fichier['id'].upper()}.md").write_text(f"{entete}{texte.strip()}\n", encoding="utf-8")


def _bilan_vide(jeton: str | None = None) -> dict:
    return {"ajoutes": [], "modifies": [], "retires": [], "ecartes": [], "jeton": jeton}


# Un lien qui ne donne aucun accès : Drive applique ses propres partages
def lien_du_fichier(id_: str, mime_type: str | None = None) -> str:
    return (f"https://docs.google.com/document/d/{id_}/edit" if mime_type == "application/vnd.google-apps.document"
            else f"https://drive.google.com/file/d/{id_}/view")


def synchroniser_tout(client, annuaire: dict, dossier: str, relire: bool = False) -> dict:
    precedent = lire_etat()
    etat = precedent if precedent and precedent["dossier"] == dossier else {
        "dossier": dossier, "jeton": None, "fichiers": {}, "ecartes": {}, "dernier": None,
    }
    etat["jeton"] = etat["jeton"] or client.jeton_de_depart()
    acces_du = acces_par_les_droits(client, annuaire)
    bilan = _bilan_vide(etat["jeton"])
    vus = set()
    Path(MIRROIR).mkdir(parents=True, exist_ok=True)
    for f in client.lister(dossier):
        vus.add(f["id"])
        acces = acces_du(f["id"])
        if not acces.get("niveau"):
            etat["ecartes"][f["id"]] = acces.get("refus", "refusé")
            bilan["ecartes"].append(f"{f['name']} : {acces.get('refus')}")
            continue
        etat["ecartes"].pop(f["id"], None)
        version = f.get("version") or f["modifiedTime"]
        avant = etat["fichiers"].get(f["id"])
        if avant and avant["version"] == version and avant["acces"] == acces["niveau"] and (not relire or (avant.get("modifie") and avant.get("lu"))):
            continue
        ecrire_copie(f, client.contenu(f["id"]), acces["niveau"], dossier)
        etat["fichiers"][f["id"]] = {
            "id": f["id"], "name": f["name"], "acces": acces["niveau"], "version": version,
            "modifiedTime": f["modifiedTime"], "dossier": dossier,
            "mimeType": f.get("mimeType"),
            "modifie": f["modifiedTime"],
            "lu": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        }
        (bilan["modifies"] if avant else bilan["ajoutes"]).append(f["name"])
    for id_, f in list(etat["fichiers"].items()):
        if id_ not in vus:
            (Path(MIRROIR) / f"DRV-{id_.upper()}.md").unlink(missing_ok=True)
            del etat["fichiers"][id_]
            bilan["retires"].append(f["name"])
    etat["dernier"] = {"type": "synchroniser", "date": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
                       "ajoutes": len(bilan["ajoutes"]), "modifies": len(bilan["modifies"]),
                       "retires": len(bilan["retires"]), "ecartes": len(bilan["ecartes"])}
    ecrire_etat(etat)
    return bilan


def suivre_changements(client, annuaire: dict, dossier: str) -> dict:
    etat = lire_etat()
    if not etat or etat["dossier"] != dossier or not etat["jeton"]:
        raise ValueError("Lancez d'abord python -m src.outils.drive synchroniser")
    acces_du = acces_par_les_droits(client, annuaire)
    changements, jeton = client.changements(etat["jeton"])
    bilan = _bilan_vide(jeton)
    for c in changements:
        id_ = c["fileId"]
        avant = etat["fichiers"].get(id_)
        if c.get("removed"):
            (Path(MIRROIR) / f"DRV-{id_.upper()}.md").unlink(missing_ok=True)
            etat["fichiers"].pop(id_, None)
            etat["ecartes"].pop(id_, None)
            if avant:
                bilan["retires"].append(avant["name"])
            continue
        acces = acces_du(id_)
        if not acces.get("niveau"):
            etat["ecartes"][id_] = acces.get("refus", "refusé")
            bilan["ecartes"].append(f"{(c.get('file') or {}).get('name', id_)} : {acces.get('refus')}")
            continue
        etat["ecartes"].pop(id_, None)
        f = c.get("file") or next((x for x in client.lister(dossier) if x["id"] == id_), None)
        if not f:
            continue
        version = f.get("version") or f["modifiedTime"]
        if avant and avant["version"] == version and avant["acces"] == acces["niveau"]:
            continue
        ecrire_copie(f, client.contenu(id_), acces["niveau"], dossier)
        etat["fichiers"][id_] = {
            "id": f["id"], "name": f["name"], "acces": acces["niveau"], "version": version,
            "modifiedTime": f["modifiedTime"], "dossier": dossier,
            "mimeType": f.get("mimeType"),
            "modifie": f["modifiedTime"],
            "lu": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        }
        (bilan["modifies"] if avant else bilan["ajoutes"]).append(f["name"])
    etat["jeton"] = jeton
    etat["dernier"] = {"type": "suivre", "date": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
                       "ajoutes": len(bilan["ajoutes"]), "modifies": len(bilan["modifies"]),
                       "retires": len(bilan["retires"]), "ecartes": len(bilan["ecartes"])}
    ecrire_etat(etat)
    return bilan
