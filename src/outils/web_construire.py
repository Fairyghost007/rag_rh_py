# Construire l'interface web dans web/dist/, comme le course le fait avec Vite : ici l'interface est
# une application statique légère (index.html, app.js, styles.css), sans étape de compilation.
# Lancement : python -m src.outils.web_construire
from pathlib import Path
import shutil

destination = Path("web/dist")
destination.mkdir(parents=True, exist_ok=True)
for nom in ("index.html", "app.js", "styles.css"):
    shutil.copyfile(Path("web") / nom, destination / nom)
print(f"Interface construite dans {destination}/")
