#!/usr/bin/env python3
"""Récupère sur l'API de l'AELF le psaume, le verset de l'Alléluia et le saint/la fête du jour,
puis écrit lectures.tex, inclus par messe_vertical.tex.

Usage :
    python3 aelf.py                 # date lue dans \\dateiso de messe_vertical.tex
    python3 aelf.py 2026-12-13      # date explicite
    python3 aelf.py --messe "Messe de la nuit"   # si plusieurs messes ce jour-là (Noël…)

Hors connexion, le script garde le lectures.tex existant et le signale (code de sortie 0).
"""
import argparse
import datetime
import html
import json
import re
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent
TEX = RACINE / "messe_vertical.tex"
SORTIE = RACINE / "lectures.tex"
API = "https://api.aelf.org/v1"
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]


def api(chemin):
    # curl plutôt qu'urllib : sur macOS, Python n'a pas toujours les certificats SSL
    r = subprocess.run(["curl", "--fail", "--silent", "--show-error", "--location", "--max-time", "20",
                        "--user-agent", "feuille-de-chants/1.0", f"{API}/{chemin}"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode().strip() or f"curl a échoué ({r.returncode})")
    return json.loads(r.stdout.decode("utf-8"))


# ------------------------- mise en forme LaTeX -------------------------
def echapper(t):
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("#", r"\#"),
                 ("_", r"\_"), ("$", r"\$")):
        t = t.replace(a, b)
    t = t.replace("'", "’")
    t = re.sub(r"[ \u00a0\u202f]+([!?:;»])", r"~\1", t)      # espace insécable avant la ponctuation haute
    t = re.sub(r"(«)[ \u00a0\u202f]+", r"\1~", t)
    return t.strip()


def ordinal(n, feminin):
    if n == 1:
        return "première" if feminin else "premier"
    u = ["", "", "deux", "trois", "quatr", "cinqu", "six", "sept", "huit", "neuf", "dix", "onz", "douz",
         "treiz", "quatorz", "quinz", "seiz", "dix-sept", "dix-huit", "dix-neuf"]
    d = {20: "vingt", 30: "trente"}
    if n < 20:
        base = u[n]
    elif n % 10 == 0:
        base = d[n]
    elif n % 10 == 1:
        return f"{d[n - 1]} et unième"
    else:
        base = f"{d[n // 10 * 10]}-{u[n % 10]}"
    if base.endswith("e") and base not in ("onz",):
        base = base[:-1]
    return base + "ième"


def joli_jour(nom):
    """« 3ème Dimanche de l'Avent, de Gaudete (semaine III du Psautier) » -> « Troisième dimanche de l'Avent, de Gaudete »."""
    nom = re.sub(r"\s*\(semaine [IV]+ du Psautier\)", "", nom).strip()
    nom = re.sub(r"\b(\d+)(?:ème|ère|er|e)\s+(Semaine|Dimanche)",
                 lambda m: f"{ordinal(int(m[1]), m[2] == 'Semaine').capitalize()} {m[2].lower()}", nom)
    return nom[:1].upper() + nom[1:]


def lignes(fragment):
    """Fragment HTML -> liste de lignes [(gras, texte)] sans balises."""
    if not fragment:
        return []
    fragment = re.sub(r"<br\s*/?>", "\n", fragment)
    sortie = []
    for bloc in fragment.split("\n"):
        gras = bool(re.search(r"<strong>", bloc)) and not re.sub(r"<[^>]+>", "", re.sub(r"<strong>.*?</strong>", "", bloc)).strip()
        texte = html.unescape(re.sub(r"<[^>]+>", "", bloc)).replace("\u00a0", " ").strip()
        if texte:
            sortie.append((gras, texte))
    return sortie


def verset_alleluia(fragment):
    out, deja_verset = [], False
    for gras, texte in lignes(fragment):
        t = echapper(texte)
        if gras:
            out.append(r"\textbf{" + t + "}")
        else:
            out.append((r"\Vbar " if not deja_verset else "") + t)
            deja_verset = True
    return " \\\\\n    ".join(out)


# ------------------------- données du jour -------------------------
def entete(info):
    jour = joli_jour(info.get("semaine") or info.get("jour_liturgique_nom") or "")
    if info.get("semaine") is None:                    # solennité/fête : le jour liturgique porte le nom
        return joli_jour(info["jour_liturgique_nom"]), ""
    fete = (info.get("ligne2") or "").strip()
    degre = (info.get("ligne3") or "").strip()
    if not fete or fete.lower() == "de la férie":
        # dimanche : pas de saint propre, le jour liturgique suffit
        return (joli_jour(info["jour_liturgique_nom"]) if "dimanche" in info["jour_liturgique_nom"].lower() else jour), ""
    return jour, f"{fete} ({degre.lower()})" if degre else fete


def construire(date, messe):
    info = api(f"informations/{date}/france")["informations"]
    messes = api(f"messes/{date}/france")["messes"]
    if not messes:
        raise RuntimeError("l'AELF ne renvoie aucune messe pour ce jour")
    choix = next((m for m in messes if messe and messe.lower() in m["nom"].lower()), None)
    if choix is None:
        choix = next((m for m in messes if m["nom"].lower().startswith("messe du jour")), messes[0])
    if len(messes) > 1:
        print(f"Plusieurs messes ce jour-là : {[m['nom'] for m in messes]} → « {choix['nom']} » (option --messe).")

    psaume = next((l for l in choix["lectures"] if l["type"] in ("psaume", "cantique")), None)
    evangile = next((l for l in choix["lectures"] if l["type"] == "evangile"), None)

    semaine, fete = entete(info)
    d = datetime.date.fromisoformat(date)
    quantieme = r"1\textsuperscript{er}" if d.day == 1 else str(d.day)
    out = [
        "% Fichier généré par aelf.py (API AELF) : ne pas modifier à la main, il est réécrit à chaque compilation.",
        f"% Date : {date} — {info.get('ligne1', '')} / {info.get('ligne2', '')} {info.get('ligne3', '')}".rstrip(),
        rf"\renewcommand{{\datemesse}}{{{JOURS[d.weekday()].capitalize()} {quantieme} {MOIS[d.month - 1]} {d.year}}}",
        rf"\renewcommand{{\semaine}}{{{echapper(semaine)}}}",
        rf"\renewcommand{{\fetedujour}}{{{echapper(fete)}}}",
    ]
    if psaume:
        refrain = " ".join(t for _, t in lignes(psaume["refrain_psalmique"]))
        ref = psaume["ref"] or ""
        numero = re.sub(r"^Ps\s+", "", ref.split(",")[0].strip()) if psaume["type"] == "psaume" else ref.split(",")[0].strip()
        est_psaume = psaume["type"] == "psaume"
        out += [
            rf"\renewcommand{{\typepsaume}}{{{'PSAUME' if est_psaume else 'CANTIQUE'}}}",
            rf"\renewcommand{{\numeropsaume}}{{{echapper(numero)}}}",
            rf"\renewcommand{{\refrainpsaume}}{{{echapper(refrain)}}}",
        ]
    else:
        print("Attention : pas de psaume dans la messe du jour.", file=sys.stderr)
    if evangile and evangile.get("verset_evangile"):
        out.append(r"\renewcommand{\versetalleluia}{%" + "\n    " + verset_alleluia(evangile["verset_evangile"]) + "}")
    else:
        print("Attention : pas de verset d'Alléluia trouvé.", file=sys.stderr)
    return "\n".join(out) + "\n", info, choix["nom"]


def date_du_tex():
    m = re.search(r"\\newcommand\{\\dateiso\}\{(\d{4}-\d{2}-\d{2})\}", TEX.read_text(encoding="utf-8"))
    if not m:
        sys.exit("Impossible de lire \\dateiso dans messe_vertical.tex")
    return m[1]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("date", nargs="?", help="AAAA-MM-JJ (défaut : \\dateiso de messe_vertical.tex)")
    p.add_argument("--messe", help="fragment du nom de la messe (ex. « nuit », « aurore »)")
    a = p.parse_args()
    date = a.date or date_du_tex()
    try:
        contenu, info, nom = construire(date, a.messe)
    except Exception as e:  # réseau, API, date invalide…
        if SORTIE.exists():
            print(f"AELF injoignable ({e}) : lectures.tex existant conservé — vérifiez le psaume et l'Alléluia !",
                  file=sys.stderr)
            return
        sys.exit(f"AELF injoignable ({e}) et aucun lectures.tex de secours.")
    SORTIE.write_text(contenu, encoding="utf-8")
    print(f"AELF {date} ({nom}) : {info.get('ligne1')} — {info.get('ligne2') or ''} → lectures.tex")


if __name__ == "__main__":
    main()
