"""Serveur : alertes envoyées dans le processus du cycle, juste après la sauvegarde, avant les étapes annexes."""
import json

from cotes.pipeline import cycle as C


def _monter(monkeypatch, ordre):
    monkeypatch.setattr(C, "collecter", lambda ctx: ordre.append("collecte"))
    monkeypatch.setattr(C, "analyser", lambda ctx, annexes_apres=False: ordre.append(("analyse", annexes_apres)))
    monkeypatch.setattr(C, "prendre", lambda ctx: ordre.append("prise"))
    monkeypatch.setattr(C.reglement, "regler", lambda ctx, mode: ordre.append("reglement"))
    def sauvegarder(ctx):
        ordre.append("sauvegarde")
        ctx.journal.update({k: 0 for k in ("cotes", "matchs_francais", "opportunites", "nouveaux_paris", "controle")})

    monkeypatch.setattr(C, "sauvegarder", sauvegarder)
    monkeypatch.setattr(C, "annexes", lambda ctx: ordre.append("annexes"))
    monkeypatch.setattr(C, "reecrire_journal", lambda ctx, n=0: ordre.append("journal"))
    monkeypatch.setattr(C, "alertes_du_cycle", lambda d, f, j: ordre.append(("alertes", f.name)))


def test_alertes_apres_la_sauvegarde_puis_annexes(monkeypatch, tmp_path, capsys):
    ordre = []
    _monter(monkeypatch, ordre)
    C.main(["--donnees", str(tmp_path), "--sans-site", "--reglement", "non", "--alertes", "rapides.json"],
           construire_site=lambda *a: None)
    assert ordre == ["collecte", ("analyse", True), "prise", "reglement", "sauvegarde", ("alertes", "rapides.json"),
                     "annexes", "journal"]


def test_sans_option_comme_avant(monkeypatch, tmp_path, capsys):
    ordre = []
    _monter(monkeypatch, ordre)
    C.main(["--donnees", str(tmp_path), "--sans-site", "--reglement", "non"], construire_site=lambda *a: None)
    assert ordre == ["collecte", ("analyse", False), "prise", "reglement", "sauvegarde"]


def test_alerte_ratee_notee_sans_faire_tomber_le_cycle(monkeypatch, tmp_path):
    from cotes.alertes import envoi
    notes = []
    monkeypatch.setattr(envoi, "envoyer_et_journaliser", lambda d, f: 1 / 0)
    monkeypatch.setattr(envoi, "signaler_echec", lambda d, e: notes.append(type(e).__name__))
    journal = {}
    C.alertes_du_cycle(tmp_path, tmp_path / "f.json", journal)
    assert journal["alertes_du_cycle"] == {"ok": False, "erreur": "ZeroDivisionError"} and notes == ["ZeroDivisionError"]


def test_journal_des_annexes_rejoint_etat(tmp_path):
    from datetime import datetime, timezone
    from cotes.pipeline.contexte import Contexte
    from cotes.pipeline.sauvegarde import reecrire_journal
    (tmp_path / "etat.json").write_text(json.dumps({"dernier_cycle": {"debut": "x"}, "autre": 1}))
    ctx = Contexte(maintenant=datetime(2026, 12, 2, tzinfo=timezone.utc), mode="complet", donnees=tmp_path,
                   journal={"debut": "x", "euria": {"milieux": 2}})
    reecrire_journal(ctx)
    etat = json.loads((tmp_path / "etat.json").read_text())
    assert etat["dernier_cycle"]["euria"] == {"milieux": 2} and etat["autre"] == 1
