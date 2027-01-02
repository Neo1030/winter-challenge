#!/usr/bin/env python3
"""Supprime l'inscription d'un joueur à UN tournoi SGT, puis le réinscrit (même tour, même handicap ; 0 au Short Game).

Sert à repartir d'une inscription vierge (par exemple une carte de test). Ne touche ni au compte, ni aux tours, ni aux
autres tournois, ni à config/joueurs.csv. Montre avant et après ce que SGT renvoie (inscription et carte).

Usage :
  python3 scripts/reinscrire_joueur.py --pseudo NeoGolfer --tournoi "Short Game Janvier 2027" --simuler
  python3 scripts/reinscrire_joueur.py --pseudo NeoGolfer --tournoi "Short Game Janvier 2027"

Code de sortie : 0 fait (ou simulé) ; 2 joueur ou tournoi introuvable, ou ambigu ; 1 erreur SGT.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from winter_challenge.inscription import CATEGORY_TOURS, SHORT_GAME_TOUR, _rows  # noqa: E402
from winter_challenge.sgt_api import SgtApiError, SgtClient, load_env  # noqa: E402

TOURS = (*CATEGORY_TOURS.values(), SHORT_GAME_TOUR)


def find(client: SgtClient, pseudo: str, tournoi: str):
    """(tour, tournoi, user_id) : le tournoi dont le nom est exactement celui donné (casse ignorée), où le joueur est membre du tour."""
    found = []
    for tour in TOURS:
        members = {m["user_name"].lower(): m["user_id"] for m in _rows(client.tour_members(tour))}
        for t in _rows(client.tournaments(tour)):
            if t["name"].strip().lower() == tournoi.strip().lower() and pseudo.lower() in members:
                found.append((tour, t, members[pseudo.lower()]))
    return found


def state(client: SgtClient, tournament_id: int, user_id: int, pseudo: str):
    reg = next((r for r in _rows(client.registrations(tournament_id)) if r.get("user_id") == user_id), None)
    cards = [c for c in _rows(client.scorecards(tournament_id)) if str(c.get("player_name", "")).lower() == pseudo.lower()]
    return reg, cards


def show(label: str, reg, cards) -> None:
    if reg is None:
        print(f"  {label} : pas inscrit")
    else:
        print(f"  {label} : inscrit, handicap {reg.get('hcp_index')}, statut {reg.get('status')}, "
              f"tour en cours {reg.get('current_round')}, départ {reg.get('tee_type') or 'Default'}")
    print(f"  {label} : {len(cards)} carte(s)" + "".join(
        f" · carte {c.get('tournamentScorecardId')} (tour {c.get('round')})" for c in cards))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pseudo", required=True)
    ap.add_argument("--tournoi", required=True, help="nom exact du tournoi chez SGT")
    ap.add_argument("--simuler", action="store_true", help="montre l'état et ce qui serait fait, n'écrit rien")
    args = ap.parse_args()

    load_env()
    try:
        client = SgtClient.from_env()
        found = find(client, args.pseudo, args.tournoi)
        if len(found) != 1:
            print(f"{'Aucun' if not found else len(found)} tournoi « {args.tournoi} » trouvé avec {args.pseudo} membre du tour : rien fait.")
            return 2
        tour, t, user_id = found[0]
        tid = t["tournamentId"]
        print(f"{args.pseudo} (id {user_id}) · {t['name']} (tournoi {tid}, tour {tour})")
        reg, cards = state(client, tid, user_id, args.pseudo)
        show("avant", reg, cards)
        if reg is None:
            print("Pas inscrit à ce tournoi : rien à supprimer, rien fait.")
            return 2
        hcp = 0 if tour == SHORT_GAME_TOUR else reg.get("hcp_index")
        if args.simuler:
            print(f"Simulation : l'inscription serait supprimée, puis refaite avec le handicap {hcp}. Rien écrit.")
            return 0
        res = client.delete_registration(tour, tid, user_id)
        print(f"  suppression : {str(res.get('feedback', res)).strip()}")
        reg2, cards2 = state(client, tid, user_id, args.pseudo)
        show("après suppression", reg2, cards2)
        res = client.register_in_tournament(tour, tid, user_id, hcp)
        print(f"  réinscription : {str(res.get('feedback', res)).strip()} (handicap {hcp})")
        reg3, cards3 = state(client, tid, user_id, args.pseudo)
        show("après", reg3, cards3)
        if reg3 is None:
            print("ATTENTION : le joueur n'apparaît pas inscrit après la réinscription.")
            return 1
        return 0
    except SgtApiError as e:
        print(f"Erreur SGT : {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
