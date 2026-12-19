# Agent « Feuille de chants » : architecture et feuille de route

## 1. Objectif

À partir d'une liste de titres, produire un PDF de feuille de chants prêt à imprimer. L'agent cherche les paroles, les nettoie, te demande son avis quand il hésite, puis met en page.

## 2. Architecture

```
 Liste de titres (titres.txt)
          │
          ▼
 ┌──────────────────────────┐
 │  AGENT (boucle LLM)      │  ← modèle Claude + prompt système
 │  décide quel outil appeler│
 └──┬────────┬────────┬─────┘
    │        │        │
    ▼        ▼        ▼
 search_web  fetch_page  ask_user      ← outils de collecte
    │        │        │
    └────────┴────────┘
          │  paroles brutes
          ▼
   save_song(Song)  ──►  data/songs/*.json   ← sortie structurée validée (Pydantic)
          │
          ▼
   build_pdf()  ──►  Jinja2 (gabarit HTML) ──► WeasyPrint ──► feuille.pdf
```

Principe clé : **l'agent ne fait que la partie floue** (trouver, comparer, nettoyer, trancher). Tout ce qui est déterministe (validation, mise en page, PDF) reste du code classique, hors LLM. C'est plus fiable et moins cher.

### Structure du projet

```
Feuille de chants/
├── pyproject.toml
├── .env                  # ANTHROPIC_API_KEY (jamais commité)
├── titres.txt            # un titre par ligne
├── src/chants/
│   ├── models.py         # Song, Section (Pydantic)
│   ├── tools.py          # search_web, fetch_page, ask_user, save_song
│   ├── agent.py          # la boucle agentique
│   ├── render.py         # Jinja2 + WeasyPrint
│   ├── prompts.py        # prompt système
│   └── main.py           # point d'entrée CLI
├── templates/feuille.html.j2
├── data/songs/           # un JSON par chant
├── output/               # PDF générés
└── tests/
```

### Modèle de données (exemple)

```python
class Section(BaseModel):
    kind: Literal["couplet", "refrain", "pont"]
    lines: list[str]

class Song(BaseModel):
    title: str
    artist: str | None
    sections: list[Section]
    source_url: str
    confidence: Literal["haute", "moyenne", "faible"]
```

## 3. Feuille de route

Chaque phase a un **critère de réussite**. Ne passe pas à la suivante avant de l'avoir validé.

### Phase 0 : Mise en place (1 h)
- [ ] Installer Python 3.12+ et `uv` (gestionnaire de projets)
- [ ] Créer le projet (`uv init`), un dépôt git, un `.gitignore` qui exclut `.env`
- [ ] Créer une clé API sur console.anthropic.com et la mettre dans `.env`
- [ ] **Réussite** : un script qui envoie « bonjour » au modèle et affiche la réponse

### Phase 1 : Rendu sans IA (2-3 h)
Commence par la fin de la chaîne, avec des chants écrits à la main.
- [ ] Écrire `models.py` (Pydantic)
- [ ] Créer 3 fichiers JSON de chants à la main
- [ ] Écrire le gabarit Jinja2 et `render.py` (WeasyPrint)
- [ ] **Réussite** : `python -m chants.render` produit un PDF propre avec sommaire et numéros de page

### Phase 2 : Premier appel LLM structuré (2 h)
- [ ] Donner au modèle des paroles brutes copiées-collées et lui demander un `Song` en JSON (sortie structurée)
- [ ] Valider avec Pydantic, gérer l'erreur si le JSON est invalide
- [ ] **Réussite** : texte brut → `Song` valide, sur 5 exemples

### Phase 3 : Les outils (3-4 h)
- [ ] `search_web(query)` : soit l'outil de recherche web côté serveur d'Anthropic, soit une API (Tavily, Brave Search)
- [ ] `fetch_page(url)` : `httpx` + `trafilatura` pour extraire le texte utile
- [ ] `save_song(song)` : valide et écrit le JSON
- [ ] Tester chaque outil **seul**, sans le LLM
- [ ] **Réussite** : chaque outil marche en appel direct, avec des erreurs claires (timeout, 404)

### Phase 4 : La boucle agentique (4-6 h)
- [ ] Déclarer les outils au modèle (nom, description, schéma d'arguments)
- [ ] Boucle : appel du modèle → s'il demande un outil, l'exécuter → renvoyer le résultat → recommencer, jusqu'à la réponse finale
- [ ] Ajouter une **limite d'itérations** (ex. 15 tours max) et un **budget de tokens**
- [ ] Écrire le prompt système (rôle, règles : « ne jamais inventer de paroles », « citer la source », « si deux versions divergent, appelle `ask_user` »)
- [ ] **Réussite** : pour 1 titre, l'agent cherche, lit, sauvegarde un `Song` valide avec sa source

### Phase 5 : Humain dans la boucle (2 h)
- [ ] Outil `ask_user(question, options)` : affiche la question dans le terminal et renvoie la réponse
- [ ] Cas à gérer : plusieurs versions, paroles introuvables, chant ambigu (homonymes)
- [ ] **Réussite** : sur un titre ambigu, l'agent te pose la question au lieu de deviner

### Phase 6 : Assemblage complet (2 h)
- [ ] `main.py` : lit `titres.txt`, traite chaque titre, puis lance `build_pdf`
- [ ] Reprise sur erreur : ne pas retraiter les chants déjà sauvegardés
- [ ] Journal lisible (quoi, quand, coût)
- [ ] **Réussite** : 10 titres en entrée, un PDF en sortie, en une commande

### Phase 7 : Fiabilité (continu)
- [ ] Mini jeu de tests : 10 chants dont tu connais les paroles, à comparer au résultat
- [ ] Tests unitaires sur les outils et le rendu (`pytest`)
- [ ] Ajouter un second passage de vérification (un 2e appel qui relit et signale les incohérences)
- [ ] Suivre le coût par chant, puis tester un modèle plus petit pour les tâches simples

### Phase 8 : Extensions (au choix)
- Accords pour guitare
- Thèmes de soirée (gala, intégration, WEI)
- Détection des chants déjà utilisés les années précédentes
- Petite interface web (Streamlit) pour l'asso

## 4. Bibliothèques

| Besoin | Bibliothèque |
|---|---|
| Gestion du projet | `uv` |
| Appel au modèle | `anthropic` (SDK officiel) |
| Validation des données | `pydantic` |
| Requêtes HTTP | `httpx` |
| Extraction du texte d'une page | `trafilatura` (alternative : `beautifulsoup4`) |
| Recherche web | outil web search d'Anthropic, ou `tavily-python` |
| Gabarits | `jinja2` |
| PDF | `weasyprint` (HTML/CSS → PDF) ; alternative plus typographique : LaTeX avec `tectonic` |
| Variables d'environnement | `python-dotenv` |
| Terminal agréable | `rich`, `typer` |
| Tests | `pytest` |

## 5. Compétences à acquérir (par ordre d'urgence)

1. **Python de base** : fonctions, dictionnaires, classes, gestion d'erreurs, environnements virtuels
2. **JSON et schémas** : c'est le langage entre le LLM et ton code
3. **Appels d'API HTTP** : clés, erreurs, limites de débit
4. **Le tool use** : comment un modèle « appelle » une fonction (il demande, c'est ton code qui exécute)
5. **Prompt système** : être précis, donner des règles et des exemples
6. **HTML/CSS pour l'impression** : `@page`, sauts de page, colonnes, polices
7. **Évaluer un agent** : constituer un petit jeu de test et comparer les sorties
8. **Notions de coût** : tokens en entrée/sortie, et pourquoi limiter les itérations

## 6. Pièges à connaître

- **Hallucination de paroles** : le modèle peut « compléter » de mémoire. D'où la règle : toujours partir d'une source lue, et conserver l'URL.
- **Boucle infinie** : toujours mettre une limite de tours.
- **Droits d'auteur** : usage interne à l'asso, garde les sources, évite de diffuser largement.
- **Sites qui bloquent les robots** : prévoir une alternative ou un collage manuel.
- **Ne pas tout confier à l'agent** : tout ce qui peut être du code simple doit rester du code simple.

## 7. Ressources

- Documentation Anthropic : docs.claude.com (sections « Tool use » et « Structured outputs »)
- Article « Building effective agents » d'Anthropic
- Documentation WeasyPrint et Pydantic
