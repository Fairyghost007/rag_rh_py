# Tests du serveur MCP de Rhéa : découverte des outils, appel, arguments invalides, et refus d'exposer une action.
import asyncio
import json
import subprocess
import sys
import unittest

import mcp.types as types

from src.agent.chercher import chercher_documents
from src.agent.outil import definir_outil
from src.mcp.serveur import creer_serveur_mcp

faq = {"id": "FAQ-RH#2", "document": "FAQ-RH", "titres": ["FAQ RH de Kalyo", "Télétravail"], "texte": "Jusqu'à trois jours par semaine.", "score": 0.888}
appels = []


def chercher(requete, date, profil):
    appels.append(requete)
    return [faq]


class TestMcp(unittest.TestCase):
    def test_tools_list_donne_le_schema_et_les_annotations(self):
        serveur = creer_serveur_mcp([chercher_documents(chercher)], lambda: {"date": "2026-10-13", "profil": "salarie"})
        resultat = asyncio.run(serveur._request_handlers["tools/list"].handler(None, None))
        self.assertEqual([t.name for t in resultat.tools], ["chercher_documents"])
        self.assertEqual(resultat.tools[0].input_schema["required"], ["requete"])
        self.assertTrue(resultat.tools[0].annotations.read_only_hint)
        self.assertFalse(resultat.tools[0].annotations.open_world_hint)

    def test_tools_call_execute_l_outil_et_refuse_des_arguments_invalides(self):
        serveur = creer_serveur_mcp([chercher_documents(chercher)], lambda: {"date": "2026-10-13", "profil": "salarie"})
        bon = asyncio.run(
            serveur._request_handlers["tools/call"].handler(
                None, types.CallToolRequestParams(name="chercher_documents", arguments={"requete": "télétravail"})
            )
        )
        self.assertIn('<passage source="FAQ-RH#2"', bon.content[0].text)
        mauvais = asyncio.run(
            serveur._request_handlers["tools/call"].handler(
                None, types.CallToolRequestParams(name="chercher_documents", arguments={"requete": 42})
            )
        )
        self.assertTrue(mauvais.is_error)
        self.assertEqual(appels, ["télétravail"])  # pas relancé

    def test_un_outil_qui_agit_ne_s_expose_pas(self):
        action = definir_outil("envoyer", "", object, lambda a, c: None, aConfirmer=lambda a: "envoyer")
        with self.assertRaisesRegex(ValueError, "agit"):
            creer_serveur_mcp([action], lambda: {"date": "2026-10-13", "profil": "salarie"})

    def test_protoce_stdio_initialize_et_tools_list(self):
        p = subprocess.Popen(
            [sys.executable, "-m", "src.outils.serveur_mcp"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            p.stdin.write(json.dumps({
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}},
            }) + "\n")
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}) + "\n")
            p.stdin.flush()
            reponses = {}
            for _ in range(2):
                reponse = json.loads(p.stdout.readline())
                reponses[reponse.get("id")] = reponse
            self.assertIn("result", reponses.get(1, {}), reponses)
            self.assertIn("result", reponses.get(2, {}), reponses)
            self.assertEqual(
                [t["name"] for t in reponses[2]["result"]["tools"]],
                ["chercher_documents", "calculer_indemnite_km"],
            )
        finally:
            p.stdin.close()
            p.terminate()
            p.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
