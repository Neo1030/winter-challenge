"""L'envoi chez Infomaniak a échoué : faut-il un mail d'alerte ?

Depuis GitHub, la connexion au serveur FTP échoue parfois (« Network is unreachable »), puis passe à l'exécution suivante.
Une coupure passagère ne mérite pas de mail : on regarde quand le dernier envoi a réussi (étape « Envoi confirmé »
des exécutions précédentes de la mise à jour des résultats).

- dernier envoi réussi il y a moins de LIMITE_MINUTES : simple avertissement dans le journal, l'exécution reste verte ;
- sinon (ou si GitHub ne répond pas) : échec, donc mail de GitHub, comme avant.

Variables : GH_TOKEN, GH_REPO (propriétaire/dépôt), RUN_ID (l'exécution en cours, écartée).
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone

LIMITE_MINUTES = 70      # la nuit, la mise à jour ne tourne qu'une fois par heure : 70 min couvrent un échec isolé
ETAPE_OK = "Envoi confirmé"
ETAPE_ANCIENNE = "Envoyer chez Infomaniak (seulement si les résultats ont changé)"
WORKFLOW = "mise-a-jour.yml"


def date(texte):
    return datetime.fromisoformat(texte.replace("Z", "+00:00"))


def gh(chemin):
    out = subprocess.run(["gh", "api", chemin], check=True, capture_output=True, text=True).stdout
    return json.loads(out)


def dernier_envoi(runs, etapes_de, maintenant, limite=LIMITE_MINUTES, run_id=None):
    """Heure du dernier envoi réussi parmi les exécutions récentes (les plus récentes d'abord), ou None.
    etapes_de(run) donne les étapes de ses tâches. On s'arrête aux exécutions lancées avant la limite."""
    debut = maintenant - timedelta(minutes=limite)
    for run in runs:
        if str(run.get("id")) == str(run_id):
            continue
        if date(run["created_at"]) < debut:
            return None
        etapes = etapes_de(run)
        # Exécutions d'avant le 18.12.2026 (sans « Envoi confirmé ») : l'étape d'envoi n'avait pas continue-on-error,
        # sa réussite était donc un vrai envoi réussi.
        nom = ETAPE_OK if any(e.get("name") == ETAPE_OK for e in etapes) else ETAPE_ANCIENNE
        for etape in etapes:
            if etape.get("name") == nom and etape.get("conclusion") == "success" and etape.get("completed_at"):
                return date(etape["completed_at"])
    return None


def main():
    repo, run_id = os.environ["GH_REPO"], os.environ.get("RUN_ID")
    maintenant = datetime.now(timezone.utc)
    try:
        runs = gh(f"repos/{repo}/actions/workflows/{WORKFLOW}/runs?per_page=40")["workflow_runs"]
        def etapes_de(run):
            jobs = gh(f"repos/{repo}/actions/runs/{run['id']}/jobs")["jobs"]
            return [e for job in jobs for e in job.get("steps", [])]
        quand = dernier_envoi(runs, etapes_de, maintenant, run_id=run_id)
    except (subprocess.CalledProcessError, KeyError, ValueError) as e:
        print(f"::error::Envoi chez Infomaniak en échec, et impossible de lire les exécutions précédentes ({e})")
        return 1
    if quand is None:
        print(f"::error::Envoi chez Infomaniak en échec, et aucun envoi réussi depuis plus de {LIMITE_MINUTES} min : "
              "le site n'est plus à jour.")
        return 1
    minutes = (maintenant - quand).total_seconds() / 60
    print(f"::warning::Envoi chez Infomaniak en échec (coupure passagère ?). Dernier envoi réussi il y a {minutes:.0f} min "
          f"(alerte au-delà de {LIMITE_MINUTES} min) : la prochaine mise à jour rattrapera.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
