"""Envoi chez Infomaniak : nouvelles tentatives de connexion, et mail seulement si le site n'est plus à jour."""

import importlib.util
import unittest
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class ConnexionFtp(unittest.TestCase):
    def setUp(self):
        self.mod = _module("deploy_ftps")
        self.mod.addresses = lambda host, port=21: ["192.0.2.1"]
        self.pauses = []

    def factory(self, echecs):
        appels = []
        def f(host, timeout):
            appels.append((host, timeout))
            if len(appels) <= echecs:
                raise OSError(101, "Network is unreachable")
            return "connexion"
        return f, appels

    def test_a_passing_failure_is_retried(self):
        f, appels = self.factory(2)
        self.assertEqual("connexion", self.mod.connect_ftp("ftp.example", factory=f, sleep=self.pauses.append))
        self.assertEqual(3, len(appels))
        self.assertEqual([self.mod.FTP_PAUSE] * 2, self.pauses)
        self.assertEqual(self.mod.FTP_DELAI, appels[0][1])

    def test_a_lasting_failure_is_still_raised(self):
        f, appels = self.factory(99)
        with self.assertRaises(OSError):
            self.mod.connect_ftp("ftp.example", factory=f, sleep=self.pauses.append)
        self.assertEqual(self.mod.FTP_ESSAIS, len(appels))

    def test_retries_fit_in_the_job_time_limit(self):
        m = self.mod
        self.assertLessEqual(m.FTP_ESSAIS * m.FTP_DELAI + (m.FTP_ESSAIS - 1) * m.FTP_PAUSE, 90)


class DernierEnvoi(unittest.TestCase):
    def setUp(self):
        self.mod = _module("dernier_envoi")
        self.now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)

    def run_(self, id_, quand, etapes):
        return {"id": id_, "created_at": quand, "etapes": etapes}

    def ok(self, conclusion="success", quand="2026-12-18T11:50:30Z", nom=None):
        return {"name": nom or self.mod.ETAPE_OK, "conclusion": conclusion, "completed_at": quand}

    def cherche(self, runs, run_id=1):
        return self.mod.dernier_envoi(runs, lambda r: r["etapes"], self.now, run_id=run_id)

    def test_recent_success_is_found_and_current_run_ignored(self):
        runs = [self.run_(1, "2026-12-18T11:59:00Z", [self.ok(quand="2026-12-18T11:59:50Z")]),
                self.run_(2, "2026-12-18T11:55:00Z", [self.ok("skipped", None)]),
                self.run_(3, "2026-12-18T11:50:00Z", [self.ok()])]
        self.assertEqual(datetime(2026, 12, 18, 11, 50, 30, tzinfo=timezone.utc), self.cherche(runs))

    def test_nothing_within_the_limit_means_alert(self):
        runs = [self.run_(2, "2026-12-18T11:55:00Z", [self.ok("skipped", None)]),
                self.run_(3, "2026-12-18T10:40:00Z", [self.ok(quand="2026-12-18T10:41:00Z")])]
        self.assertIsNone(self.cherche(runs))

    def test_runs_from_before_the_change_use_the_upload_step(self):
        ancienne = self.mod.ETAPE_ANCIENNE
        runs = [self.run_(2, "2026-12-18T11:55:00Z", [self.ok("failure", "2026-12-18T11:56:00Z", ancienne)]),
                self.run_(3, "2026-12-18T11:50:00Z", [self.ok(nom=ancienne)])]
        self.assertEqual(datetime(2026, 12, 18, 11, 50, 30, tzinfo=timezone.utc), self.cherche(runs))

    def test_a_tolerated_failure_does_not_count_as_a_success(self):
        # nouvelle version : l'étape d'envoi (continue-on-error) peut paraître réussie, seule « Envoi confirmé » compte
        runs = [self.run_(2, "2026-12-18T11:55:00Z", [self.ok("success", "2026-12-18T11:56:00Z", self.mod.ETAPE_ANCIENNE),
                                                      self.ok("skipped", None)])]
        self.assertIsNone(self.cherche(runs))


if __name__ == "__main__":
    unittest.main()
