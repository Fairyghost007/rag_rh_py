# Rhéa, assistant RH de Kalyo — RAG en Python

Port Python du projet fil rouge : Groq pour la génération, Jina pour les embeddings, PostgreSQL + pgvector pour la base vectorielle.

## Base de données

PostgreSQL + pgvector sur le port **5436** (celui du projet TypeScript est sur 5433 : les deux peuvent tourner en même temps).

```sh
docker compose up -d --wait   # démarre la base
docker compose down           # l'arrête (les données restent dans le volume)
```

## Commandes

```sh
python -m src.outils.verifier_config                                 # vérifie clés, modèles et base
python premier_rag.py "Combien de jours de télétravail ai-je par semaine ?"
python -m src.outils.essai_pgvector                                  # premier essai de pgvector
python -m src.outils.inventaire_corpus                               # inventaire de corpus/
python -m src.outils.essai_similarite                                # produit scalaire, cosinus, distance
python -m src.outils.essai_embeddings ["question"]                   # embeddings, dimension, requête/document
python -m src.outils.essai_multilingue [fournisseur:modèle ...]      # ex. jina:jina-embeddings-v3
python -m src.outils.chercher "votre question" [--k 5] [--min 0.8] [--mesure]
python -m src.outils.paires                                          # paires de phrases proches
python -m src.outils.carte_des_sens                                  # écrit carte-des-sens.svg
python -m src.outils.extraire [fichier]                              # texte Markdown extrait d'un fichier du corpus
python -m src.outils.pdf_brut [fichier] [page]                       # texte brut puis lignes reconstruites d'un PDF
python -m src.outils.tickets [id]                                    # tickets : brut, indexé, données personnelles
python -m src.outils.documents [id]                                  # tout le corpus au format commun
python -m src.outils.metadonnees [id]                                # métadonnées de tout le corpus
python -m src.outils.ingest                                          # écrit donnees/documents.jsonl et le journal
python -m src.outils.decouper [POL-NF-01] [--strategie fixe|semantique] [--taille 300] [--chevauchement 0] [--unite caracteres]
python -m src.outils.contextualiser [POL-NF-01]                      # contextualise les chunks avec Groq
python -m src.outils.comparer ["votre question"]                     # compare trois stratégies de découpage
python -m src.outils.indexer [--reconstruire] [--halfvec] [--lot 100] # indexe les chunks dans PostgreSQL
python -m src.outils.rechercher ["votre question"] [--k 5] [--site lyon] [--type politique] [--langue fr] [--date AAAA-MM-JJ] [--plan] [--index]
python -m src.outils.mesurer_index [--lignes 20000]                  # rappel HNSW / IVFFlat (après indexer)
python -m src.outils.enregistrer_exemples                            # régénère test/exemples/recherche.json
python -m src.outils.afficher_prompt ["votre question"] [--k 8] [--budget 1500] [--date AAAA-MM-JJ]
python -m src.outils.repondre ["votre question"] [--json] [--seuil 0.33] [--date AAAA-MM-JJ]
python -m src.outils.seuils                                          # mesure le seuil d'abstention
python -m src.outils.lancer_serveur                                  # chat sur http://localhost:3000, POST /ask en SSE
python -m src.outils.verifier_jeu                                    # vérifie eval/jeu.json contre la base
python -m src.outils.evaluer_recherche [--k 8] [--sans-llm] [--mode hybride] [--traces eval/traces/hybride.json] [--minimums eval/minimums.json]
python -m src.outils.diagnostiquer eval/traces/hybride.json [--comparer eval/traces/autre.json]
python -m src.outils.analyser_contexte [--voisins] [--k 8] [--budget 1500]
python -m src.outils.evaluer [--nom AAAA-MM-JJ] [--ligne-de-base]    # évaluation complète (réponses, juge, bilan)
# JUGE_MODEL=openai/gpt-oss-20b (dans .env) : modèle du juge, distinct de LLM_MODEL si le palier gratuit Groq
# limite les appels par modèle. Les verdicts sont sauvés au fil de l'eau : relancer reprend là où ça s'est arrêté.
python -m src.outils.evaluer_abstention                              # tableau d'abstention
python -m src.outils.calibrer_juge                                   # juge vs étiquettes de référence
python -m src.outils.analyser_erreurs --dossier eval/resultats/AAAA-MM-JJ
python -m src.outils.generer_questions [--nombre 8]                  # candidates à relire
python -m src.outils.charger_donnees_rh                              # charge les salariés et soldes fictifs
python -m src.outils.exporter_textes                                 # écrit donnees/textes/<id>.md
python -m src.outils.agent ["votre question"] [--matricule K0101] [--recherche office|libre|secours] [--sources fichiers]
python -m src.outils.evaluer_agent [--tours 5] [--traces eval/traces/agent.json]
python -m src.outils.juger_agent [--traces eval/traces/agent.json]   # juge les réponses de l'agent
python -m src.outils.serveur_mcp                                     # serveur MCP sur stdio
python -m src.outils.langchain ["votre question"] [--recherche rhea] # LangChain Python + Groq
LLM_MODEL=qwen/qwen3.8-27b python -m src.outils.mastra ["votre question"]  # LangGraph (stand-in Mastra)
python -m src.outils.evaluer_systeme --systeme maison|langchain|file-search
python -m src.outils.comparer_systemes eval/traces/maison.json eval/traces/langchain.json
python -m src.outils.store_creer                                     # Gemini File Search (GEMINI_API_KEY requis)
python -m src.outils.store_chercher ["votre question"]
python -m src.outils.store_repondre ["votre question"]
python -m src.outils.store_supprimer
python -m src.outils.scans [--forcer]                                # OCR Tesseract de corpus/scans/*.jpg → .md à relire
python -m src.outils.note_de_frais corpus/formulaires/NDF-03-K0101-2026-10.jpg [--matricule K0101]
python -m src.outils.organigramme ["prénom nom"] [--matricule K0042] [--verifier]
python -m src.outils.sql "question" --matricule K0006               # text-to-SQL sécurisé (ou --requete "SELECT …")
python -m src.outils.evaluer_c12                                    # évalue l'agent sur eval/jeu-c12.json
python -m unittest                                                   # tests
```

`donnees/documents.jsonl`, `donnees/chunks.jsonl` et `donnees/ingestion.log` sont générés et ne sont pas versionnés.
Les tests de recherche utilisent un schéma à part (`essai_recherche`) dans la base PostgreSQL du projet : démarrez-la (`docker compose up -d --wait`) avant `python -m unittest`, sinon ces tests sont ignorés.
