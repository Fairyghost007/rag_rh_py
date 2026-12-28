# Tests de l'extraction HTML et Markdown. Lancement : python -m unittest
from pathlib import Path
import re
import unittest

from src.ingestion.html import html_vers_markdown
from src.ingestion.markdown import separer_entete

PAGE = """<html><body>
<div class="bandeau-cookies">Nous utilisons des cookies. <button>Accepter</button></div>
<header><nav><a href="index.html">Accueil</a></nav></header>
<main><article><h1>Venir à vélo</h1><p>Le forfait est de <a href="transport.html">300 € par an</a>.</p></article>
<aside><h2>Liens utiles</h2></aside></main>
<footer>© 2026 Kalyo</footer></body></html>"""


class TestHtml(unittest.TestCase):
    def test_le_menu_le_bandeau_de_cookies_et_le_pied_de_page_disparaissent(self):
        self.assertEqual(html_vers_markdown(PAGE), "# Venir à vélo\n\nLe forfait est de 300 € par an.")

    def test_un_tableau_reste_un_tableau(self):
        markdown = html_vers_markdown(Path("corpus/intranet/qui-contacter.html").read_text(encoding="utf-8"))
        self.assertRegex(markdown, r"^# Qui contacter \?")
        self.assertRegex(markdown, r"\| Votre question \| Qui contacter \| Comment \|")
        self.assertNotRegex(markdown, r"cookies|Plan du site")

    def test_l_en_tete_yaml_est_separe_du_texte_markdown_meme_dans_un_fichier_venu_de_windows(self):
        entete, texte = separer_entete("\ufeff---\r\nid: FAQ-RH\r\n---\r\n\r\n# FAQ RH\r\n")
        self.assertEqual(entete, "id: FAQ-RH")
        self.assertEqual(texte, "# FAQ RH")
        self.assertEqual(separer_entete("# Sans en-tête")[0], "")


if __name__ == "__main__":
    unittest.main()
