#!/usr/bin/env python3
"""Offres Anthropic (aucune API ne les expose).

Deux types : `promo` (periode a conditions speciales) et `reset` (remise a
zero offerte, a declencher avant une echeance). Elles sont affichees par le
dashboard, le widget et claude_wait.sh, sans changer le calcul des zones :
les % de l'API tiennent deja compte des promos.

Elles viennent de la liste publiee dans le depot (offres.csv, telechargee
une fois par jour par `actualiser`) et de la saisie manuelle (`ajouter`).

Dates en heure locale : "2026-12-25 08:59", ou "2026-12-25" (00:00).
"""
import argparse
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
PUBLISHED_URL = "https://raw.githubusercontent.com/xavinsky/monitoring-claude/master/offres.csv"
DATA_DIR = Path.home() / ".config/monitoring-claude"
MANUAL_FILE = DATA_DIR / "offres.csv"
PUBLISHED_FILE = DATA_DIR / "offres-publiees.csv"
HIDDEN_FILE = DATA_DIR / "offres-masquees.csv"
# Offres a afficher, lues par claude_wait.sh et le widget.
SHOWN_FILE = DATA_DIR / "offres-affichees.csv"
HEADER = "type,debut,fin,libelle"


def parse(text):
    """Offres valides d'un CSV. Le texte telecharge est affiche dans un
    terminal, une page et un widget : libelle borne, sans caracteres de
    controle ni chevrons."""
    offers = []
    for line in text.splitlines():
        parts = line.split(",", 3)
        if len(parts) < 4 or parts[0] not in ("promo", "reset"):
            continue
        try:
            datetime.fromisoformat(parts[1]), datetime.fromisoformat(parts[2])
        except ValueError:
            continue
        parts[3] = "".join(c for c in parts[3] if c.isprintable() and c not in "<>")[:120]
        offers.append(parts)
    return offers


def read(path):
    return parse(path.read_text()) if path.exists() else []


def save(path, offers):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([HEADER] + [",".join(o) for o in offers]) + "\n")


def ended(offer):
    return datetime.fromisoformat(offer[2]).astimezone() <= datetime.now().astimezone()


def shown_offers():
    """Offres publiees non masquees et saisies manuelles, non terminees."""
    hidden = read(HIDDEN_FILE)
    offers = [o for o in read(PUBLISHED_FILE) if o not in hidden] + read(MANUAL_FILE)
    return [o for o in offers if not ended(o)]


def write_shown():
    """Met a jour le fichier des offres affichees et en rend le contenu."""
    save(SHOWN_FILE, shown_offers())
    return SHOWN_FILE.read_text()


def refresh():
    """Telecharge la liste publiee. En cas d'echec, la derniere copie est
    gardee, ou a defaut celle du depot."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(PUBLISHED_URL, timeout=10) as response:
            text = response.read(65536).decode()
        if not text.startswith(HEADER):
            raise ValueError("contenu inattendu")
        save(PUBLISHED_FILE, parse(text))
    except (OSError, ValueError) as error:
        print(f"Liste publiee non telechargee : {error}", file=sys.stderr)
        if not PUBLISHED_FILE.exists():
            shutil.copyfile(REPO_DIR / "offres.csv", PUBLISHED_FILE)


def regenerate():
    subprocess.run([sys.executable, str(REPO_DIR / "bin" / "generate-page.py")], check=True)


def date(text):
    return datetime.fromisoformat(text).isoformat(timespec="minutes")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    add = sub.add_parser("ajouter", help="enregistre une offre")
    add.add_argument("type", choices=["promo", "reset"])
    add.add_argument("libelle")
    add.add_argument("--debut", type=date, help="defaut : maintenant")
    add.add_argument("--fin", type=date, required=True)
    sub.add_parser("liste", help="affiche les offres numerotees")
    sub.add_parser("actualiser", help="telecharge la liste publiee")
    remove = sub.add_parser("retirer", help="retire une offre (reset utilise...)")
    remove.add_argument("numero", type=int)
    args = parser.parse_args()

    if args.command == "ajouter":
        start = args.debut or datetime.now().isoformat(timespec="minutes")
        if datetime.fromisoformat(args.fin) <= datetime.fromisoformat(start):
            parser.error("--fin doit etre apres le debut")
        save(MANUAL_FILE, read(MANUAL_FILE) + [[args.type, start, args.fin, " ".join(args.libelle.split())]])
    elif args.command == "retirer":
        offers = shown_offers()
        if not 1 <= args.numero <= len(offers):
            parser.error("numero inconnu (voir : liste)")
        offer = offers[args.numero - 1]
        manual = read(MANUAL_FILE)
        if offer in manual:
            manual.remove(offer)
            save(MANUAL_FILE, manual)
        else:
            save(HIDDEN_FILE, read(HIDDEN_FILE) + [offer])
    elif args.command == "actualiser":
        refresh()
    if args.command != "liste":
        regenerate()
    for i, (kind, start, end, label) in enumerate(shown_offers(), 1):
        print(f"{i}. {kind:5s} {start.replace('T', ' ')} -> {end.replace('T', ' ')}  {label}")


if __name__ == "__main__":
    main()
