"""Serveur en direct : extraction qui suit la date, battement lu par GitHub, enregistrement, conflit, API GitHub."""
import io
import json
import subprocess
from datetime import datetime, timezone
from urllib.error import HTTPError

from scripts import serveur_actif, serveur_direct as SD

T = datetime(2026, 11, 3, 23, 50, tzinfo=timezone.utc)


def _git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


def _depot(tmp_path):
    """Faux GitHub : branche donnees avec un ancien jour, le jour courant et paris.json ; clone partiel du serveur."""
    nu = tmp_path / "nu.git"
    _git("init", "-q", "--bare", "-b", "donnees", str(nu))
    _git("-C", str(nu), "config", "uploadpack.allowFilter", "true")
    src = tmp_path / "src"
    _git("init", "-q", "-b", "donnees", str(src))
    for nom, contenu in (("paris.json", "[1]"), ("cotes/2026-10-01.jsonl.gz", "ancien"),
                         ("cotes/2026-11-03.jsonl.gz", "jour"), ("opportunites/2026-11-04.jsonl.gz", "demain")):
        (src / nom).parent.mkdir(parents=True, exist_ok=True)
        (src / nom).write_text(contenu)
    _git("add", "-A", cwd=src)
    _git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "depart", cwd=src)
    _git("push", "-q", str(nu), "donnees", cwd=src)
    d = tmp_path / "donnees"
    subprocess.run(["bash", str(SD.RACINE / "scripts/cloner_donnees.sh"), f"file://{nu}", str(d)], check=True,
                   capture_output=True)
    assert SD.preparer(d, "jeton-inutile")
    # Le clone applique par défaut la fenêtre de la date réelle. Repositionne l'extraction sur la date
    # déterministe du test avant d'écrire les fichiers de cette journée.
    SD.rafraichir_extraction(d, T, None)
    return nu, d


def test_motifs_hier_aujourd_hui_demain_en_utc():
    m = SD.motifs_du_jour(T)
    assert m[:3] == ["/*", "!/cotes/*", "!/opportunites/*"]
    assert "/cotes/2026-11-02.jsonl.gz" in m and "/cotes/2026-11-04.jsonl.gz" in m and "/opportunites/2026-11-03.jsonl.gz" in m


def test_battement_ecrit_par_le_serveur_lu_par_github(tmp_path):
    SD.ecrire_battement(tmp_path, T, cycles=12)
    contenu = (tmp_path / SD.BATTEMENT).read_text()
    assert json.loads(contenu) == {"vu": "2026-11-03T23:50:00+00:00", "actif": True, "cycles": 12}
    assert serveur_actif.actif(contenu, T) is True
    SD.ecrire_battement(tmp_path, T, actif=False)
    assert serveur_actif.actif((tmp_path / SD.BATTEMENT).read_text(), T) is False


def test_enregistrer_garde_les_jours_non_extraits_et_le_serveur_gagne_un_conflit(tmp_path):
    nu, d = _depot(tmp_path)
    assert not (d / "cotes/2026-10-01.jsonl.gz").exists()
    # quelqu'un d'autre pousse un changement de paris.json (règlement GitHub en retard) et un fichier manuel
    autre = tmp_path / "autre"
    _git("clone", "-q", "--branch", "donnees", f"file://{nu}", str(autre))
    (autre / "paris.json").write_text("[2]")
    (autre / "resultats_manuels.json").write_text("{}")
    _git("add", "-A", cwd=autre)
    _git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "autre", cwd=autre)
    _git("push", "-q", "origin", "donnees", cwd=autre)
    # le serveur écrit sa version de paris.json, ajoute au fichier du jour, puis enregistre
    (d / "paris.json").write_text("[3]")
    (d / "cotes/2026-11-03.jsonl.gz").write_text("jour+ajout")
    SD.ecrire_battement(d, T)
    assert SD.enregistrer(d, "test")
    montrer = lambda chemin: _git("--git-dir", str(nu), "show", f"donnees:{chemin}")
    assert montrer("paris.json") == "[3]"                               # le serveur fait foi
    assert montrer("resultats_manuels.json") == "{}"                    # l'autre écriture est gardée
    assert montrer("cotes/2026-10-01.jsonl.gz") == "ancien"             # jour non extrait intact
    assert montrer("cotes/2026-11-03.jsonl.gz") == "jour+ajout"
    assert serveur_actif.actif(montrer(SD.BATTEMENT), T)


def test_l_extraction_suit_la_date(tmp_path):
    nu, d = _depot(tmp_path)
    jour = SD.rafraichir_extraction(d, T, None)
    assert jour == "2026-11-03" and (d / "opportunites/2026-11-04.jsonl.gz").exists()
    lendemain = datetime(2026, 11, 5, 0, 5, tzinfo=timezone.utc)
    assert SD.rafraichir_extraction(d, lendemain, jour) == "2026-11-05"
    assert not (d / "cotes/2026-11-03.jsonl.gz").exists()            # hors de la fenêtre : plus extrait
    assert (d / "opportunites/2026-11-04.jsonl.gz").exists()          # hier : toujours là


class _Rep(io.BytesIO):
    def __init__(self, corps, status=200):
        super().__init__(json.dumps(corps).encode() if corps is not None else b"")
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_api_github_cycles_en_cours_et_publication_du_site():
    vus = []

    def ouvrir(requete, timeout=None):
        vus.append((requete.get_method(), requete.full_url))
        if "dispatches" in requete.full_url:
            return _Rep(None, 204)
        if "in_progress" in requete.full_url:
            return _Rep({"workflow_runs": [{"path": ".github/workflows/site.yml"}]})
        return _Rep({"workflow_runs": [{"path": ".github/workflows/collecte.yml"}]})
    assert SD.github_ecrit_encore("j", ouvrir) is True                 # collecte en file
    assert SD.declencher_site("j", "main", ouvrir) is True
    assert vus[-1] == ("POST", "https://api.github.com/repos/Matttgic/cotes-value/actions/workflows/site.yml/dispatches")

    def refuse(requete, timeout=None):
        raise HTTPError(requete.full_url, 403, "interdit", {}, None)
    assert SD.github_ecrit_encore("j", refuse) is False and SD.declencher_site("j", "main", refuse) is False


def test_seuils_sante_a_la_meme_duree_avec_des_cycles_d_une_minute():
    import importlib
    import os
    from cotes import surveillance
    ancien = os.environ.get("CYCLE_MINUTES")
    try:
        os.environ["CYCLE_MINUTES"] = "1"
        importlib.reload(surveillance)
        assert (surveillance.SEUIL_CYCLES, surveillance.SEUIL_REFUS) == (10, 15)
        os.environ["CYCLE_MINUTES"] = "abc"
        importlib.reload(surveillance)
        assert (surveillance.SEUIL_CYCLES, surveillance.SEUIL_REFUS) == (2, 3)
    finally:
        if ancien is None:
            os.environ.pop("CYCLE_MINUTES", None)
        else:
            os.environ["CYCLE_MINUTES"] = ancien
        importlib.reload(surveillance)
    assert (surveillance.SEUIL_CYCLES, surveillance.SEUIL_REFUS) == (2, 3)
    assert SD.environnement(SD.RACINE / "donnees")["CYCLE_MINUTES"] == "1"


def test_installation_service_et_configuration_coherents():
    import re
    import yaml
    racine = SD.RACINE
    service = (racine / "serveur/cotes-value-direct.service").read_text(encoding="utf-8")
    assert "ExecStart=/opt/cotes-value/.venv/bin/python scripts/serveur_direct.py" in service
    assert "EnvironmentFile=/etc/cotes-value.env" in service and "Restart=always" in service
    modele = (racine / "serveur/env.exemple").read_text(encoding="utf-8")
    cles = {ligne.split("=", 1)[0] for ligne in modele.splitlines() if re.match(r"^[A-Z_0-9]+=", ligne)}
    assert all(ligne.split("=", 1)[1] == "" for ligne in modele.splitlines()
               if re.match(r"^[A-Z_0-9]*(TOKEN|KEY|SECRET|URL)=", ligne))          # aucun secret rempli
    # toutes les variables que GitHub passe au cycle et aux alertes existent aussi sur le serveur
    collecte = yaml.safe_load((racine / ".github/workflows/collecte.yml").read_text(encoding="utf-8"))
    etapes = collecte["jobs"]["cycle"]["steps"]
    for nom in ("Cycle (collecte, comparaison, paris, site)", "Envoyer les nouvelles alertes Pushover"):
        env = next(s for s in etapes if s.get("name") == nom)["env"]
        manquantes = {k for k in env if k not in cles and k not in ("REPRISE_CHEMIN", "MEMOIRE_CHEMIN")}
        assert not manquantes, manquantes
    assert "GITHUB_TOKEN" in cles


def test_alertes_depuis_le_serveur_pushover_sans_echec_chrome(tmp_path, monkeypatch):
    """Sur le serveur (sans identité GitHub Actions) : pas de tentative Chrome notée en échec à chaque minute."""
    import os
    import sys
    monkeypatch.setenv("MODE_COLLECTE", "complet")
    assert SD.environnement(tmp_path)["SERVEUR_DIRECT"] == "oui"
    donnees = tmp_path / "donnees"
    donnees.mkdir()
    for nom, contenu in (("paris.json", "[]"), ("opportunites_actuelles.json", "[]"),
                         ("etat.json", json.dumps({"dernier_cycle": {}}))):
        (donnees / nom).write_text(contenu, encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ACTIONS_ID_TOKEN", "PUSHOVER", "ALERTE_WEBHOOK"))}
    r = subprocess.run([sys.executable, "scripts/envoyer_notifications.py", "--donnees", str(donnees),
                        "--flux", str(tmp_path / "flux.json")], cwd=SD.RACINE, env={**env, "SERVEUR_DIRECT": "oui"},
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "::warning" not in r.stdout and json.loads(r.stdout.strip().splitlines()[-1])["ok"] is True
    assert "echecs_recents" not in json.loads((donnees / "etat.json").read_text(encoding="utf-8"))


def test_signal_healthchecks_facultatif_et_sans_exception(monkeypatch):
    appels = []

    class Reponse:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    def ouvrir(requete, timeout):
        appels.append((requete.full_url, timeout))
        return Reponse()

    monkeypatch.delenv("HC_PING_URL", raising=False)
    assert SD.signaler_vie(ouvrir) is False and appels == []           # sans adresse : aucun appel
    monkeypatch.setenv("HC_PING_URL", "https://hc-ping.com/exemple")
    assert SD.signaler_vie(ouvrir) is True and appels == [("https://hc-ping.com/exemple", 10)]

    def panne(requete, timeout):
        raise OSError("réseau")
    assert SD.signaler_vie(panne) is False                               # une panne ne fait pas tomber la boucle


def test_signal_healthchecks_apres_un_push_reussi_seulement(tmp_path, monkeypatch):
    signaux = []
    monkeypatch.setattr(SD, "executer", lambda *a, **k: True)
    monkeypatch.setattr(SD, "ecrire_battement", lambda *a, **k: None)
    monkeypatch.setattr(SD, "declencher_site", lambda *a, **k: True)
    monkeypatch.setattr(SD, "signaler_vie", lambda: signaux.append(1) or True)
    monkeypatch.setattr(SD, "enregistrer", lambda *a, **k: False)
    assert SD.publier(tmp_path, {}, "j", "main", 1, vivant=True) is False and signaux == []
    monkeypatch.setattr(SD, "enregistrer", lambda *a, **k: True)
    assert SD.publier(tmp_path, {}, "j", "main", 1, vivant=False) is True and signaux == []
    assert SD.publier(tmp_path, {}, "j", "main", 1, vivant=True) is True and signaux == [1]


def test_signal_healthchecks_dans_la_chaine_github():
    import yaml
    collecte = yaml.safe_load((SD.RACINE / ".github/workflows/collecte.yml").read_text(encoding="utf-8"))
    etapes = collecte["jobs"]["cycle"]["steps"]
    noms = [s.get("name") for s in etapes]
    signal = etapes[noms.index("Signal de vie (Healthchecks)")]
    assert noms.index("Enregistrer les données") < noms.index("Signal de vie (Healthchecks)")
    assert "steps.cycle_collecte.outcome == 'success'" in signal["if"]
    assert "steps.enregistrer.outcome == 'success'" in signal["if"] and signal["continue-on-error"] is True
    assert any(s.get("id") == "cycle_collecte" and s.get("name") == "Cycle (collecte, comparaison, paris, site)"
               for s in etapes)


def test_flux_polymarket_lance_relance_ou_coupe(monkeypatch):
    lances = []

    class Proc:
        def __init__(self, code):
            self.returncode = code

        def poll(self):
            return self.returncode

    def lancer(cmd, cwd):
        lances.append(cmd)
        return Proc(None)
    monkeypatch.delenv("POLYMARKET_FLUX", raising=False)
    p = SD.flux_polymarket(None, lancer)
    assert lances[0][1:3] == ["-m", "cotes.polymarket_flux"] and SD.flux_polymarket(p, lancer) is p
    SD.flux_polymarket(Proc(1), lancer)
    assert len(lances) == 2
    monkeypatch.setenv("POLYMARKET_FLUX", "non")
    assert SD.flux_polymarket(None, lancer) is None and len(lances) == 2


def test_le_serveur_appelle_le_point_d_entree(monkeypatch, tmp_path):
    """E6.4 : mêmes commandes que GitHub (python -m cotes cycle, alertes, reglement)."""
    commandes = []
    monkeypatch.setattr(SD, "executer", lambda commande, **k: commandes.append(commande) or True)
    SD.un_cycle(tmp_path, {"REPRISE_CHEMIN": "r.json.gz"})
    monkeypatch.setattr(SD, "enregistrer", lambda *a, **k: False)
    SD.publier(tmp_path, {}, "jeton", "branche", 0)
    assert [c[1:4] for c in commandes] == [["-m", "cotes", "cycle"], ["-m", "cotes", "reglement"]]
    assert commandes[0][-2:] == ["--alertes", "notifications-rapides.json"]       # alertes dans le cycle
    commandes.clear()
    monkeypatch.setattr(SD, "executer", lambda commande, **k: commandes.append(commande) or False)
    SD.un_cycle(tmp_path, {"REPRISE_CHEMIN": "r.json.gz"})                        # cycle en échec : relance à part
    assert [c[1:4] for c in commandes] == [["-m", "cotes", "cycle"], ["-m", "cotes", "alertes"]]


# --- Solidité (audit du 02/12/2026) -------------------------------------------------------------------------------

def test_commit_en_echec_n_est_pas_un_enregistrement_reussi_et_le_verrou_est_retire_au_demarrage(tmp_path):
    nu, d = _depot(tmp_path)
    (d / "paris.json").write_text("[9]")
    (d / ".git" / "index.lock").write_text("")            # arrêt brutal pendant un commit
    assert SD.enregistrer(d, "test") is False
    assert _git("--git-dir", str(nu), "show", "donnees:paris.json") == "[1]"
    assert SD.preparer(d, "jeton-inutile") and not (d / ".git" / "index.lock").exists()
    assert SD.enregistrer(d, "test") is True
    assert _git("--git-dir", str(nu), "show", "donnees:paris.json") == "[9]"


def test_commit_qui_viderait_la_branche_refuse(tmp_path, monkeypatch):
    nu, d = _depot(tmp_path)
    monkeypatch.setattr(SD, "SUPPRESSIONS_MAX", 1)
    for f in ("paris.json", "cotes/2026-11-03.jsonl.gz"):
        (d / f).unlink()
    assert SD.enregistrer(d, "vide") is False
    assert _git("--git-dir", str(nu), "show", "donnees:paris.json") == "[1]"


def test_clone_incomplet_reconnu():
    import pathlib
    assert not SD.clone_complet(pathlib.Path("/nexiste/pas"))


def test_alertes_envoyees_par_github_gardees_apres_une_reprise_ou_le_serveur_gagne(tmp_path):
    nu, d = _depot(tmp_path)
    autre = tmp_path / "autre"
    _git("clone", "-q", "--branch", "donnees", f"file://{nu}", str(autre))
    (autre / "pushover_envoyes.json").write_text(json.dumps({"a": "2026-11-03T10:00:00+00:00"}))
    _git("add", "-A", cwd=autre)
    _git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "github", cwd=autre)
    _git("push", "-q", "origin", "donnees", cwd=autre)
    (d / "pushover_envoyes.json").write_text(json.dumps({"b": "2026-11-03T10:01:00+00:00"}))
    assert SD.enregistrer(d, "serveur")
    assert set(json.loads((d / "pushover_envoyes.json").read_text())) == {"a", "b"}


def test_github_a_repris_pendant_la_coupure_ses_donnees_font_foi(tmp_path):
    nu, d = _depot(tmp_path)
    (d / "paris.json").write_text("[serveur]")
    _git("add", "-A", cwd=d)
    _git("-c", "user.name=s", "-c", "user.email=s@s", "commit", "-qm", "serveur", cwd=d)
    autre = tmp_path / "autre"
    _git("clone", "-q", "--branch", "donnees", f"file://{nu}", str(autre))
    (autre / "paris.json").write_text("[github]")
    _git("add", "-A", cwd=autre)
    _git("-c", "user.name=github-actions[bot]", "-c", "user.email=g@g", "commit", "-qm", "cycle", cwd=autre)
    _git("push", "-q", "origin", "donnees", cwd=autre)
    assert SD.tirer(d, ceder=True)
    assert (d / "paris.json").read_text() == "[github]"
    assert _git("show", "secours-serveur:paris.json", cwd=d) == "[serveur]"      # rien n'est perdu


def test_publication_en_fond_push_refuse_repris_entre_deux_cycles(tmp_path, monkeypatch):
    appels = []
    monkeypatch.setattr(SD, "git", lambda *a, **k: appels.append(a) or False)
    monkeypatch.setattr(SD, "suite_publication", lambda *a, **k: appels.append("suite"))
    pub = SD.Publication(horloge=lambda: 100.0)
    pub.lancer(tmp_path, {}, "j", "b", True)
    pub.attendre(5)
    assert pub.a_reprendre and "suite" not in appels
    monkeypatch.setattr(SD, "pousser", lambda *a, **k: True)
    assert pub.reprendre(tmp_path, {}, "j", "b", True, ceder=False)
    assert not pub.a_reprendre and appels[-1] == "suite"


def test_alleger_garde_le_dernier_commit_seulement_quand_tout_est_pousse(tmp_path):
    nu, d = _depot(tmp_path)
    (d / "paris.json").write_text("[2]")
    _git("add", "-A", cwd=d)
    _git("-c", "user.name=s", "-c", "user.email=s@s", "commit", "-qm", "local", cwd=d)
    assert SD.alleger(d) is False                          # commit pas encore poussé : rien n'est touché
    assert SD.enregistrer(d, "pousse")
    assert SD.alleger(d) is True
    assert (d / "paris.json").read_text() == "[2]"
    assert _git("rev-list", "--count", "HEAD", cwd=d).strip() == "1"


def test_lance_comme_script_les_modules_du_depot_sont_importables(tmp_path):
    """02/12/2026 : systemd lance scripts/serveur_direct.py ; seul scripts/ était sur le chemin d'import, et
    « from cotes… » (fusion des alertes envoyées après une reprise) faisait planter le service en boucle."""
    import sys
    (tmp_path / "pushover_envoyes.json").write_text("{}")
    code = ("import runpy, sys; from pathlib import Path; "
            f"m = runpy.run_path({str(SD.RACINE / 'scripts' / 'serveur_direct.py')!r}, run_name='essai'); "
            f"from cotes.depot.json_io import ecrire_json; print('ok')")
    r = subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 0 and "ok" in r.stdout, r.stderr[-500:]
