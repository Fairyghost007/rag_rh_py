# Rhéa comme serveur MCP : ses outils de lecture, offerts à n'importe quel client MCP (Claude Code, Claude Desktop,
# l'inspecteur MCP). Le client et son LLM décident quand les appeler ; notre code les exécute, comme dans la boucle de
# l'agent. Les mêmes définitions (nom, description, schéma Pydantic) servent aux deux
import sys

import mcp.types as types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from src.agent.outil import Outil


def creer_serveur_mcp(outils: list[Outil], contexte: callable) -> Server:
    for outil in outils:
        # Un outil qui agit demande l'accord du salarié : ce serveur ne sait pas qui est au bout
        if outil.aConfirmer is not None:
            raise ValueError(f"{outil.nom} agit : il ne s'expose pas par ce serveur")
    par_nom = {o.nom: o for o in outils}

    async def lister(_ctx, _params):
        return types.ListToolsResult(
            tools=[
                types.Tool(
                    name=o.nom,
                    description=o.description,
                    inputSchema=o.schema_json(),
                    annotations=types.ToolAnnotations(readOnlyHint=True, openWorldHint=False),
                )
                for o in outils
            ]
        )

    async def appeler(_ctx, params):
        outil = par_nom.get(params.name)
        if outil is None:
            return types.CallToolResult(content=[types.TextContent(text=f"Outil inconnu : {params.name}")], isError=True)
        arguments = params.arguments or {}
        try:
            valides = outil.valider(arguments)
            resultat = outil.executer(valides, contexte())
            return types.CallToolResult(content=[types.TextContent(text=resultat.texte)])
        except Exception as erreur:
            # Le détail va dans le journal du client (sortie d'erreur), pas dans la réponse que lira son LLM
            print(f"Échec de {outil.nom} : {erreur}", file=sys.stderr)
            return types.CallToolResult(content=[types.TextContent(text="L'outil a échoué. Réessayez plus tard.")], isError=True)

    return Server("rhea", version="1.0.0", on_list_tools=lister, on_call_tool=appeler)


async def servir_stdio(serveur: Server) -> None:
    async with stdio_server() as (lecture, ecriture):
        await serveur.run(lecture, ecriture, serveur.create_initialization_options())
