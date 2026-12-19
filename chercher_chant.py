#!/usr/bin/env python3
"""Récupère les paroles d'un chant sur chantsdemesse.fr et les enregistre en .txt.

Exemples :
    python3 chercher_chant.py "Allez dire à tous les hommes"
    python3 chercher_chant.py "toi qui viens" --dossier chants_avent

Le fichier produit suit le format attendu par paroles.lua. Les paroles restent
la propriété de leurs auteurs et éditeurs : usage ponctuel, chant par chant.
"""
import argparse
import difflib
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

SITE = "https://chantsdemesse.fr"
RACINE = Path(__file__).resolve().parent
DEFAUT = "chants_divers"


def telecharger(chemin):
    # curl plutôt qu'urllib : sur macOS, Python n'a pas toujours les certificats SSL
    commande = ["curl", "--fail", "--silent", "--show-error", "--location", "--max-time", "30",
                "--user-agent", "feuille-de-chants/1.0", SITE + chemin]
    resultat = subprocess.run(commande, capture_output=True)
    if resultat.returncode != 0:
        sys.exit(f"Impossible de joindre {SITE}{chemin} : {resultat.stderr.decode().strip()}")
    return resultat.stdout.decode("utf-8")


def normaliser(texte):
    """« Réjouis-toi_Jérusalem » -> « rejouis-toi-jerusalem »."""
    texte = unicodedata.normalize("NFKD", texte.lower().replace("œ", "oe"))
    texte = "".join(c for c in texte if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", texte).strip("-")


def deja_present(slug):
    """Cherche dans les dossiers de chants un fichier au nom (presque) identique."""
    for fichier in sorted(RACINE.glob("chants*/*.txt")):
        if difflib.SequenceMatcher(None, normaliser(fichier.stem), slug).ratio() >= 0.95:
            return fichier
    return None


def choisir(titre, slugs):
    cherche = normaliser(titre)
    if cherche in slugs:
        return cherche
    mots = cherche.split("-")
    candidats = [s for s in slugs if all(m in s for m in mots)]
    if not candidats:
        candidats = difflib.get_close_matches(cherche, slugs, n=8, cutoff=0.6)
    if not candidats:
        print(f"Aucun chant trouvé pour « {titre} ».")
        return None
    print(f"Chants proches de « {titre} » :")
    for i, slug in enumerate(candidats[:15], 1):
        print(f"  {i:2}. {slug.replace('-', ' ')}")
    if len(candidats) > 15:
        print(f"  … et {len(candidats) - 15} autres : précise le titre.")
    if not sys.stdin.isatty():
        return None
    reponse = input("Numéro (Entrée pour abandonner) : ").strip()
    if reponse.isdigit() and 1 <= int(reponse) <= min(len(candidats), 15):
        return candidats[int(reponse) - 1]
    return None


def choisir_dossier():
    """Propose les dossiers « chants* » présents au moment du lancement."""
    if not sys.stdin.isatty():
        return DEFAUT
    dossiers = sorted({d.name for d in RACINE.glob("chants*") if d.is_dir()} | {DEFAUT})
    print("\nOù enregistrer les paroles ?")
    for i, nom in enumerate(dossiers, 1):
        print(f"  {i:2}. {nom}")
    while True:
        reponse = input(f"Numéro (Entrée pour {DEFAUT}) : ").strip()
        if not reponse:
            return DEFAUT
        if reponse.isdecimal() and 1 <= int(reponse) <= len(dossiers):
            return dossiers[int(reponse) - 1]
        print("Numéro non reconnu.")


def echapper(ligne):
    """Neutralise les caractères spéciaux de LaTeX et soigne les apostrophes."""
    ligne = ligne.replace("\\", "").replace("'", "’")
    return re.sub(r"([&%#$_{}])", r"\\\1", ligne).replace("^", "").replace("~", " ")


def extraire(page):
    """Renvoie (titre, auteur, paroles) à partir de la version Markdown d'une fiche."""
    trouve = re.search(r"^# (.+?)\n(.*?)(?=^## |\Z)", page, re.M | re.S)
    if not trouve:
        sys.exit("La page n'a pas la forme attendue : le site a peut-être changé.")
    titre, corps = trouve.group(1).strip(), trouve.group(2)
    corps = re.sub(r"\\([^\w\s])", r"\1", corps)  # échappements Markdown
    # Un « Refrain » ou « R. » au milieu d'un bloc ouvre un nouveau bloc
    corps = re.sub(r"\n(?=(?:\*\*)?(?:Refrain\b|R\s*[./]))", "\n\n", corps)
    # Idem quand le couplet « 1. » est collé à la fin du refrain
    corps = re.sub(r"[ \t]+(?=1\.\s+[A-ZÀ-Ü])", "\n\n", corps)
    blocs = [b.strip() for b in re.split(r"\n\s*\n", corps) if b.strip()]

    # L'auteur, quand il est indiqué, occupe seul la première ligne sous le titre
    auteur = ""
    if len(blocs) > 1 and "\n" not in blocs[0] and not re.match(r"\*\*|\d|R\b|Refrain", blocs[0]):
        auteur = blocs.pop(0)

    sortie = []
    for bloc in blocs:
        refrain = bloc.startswith("**") and bloc.endswith("**")
        lignes = [l.replace("**", "").strip() for l in bloc.split("\n")]
        marque = re.match(r"(?:(?i:refrain)(?:\s*\d+)?|R\s*[./:])\s*[.:/\-–]*\s*", lignes[0])
        if marque:
            refrain, lignes[0] = True, lignes[0][marque.end():]
        lignes[0] = re.sub(r"^(?:(?i:couplet)\s*)?\d+\s*(?:[.)\-–:/]\s*|$)", "", lignes[0])
        lignes = [echapper(l) for l in lignes if l]
        if lignes:
            sortie.append("\n".join((["R."] if refrain else []) + lignes))
    if not sortie:
        sys.exit("Aucune parole trouvée sur cette fiche.")
    return titre, auteur, "\n\n".join(sortie) + "\n"


def main():
    analyseur = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analyseur.add_argument("titre", help="titre (ou début du titre) du chant")
    analyseur.add_argument("--dossier", help="dossier de destination, au nom commençant par « chants » "
                                "(sinon la liste est proposée)")
    analyseur.add_argument("--forcer", action="store_true",
                           help="télécharge même si le chant semble déjà présent")
    options = analyseur.parse_args()

    # Évite tout appel réseau si le titre exact est déjà enregistré
    existant = deja_present(normaliser(options.titre))
    if existant and not options.forcer:
        print(f"Déjà présent : {existant.relative_to(RACINE)}")
        return

    slugs = re.findall(rf"<loc>{SITE}/chants/([^<]+)</loc>", telecharger("/sitemap.xml"))
    slug = choisir(options.titre, slugs)
    if not slug:
        sys.exit(1)
    existant = deja_present(slug)
    if existant and not options.forcer:
        print(f"Déjà présent : {existant.relative_to(RACINE)}")
        return

    titre, auteur, paroles = extraire(telecharger(f"/chants/{slug}.md"))
    nom = re.sub(r'[\\/:*?"<>|#%{}$&~^.]', "", titre).strip().replace(" ", "_")
    dossier = options.dossier or choisir_dossier()
    destination = RACINE / dossier / f"{nom}.txt"
    if destination.exists() and not options.forcer:
        print(f"Déjà présent : {destination.relative_to(RACINE)}")
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(paroles, encoding="utf-8")

    print(f"\n{titre}" + (f" ({auteur})" if auteur else ""))
    print("-" * 40)
    print(paroles, end="")
    print("-" * 40)
    print(f"Enregistré : {destination.relative_to(RACINE)}  (à relire avant impression)")


if __name__ == "__main__":
    main()
