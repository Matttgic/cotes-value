"""Cotes Value « en direct » sur un petit serveur (docs/serveur-direct.md).

Boucle continue, à la place de la chaîne GitHub Actions (5 minutes, parfois retardée) :

- au démarrage : battement « actif » poussé dans « donnees » (GitHub cesse de relancer sa chaîne), attente de la fin
  d'un cycle ou d'un règlement GitHub en cours, puis reprise de leurs données ;
- chaque cycle (au plus un par ``PERIODE_S``, 60 s par défaut) : collecte, comparaison, paris, puis alertes
  Pushover tout de suite (python -m cotes cycle, puis alertes ; stratégies du bloc « Alertes
  Pushover » du site). Les alertes Chrome restent réservées à GitHub Actions (le service exige son identité) ;
- toutes les ``PUBLICATION_S`` (300 s) : règlement (effectif une fois par heure), battement, un commit et un push
  de « donnees », puis publication du site par le workflow site.yml ;
- toutes les heures : mise à jour du code (``git pull --ff-only``) ; si le code a changé, le programme s'arrête et
  systemd le relance sur le nouveau code ;
- après chaque enregistrement réussi qui suit au moins un cycle réussi : signal de vie vers Healthchecks
  (``HC_PING_URL``, facultatif), qui alerte si ce signal cesse (serveur et GitHub arrêtés, boucle bloquée) ;
- arrêt (SIGTERM, ``systemctl stop``) : battement « inactif » poussé, GitHub reprend la main à sa prochaine
  surveillance.

Aucune étape ne fait tomber la boucle : un échec est journalisé et le cycle suivant repart.
"""
from __future__ import annotations

import json
import os
import signal
import re
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
# Lancé comme script (systemd : scripts/serveur_direct.py), seul scripts/ est sur le chemin d'import : sans cette
# ligne, « from cotes… » levait ModuleNotFoundError et le service redémarrait en boucle (02/12/2026, 3 h sans relevé).
if str(RACINE) not in sys.path:
    sys.path.insert(0, str(RACINE))
DEPOT = os.environ.get("DEPOT", "Matttgic/cotes-value")
PERIODE_S = float(os.environ.get("PERIODE_S", "60"))
PUBLICATION_S = float(os.environ.get("PUBLICATION_S", "300"))
CYCLE_COMPLET_S = float(os.environ.get("CYCLE_COMPLET_S", "300"))
MAJ_CODE_S = float(os.environ.get("MAJ_CODE_S", "600"))
BATTEMENT = "serveur_direct.json"
CACHES = ("horizon_direct", "pinnacle_secours_cache", "smarkets_cache", "controle")
WORKFLOWS_ECRIVAINS = (".github/workflows/collecte.yml", ".github/workflows/reglement.yml")
ATTENTE_GITHUB_MAX_S = 900

_arret = False
_PUBLICATION = None                       # fil de publication de la boucle (publier synchrone : note le push réussi)
BAIL_S = 14 * 60                          # GitHub tient le battement pour périmé à 15 min (scripts/serveur_actif.py)
CYCLE_FRAIS_S = 15 * 60


def journal(message: str) -> None:
    print(f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ} {message}", flush=True)


_JETON_URL = re.compile(r"(x-access-token:)[^@\s]+@")


def masquer(texte: str) -> str:
    """Retire le jeton GitHub d'une URL de clone avant de journaliser (audit du 20/11/2026)."""
    return _JETON_URL.sub(r"\1***@", texte)


def executer(commande: list[str], cwd: Path = RACINE, timeout: float = 600, env: dict | None = None) -> bool:
    """Lance une commande ; jamais d'exception. True si elle a réussi. Le journal ne montre jamais le jeton.

    Groupe de processus à part : au délai dépassé, toute la descendance est tuée (git-remote-https, le git lancé par
    bash…), pas seulement l'enfant direct ; un git orphelin gardait ses verrous face au git suivant (audit du 02/12)."""
    try:
        p = subprocess.Popen(commande, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             start_new_session=True)
    except (OSError, subprocess.SubprocessError) as e:
        journal(masquer(f"échec {commande[:3]} : {type(e).__name__}"))
        return False
    try:
        sortie, erreur = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        tuer_groupe(p)
        journal(masquer(f"échec {commande[:3]} : délai de {timeout:g} s dépassé"))
        return False
    except (OSError, subprocess.SubprocessError) as e:
        tuer_groupe(p)
        journal(masquer(f"échec {commande[:3]} : {type(e).__name__}"))
        return False
    if p.returncode != 0:
        journal(masquer(f"échec {commande[:3]} (code {p.returncode}) : {(erreur or sortie or '').strip()[-400:]}"))
    return p.returncode == 0


def tuer_groupe(p: subprocess.Popen) -> None:
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        p.communicate(timeout=10)
    except (OSError, subprocess.SubprocessError):
        pass


# Transfert trop lent (moins de 1 ko/s pendant 60 s) : git abandonne au lieu d'attendre le délai de la commande.
GIT_LENT = ("-c", "http.lowSpeedLimit=1000", "-c", "http.lowSpeedTime=60")


def git(*args: str, cwd: Path, timeout: float = 120) -> bool:
    return executer(["git", *GIT_LENT, *args], cwd=cwd, timeout=timeout)


def sortie_git(*args: str, cwd: Path, timeout: float = 60) -> str | None:
    """Sortie d'une commande git locale, ou None (échec, délai). Jamais d'exception."""
    try:
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def url_depot(jeton: str, depot: str = DEPOT) -> str:
    return f"https://x-access-token:{jeton}@github.com/{depot}"


# Dossiers à un fichier par jour (mêmes que scripts/cloner_donnees.sh et scripts/archiver_donnees_brutes.py).
JOURNALIERS = ("cotes", "opportunites", "references", "releves", "correspondances")


def motifs_du_jour(maintenant: datetime) -> list[str]:
    """Mêmes motifs que scripts/cloner_donnees.sh : tout, sauf les jours passés des dossiers journaliers."""
    motifs = ["/*"] + [f"!/{d}/*" for d in JOURNALIERS]
    for decalage in (-1, 0, 1):
        jour = (maintenant + timedelta(days=decalage)).astimezone(timezone.utc).strftime("%Y-%m-%d")
        motifs += [f"/{d}/{jour}.jsonl.gz" for d in JOURNALIERS]
    return motifs


# Jeton lu dans l'environnement à chaque appel (renouvellement : modifier /etc/cotes-value.env et redémarrer suffit), jamais
# écrit dans .git/config ni visible dans la ligne de commande de git (audit du 02/12/2026).
AIDE_IDENTIFIANTS = '!f() { test "$1" = get && echo username=x-access-token && echo "password=$GITHUB_TOKEN"; }; f'
VERROUS = ("index.lock", "shallow.lock", "HEAD.lock", "config.lock", "packed-refs.lock", "refs/heads/donnees.lock")


def nettoyer_verrous(donnees: Path) -> list[str]:
    """Au démarrage, aucun git ne tourne encore dans « donnees » : un verrou ou un rebase restés là (arrêt brutal, disque
    plein) bloqueraient tous les commits suivants sans le dire. Renvoie ce qui a été retiré."""
    retires = []
    for nom in VERROUS:
        chemin = donnees / ".git" / nom
        if chemin.exists():
            chemin.unlink(missing_ok=True)
            retires.append(nom)
    if (donnees / ".git" / "rebase-merge").exists() or (donnees / ".git" / "rebase-apply").exists():
        git("rebase", "--abort", cwd=donnees)
        retires.append("rebase")
    return retires


def clone_complet(donnees: Path) -> bool:
    """Un clone interrompu (arrêt pendant l'installation) laisse un .git sans fichiers : son premier commit viderait la
    branche. paris.json est toujours extrait (motif « /* »)."""
    return (donnees / ".git").exists() and (donnees / "paris.json").exists()


def preparer(donnees: Path, jeton: str, depot: str = DEPOT) -> bool:
    """Clone partiel de « donnees » au premier lancement (dans un dossier provisoire, renommé une fois complet) ;
    identité git, adresse sans jeton, verrous et caches exclus à chaque démarrage."""
    if (donnees / ".git").exists() and not clone_complet(donnees):
        mis_de_cote = donnees.with_name(f"{donnees.name}.incomplet-{int(time.time())}")
        journal(f"clone de « donnees » incomplet : mis de côté ({mis_de_cote.name}), nouveau clone")
        donnees.rename(mis_de_cote)
    if not (donnees / ".git").exists():
        provisoire = donnees.with_name(donnees.name + ".tmp")
        subprocess.run(["rm", "-rf", str(provisoire)], check=False)
        if not executer(["bash", str(RACINE / "scripts/cloner_donnees.sh"), url_depot(jeton, depot), str(provisoire)],
                        timeout=900) or not clone_complet(provisoire):
            return False
        if donnees.exists():
            donnees.rmdir()               # dossier vide seulement ; sinon OSError, et rien n'est écrasé
        provisoire.rename(donnees)
    nettoyer = nettoyer_verrous(donnees)
    if nettoyer:
        journal(f"« donnees » : retiré au démarrage {', '.join(nettoyer)}")
    if "github.com" in (sortie_git("remote", "get-url", "origin", cwd=donnees) or ""):
        git("remote", "set-url", "origin", f"https://github.com/{depot}", cwd=donnees)
        git("config", "credential.helper", AIDE_IDENTIFIANTS, cwd=donnees)
    git("config", "user.name", "cotes-value-serveur", cwd=donnees)
    git("config", "user.email", "cotes-value-serveur@users.noreply.github.com", cwd=donnees)
    exclure = donnees / ".git" / "info" / "exclude"
    exclure.parent.mkdir(parents=True, exist_ok=True)
    lignes = [f"/{c}.json.gz" for c in CACHES] + ["/horizon_direct.json", "/pinnacle_secours_cache.json",
                                                 "/smarkets_cache.json", "*.tmp"]
    deja = exclure.read_text(encoding="utf-8").splitlines() if exclure.exists() else []
    exclure.write_text("\n".join(deja + [l for l in lignes if l not in deja]) + "\n", encoding="utf-8")
    return True


def rafraichir_extraction(donnees: Path, maintenant: datetime, dernier_jour: str | None) -> str:
    """Le serveur tourne des jours : la fenêtre « hier, aujourd'hui, demain » de l'extraction partielle avance avec la
    date, sinon le fichier du jour sortirait de l'extraction et un ajout l'écraserait. Renvoie le jour appliqué."""
    jour = maintenant.astimezone(timezone.utc).strftime("%Y-%m-%d")
    if jour != dernier_jour:
        git("sparse-checkout", "set", "--no-cone", *motifs_du_jour(maintenant), cwd=donnees)
    return jour


ENVOYES = ("pushover_envoyes.json", "webhook_envoyes.json")
AUTEUR_GITHUB = "github-actions[bot]"


def fusion_envoyes(local: dict, origine: dict) -> dict:
    """Union des alertes déjà envoyées ; pour un même id, la date la plus récente (« » = mémorisé sans envoi)."""
    out = dict(local)
    for k, v in origine.items():
        if isinstance(v, str) and (not isinstance(out.get(k), str) or v > out[k]):
            out[k] = v
    return out


def completer_envoyes(donnees: Path, ref: str = "FETCH_HEAD") -> list[str]:
    """Après une reprise où le serveur gagne les conflits : les alertes envoyées par GitHub entre-temps (même fichier
    modifié des deux côtés) ne doivent pas repartir. Renvoie les fichiers complétés."""
    try:
        from cotes.depot.json_io import ecrire_json
    except Exception as e:  # noqa: BLE001 - jamais une raison d'arrêter le serveur
        journal(f"fusion des alertes envoyées impossible : {type(e).__name__}")
        return []
    completes = []
    for nom in ENVOYES:
        brut = sortie_git("show", f"{ref}:{nom}", cwd=donnees)
        try:
            origine = json.loads(brut) if brut else {}
            chemin = donnees / nom
            local = json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else {}
        except (OSError, ValueError):
            continue
        if not isinstance(origine, dict) or not isinstance(local, dict):
            continue
        nouveau = fusion_envoyes(local, origine)
        if nouveau != local:
            ecrire_json(donnees / nom, nouveau)
            completes.append(nom)
    return completes


def tirer(donnees: Path, ceder: bool = False) -> bool:
    """Reprend les écritures faites ailleurs (résultat saisi à la main…). En conflit, la version du serveur gagne.

    ``ceder`` (push en échec depuis plus de ``BAIL_S`` : GitHub a repris la main) : si la branche contient des commits
    de GitHub Actions, ses données font foi. Les commits locaux sont gardés sur la branche « secours-serveur », la copie
    locale prend la version distante (avant : le rebase en « -X theirs » effaçait les paris pris par GitHub)."""
    if ceder and git("fetch", "-q", "origin", "donnees", cwd=donnees, timeout=300):
        auteurs = sortie_git("log", "--format=%an", "HEAD..FETCH_HEAD", cwd=donnees) or ""
        if AUTEUR_GITHUB in auteurs:
            git("branch", "-f", "secours-serveur", "HEAD", cwd=donnees)
            if git("reset", "-q", "--hard", "FETCH_HEAD", cwd=donnees):
                journal("GitHub a repris pendant la coupure : ses données font foi (commits du serveur sur secours-serveur)")
                return True
    if git("pull", "-q", "--rebase", "-X", "theirs", "origin", "donnees", cwd=donnees, timeout=300):
        completer_envoyes(donnees)
        return True
    git("rebase", "--abort", cwd=donnees)
    return False


def ecrire_battement(donnees: Path, maintenant: datetime, actif: bool = True, cycles: int = 0) -> None:
    (donnees / BATTEMENT).write_text(json.dumps({"vu": maintenant.isoformat(timespec="seconds"), "actif": actif,
                                                "cycles": cycles}, ensure_ascii=False), encoding="utf-8")


SUPPRESSIONS_MAX = 20


def enregistrer(donnees: Path, message: str, essais: int = 3, delai_push: float = 300, ceder: bool = False,
                pousser_aussi: bool = True) -> bool:
    """Comme l'étape « Enregistrer les données » de collecte.yml : un commit, trois essais de push (``pousser_aussi`` :
    faux, le commit seul ; le push part alors en fond, ``Publication``).

    Chaque étape est vérifiée (audit du 02/12/2026 : un verrou ou un disque plein faisait échouer le commit, le push
    répondait « à jour » et l'enregistrement passait pour réussi). Un commit qui supprimerait plus de
    ``SUPPRESSIONS_MAX`` fichiers est refusé : aucun cycle n'en supprime autant."""
    git("rm", "-q", "--cached", "--ignore-unmatch", "horizon_direct.json", "pinnacle_secours_cache.json",
        "smarkets_cache.json", cwd=donnees)
    if not git("add", "-A", "--sparse", cwd=donnees):
        return False
    supprimes = sortie_git("diff", "--cached", "--name-only", "--diff-filter=D", cwd=donnees)
    if supprimes is None:
        return False
    if len(supprimes.split()) > SUPPRESSIONS_MAX:
        journal(f"commit refusé : il supprimerait {len(supprimes.split())} fichiers de « donnees »")
        git("reset", "-q", cwd=donnees)
        return False
    try:
        a_ecrire = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=donnees, timeout=60).returncode != 0
    except (OSError, subprocess.SubprocessError):
        return False
    if a_ecrire and not git("commit", "-qm", message, cwd=donnees):
        return False
    return pousser(donnees, essais, delai_push, ceder) if pousser_aussi else True


def pousser(donnees: Path, essais: int = 3, delai_push: float = 300, ceder: bool = False) -> bool:
    """Push de « donnees » ; refusé, reprise des écritures faites ailleurs (``tirer``) puis nouvel essai."""
    for _ in range(essais):
        if git("push", "-q", "origin", "donnees", cwd=donnees, timeout=delai_push):
            return True
        tirer(donnees, ceder=ceder)
    return False


def api_github(chemin: str, jeton: str, donnees_json: dict | None = None, ouvrir=urllib.request.urlopen):
    """Appel REST GitHub ; (code HTTP, corps JSON ou None). Jamais d'exception."""
    requete = urllib.request.Request(
        f"https://api.github.com/repos/{DEPOT}/{chemin}",
        data=json.dumps(donnees_json).encode() if donnees_json is not None else None,
        method="POST" if donnees_json is not None else "GET",
        headers={"Authorization": f"Bearer {jeton}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with ouvrir(requete, timeout=30) as r:
            corps = r.read()
            return r.status, (json.loads(corps) if corps else None)
    except urllib.error.HTTPError as e:
        return e.code, None
    except (OSError, ValueError):
        return 0, None


def github_ecrit_encore(jeton: str, ouvrir=urllib.request.urlopen) -> bool:
    """Un cycle de collecte ou un règlement GitHub est-il en cours ou en file ?"""
    for statut in ("in_progress", "queued"):
        code, corps = api_github(f"actions/runs?status={statut}&per_page=50", jeton, ouvrir=ouvrir)
        if code != 200 or not isinstance(corps, dict):
            continue
        if any(r.get("path") in WORKFLOWS_ECRIVAINS for r in corps.get("workflow_runs") or []):
            return True
    return False


def declencher_site(jeton: str, branche: str, ouvrir=urllib.request.urlopen) -> bool:
    """Publie le site à partir de « donnees » (workflow site.yml) ; 204 attendu."""
    code, _ = api_github("actions/workflows/site.yml/dispatches", jeton, {"ref": branche}, ouvrir=ouvrir)
    if code != 204:
        journal(f"publication du site refusée (HTTP {code})")
    return code == 204


def _empreinte(chemin: Path) -> str:
    try:
        return chemin.read_text(encoding="utf-8")
    except OSError:
        return ""


def code_a_change() -> bool:
    """Nouveau code sur la branche suivie ? Si oui, il est appliqué (fast-forward) et le programme doit redémarrer.

    requirements.txt modifié (Dependabot, nouvelle dépendance) : installé avant le redémarrage ; en cas d'échec, le
    code revient à la version d'avant (sinon chaque cycle échouait sur un import manquant)."""
    avant = (sortie_git("rev-parse", "HEAD", cwd=RACINE) or "").strip()
    exigences = _empreinte(RACINE / "requirements.txt")
    if not git("pull", "-q", "--ff-only", cwd=RACINE, timeout=300):
        return False
    apres = (sortie_git("rev-parse", "HEAD", cwd=RACINE) or "").strip()
    if not (avant and apres and avant != apres):
        return False
    if _empreinte(RACINE / "requirements.txt") != exigences:
        if not executer([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt"], timeout=900):
            journal("nouvelles dépendances impossibles à installer : retour au code précédent")
            git("reset", "-q", "--hard", avant, cwd=RACINE)
            return False
    return True


def dossier_flux() -> Path | None:
    """Flux websocket Polymarket (cotes/polymarket_flux.py) : actif sauf ``POLYMARKET_FLUX`` = ``non``."""
    v = os.environ.get("POLYMARKET_FLUX", "").strip()
    if v.lower() in ("non", "off"):
        return None
    return Path(v) if v else RACINE / "flux_polymarket"


def flux_polymarket(processus: subprocess.Popen | None, lancer=subprocess.Popen) -> subprocess.Popen | None:
    """Lance le flux, ou le relance s'il s'est arrêté. Ne lève jamais."""
    d = dossier_flux()
    if d is None or (processus is not None and processus.poll() is None):
        return processus
    try:
        if processus is not None:
            journal(f"flux Polymarket arrêté (code {processus.returncode}) : relance")
        return lancer([sys.executable, "-m", "cotes.polymarket_flux", "--dossier", str(d)], cwd=RACINE)
    except OSError as e:
        journal(f"flux Polymarket impossible à lancer : {e}")
        return None


def environnement(donnees: Path) -> dict:
    d = dossier_flux()
    return {**os.environ, "MEMOIRE_CHEMIN": str(RACINE / "memoire"),
            "POLYMARKET_FLUX": str(d) if d else "non",
            "REPRISE_CHEMIN": str(RACINE / "reprise" / "derniere_lecture.json.gz"),
            "MODE_COLLECTE": os.environ.get("MODE_COLLECTE", "complet"),
            # Sans identité GitHub Actions : choix Pushover lu sur le site (lecture publique), envoi Chrome laissé à GitHub
            "SERVEUR_DIRECT": "oui",
            # seuils de la page Santé à la même durée qu'avec les cycles de 5 minutes de GitHub
            "CYCLE_MINUTES": os.environ.get("CYCLE_MINUTES", f"{max(1.0, PERIODE_S / 60):g}")}


def signaler_vie(ouvrir=urllib.request.urlopen) -> bool:
    """Signal de vie Healthchecks (``HC_PING_URL``). Sans adresse : rien. Jamais d'exception, l'adresse n'est pas journalisée."""
    url = os.environ.get("HC_PING_URL", "").strip()
    if not url:
        return False
    try:
        with ouvrir(urllib.request.Request(url, headers={"User-Agent": "cotes-value"}), timeout=10):
            return True
    except (OSError, ValueError):
        journal("signal Healthchecks en échec")
        return False


def un_cycle(donnees: Path, env: dict) -> bool:
    """True si le cycle de collecte a réussi (les alertes Pushover n'en décident pas)."""
    py = sys.executable
    # Alertes envoyées dans le processus du cycle, juste après la sauvegarde (02/12/2026, ~8 s de gagnées). Cycle en
    # échec (il a pu tomber avant) : les alertes sont relancées à part, comme avant ; les déjà envoyées ne repartent pas.
    # Heure de lancement : le cycle note la durée de démarrage de Python et des imports (journal « phases »).
    env = {**env, "CYCLE_LANCE_A": f"{time.time():.3f}"}
    reussi = executer([py, "-m", "cotes", "cycle", "--reglement", "non", "--sans-site", "--donnees", str(donnees),
              "--site", str(RACINE / "site"), "--reprise", env["REPRISE_CHEMIN"],
              "--alertes", "notifications-rapides.json"], timeout=420, env=env)
    if not reussi and not _arret:
        executer([py, "-m", "cotes", "alertes", "--donnees", str(donnees),
                  "--flux", "notifications-rapides.json"], timeout=120, env=env)
    return reussi


def suite_publication(donnees: Path, env: dict, jeton: str, branche: str, vivant: bool) -> None:
    """Après un push réussi : jours terminés de references/ en release (comme sur GitHub, cotes/depot/references.py),
    signal de vie si un cycle a réussi, publication du site."""
    executer([sys.executable, "-m", "cotes", "references", "--publier", "--donnees", str(donnees)], timeout=300,
             env={**env, "GH_TOKEN": jeton, "DEPOT": DEPOT})
    if vivant:
        signaler_vie()
    declencher_site(jeton, branche)


class Publication:
    """Push et suite de la publication dans un fil, un seul à la fois : le cycle suivant part sans les attendre (6 à 8 s
    toutes les ~6 min, audit du 02/12/2026). Ce fil ne réécrit jamais l'arbre de travail : un push refusé (écriture
    faite ailleurs) est repris entre deux cycles par ``reprendre`` (rebase, puis nouvel essai)."""

    def __init__(self, horloge=time.monotonic):
        self.horloge = horloge
        self.dernier_ok = horloge()
        self.a_reprendre = False
        self.fil: threading.Thread | None = None

    def occupe(self) -> bool:
        return self.fil is not None and self.fil.is_alive()

    def attendre(self, delai: float | None = None) -> None:
        if self.fil is not None:
            self.fil.join(delai)

    def reussi(self) -> None:
        self.dernier_ok, self.a_reprendre = self.horloge(), False

    def lancer(self, donnees: Path, env: dict, jeton: str, branche: str, vivant: bool) -> None:
        self.attendre()

        def tache():
            try:
                if git("push", "-q", "origin", "donnees", cwd=donnees, timeout=300):
                    self.reussi()
                    suite_publication(donnees, env, jeton, branche, vivant)
                else:
                    self.a_reprendre = True
            except Exception as e:  # noqa: BLE001 - le fil ne doit jamais emporter la boucle
                self.a_reprendre = True
                journal(f"publication en fond : {type(e).__name__}")

        self.fil = threading.Thread(target=tache, name="publication", daemon=True)
        self.fil.start()

    def reprendre(self, donnees: Path, env: dict, jeton: str, branche: str, vivant: bool, ceder: bool) -> bool:
        """Entre deux cycles : push refusé en fond, rebase et nouvel essai (``pousser``)."""
        if self.occupe() or not pousser(donnees, ceder=ceder):
            return False
        self.reussi()
        suite_publication(donnees, env, jeton, branche, vivant)
        return True


def publier(donnees: Path, env: dict, jeton: str, branche: str, cycles: int, vivant: bool = False,
            actif: bool = True, ceder: bool = False, fond: Publication | None = None) -> bool:
    """``vivant`` : au moins un cycle réussi depuis le dernier enregistrement ; le signal de vie part alors après le push.
    ``fond`` : commit ici, push et suite dans le fil de publication. ``actif`` : faux si aucun cycle n'a réussi depuis
    ``CYCLE_FRAIS_S`` (GitHub reprend au lieu d'attendre un serveur qui tourne à vide)."""
    py = sys.executable
    if not _arret:                         # arrêt demandé : pas de règlement (jusqu'à 25 min) avant de rendre la main
        executer([py, "-m", "cotes", "reglement", "--reglement", "auto", "--sans-site",
                  "--donnees", str(donnees), "--site", str(RACINE / "site")], timeout=1500, env=env)
    ecrire_battement(donnees, datetime.now(timezone.utc), actif, cycles)
    message = f"Serveur {datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"
    if fond is not None:
        fond.attendre()
        if not enregistrer(donnees, message, pousser_aussi=False):
            journal("commit de « donnees » en échec : nouvel essai au prochain enregistrement")
            return False
        fond.lancer(donnees, env, jeton, branche, vivant)
        return True
    if not enregistrer(donnees, message, ceder=ceder):
        journal("push de « donnees » en échec : nouvel essai au prochain enregistrement")
        return False
    if _PUBLICATION is not None:
        _PUBLICATION.reussi()
    suite_publication(donnees, env, jeton, branche, vivant)
    return True


ALLEGER_S = 24 * 3600


def alleger(donnees: Path) -> bool:
    """Une fois par jour, tout étant poussé : la copie locale ne garde que le dernier commit (paris.json et le fichier
    du jour, réécrits toutes les 5 min, laissaient 1 à 1,5 Go d'objets par jour ; audit du 02/12/2026)."""
    if not git("fetch", "-q", "--depth", "1", "origin", "donnees", cwd=donnees, timeout=300):
        return False
    tete, distante = sortie_git("rev-parse", "HEAD", cwd=donnees), sortie_git("rev-parse", "FETCH_HEAD", cwd=donnees)
    if not tete or tete != distante:       # quelque chose n'est pas encore poussé : on ne touche à rien
        return False
    git("reflog", "expire", "--expire=now", "--all", cwd=donnees)
    return git("gc", "-q", "--prune=now", cwd=donnees, timeout=900)


def _arreter(*_):
    global _arret
    _arret = True


def main() -> int:
    jeton = os.environ.get("GITHUB_TOKEN", "").strip()
    if not jeton:
        journal("GITHUB_TOKEN absent : voir docs/serveur-direct.md")
        return 2
    donnees = RACINE / "donnees"
    branche = os.environ.get("BRANCHE_CODE") or subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=RACINE, capture_output=True, text=True).stdout.strip()
    signal.signal(signal.SIGTERM, _arreter)
    signal.signal(signal.SIGINT, _arreter)
    if not preparer(donnees, jeton):
        journal("clone de « donnees » impossible")
        return 1
    env = environnement(donnees)
    jour = rafraichir_extraction(donnees, datetime.now(timezone.utc), None)
    tirer(donnees, ceder=True)            # GitHub a tourné pendant l'arrêt : ses données font foi
    ecrire_battement(donnees, datetime.now(timezone.utc))
    enregistrer(donnees, "Serveur en direct : démarrage")         # GitHub cesse de relancer sa chaîne
    attendre_github(jeton)
    tirer(donnees, ceder=True)
    journal(f"démarrage : cycle toutes les {PERIODE_S:g} s, enregistrement toutes les {PUBLICATION_S:g} s")
    global _PUBLICATION
    pub = _PUBLICATION = Publication()
    cycles, reussis = 0, 0
    derniere_publication = derniere_maj = dernier_cycle_ok = time.monotonic()
    dernier_cycle_complet = 0.0            # premier cycle complet dès le démarrage, puis toutes les CYCLE_COMPLET_S
    dernier_allegement = time.monotonic()
    suspendu = False
    flux = None
    fin_cycle = None                 # fin du dernier cycle : durée hors cycle du tour (journal « phases » du suivant)
    while not _arret:
        t0 = time.monotonic()
        flux = flux_polymarket(flux)
        try:
            jour = rafraichir_extraction(donnees, datetime.now(timezone.utc), jour)
            bail = time.monotonic() - pub.dernier_ok > BAIL_S
            if pub.a_reprendre and not pub.occupe() and pub.reprendre(donnees, env, jeton, branche, reussis > 0, bail):
                reussis, bail = 0, False
            if bail:
                # Push en échec depuis 14 min : GitHub reprend à 15 min. Plus de cycle ni d'alerte (doublons, données
                # divergentes) ; le serveur réessaie d'enregistrer, en cédant à GitHub s'il a écrit entre-temps.
                if not suspendu:
                    journal(f"push en échec depuis plus de {BAIL_S // 60:g} min : cycles suspendus, GitHub reprend")
                    suspendu = True
                if not pub.occupe() and publier(donnees, env, jeton, branche, cycles, actif=False, ceder=True):
                    journal("push rétabli : attente de la fin des cycles GitHub, puis reprise")
                    attendre_github(jeton)
                    tirer(donnees, ceder=True)
                    suspendu = False
            else:
                complet = dernier_cycle_complet == 0.0 or (time.monotonic() - dernier_cycle_complet >= CYCLE_COMPLET_S)
                hors = {} if fin_cycle is None else {"HORS_CYCLE_PRECEDENT_S": f"{time.monotonic() - fin_cycle:.1f}"}
                cadence = {"CYCLE_RAPIDE": "non" if complet else "oui"}
                reussi = un_cycle(donnees, {**env, **hors, **cadence})
                fin_cycle = time.monotonic()
                if complet:
                    dernier_cycle_complet = fin_cycle
                reussis += reussi
                cycles += 1
                if reussi:
                    dernier_cycle_ok = time.monotonic()
                if _arret:
                    break
                if time.monotonic() - derniere_publication >= PUBLICATION_S:
                    actif = time.monotonic() - dernier_cycle_ok < CYCLE_FRAIS_S
                    if publier(donnees, env, jeton, branche, cycles, vivant=reussis > 0, actif=actif, fond=pub):
                        reussis = 0
                    derniere_publication = time.monotonic()
            if (time.monotonic() - dernier_allegement >= ALLEGER_S and not pub.occupe() and not pub.a_reprendre
                    and not _arret):
                dernier_allegement = time.monotonic()
                if alleger(donnees):
                    journal("« donnees » allégé : seul le dernier commit est gardé en local")
            if time.monotonic() - derniere_maj >= MAJ_CODE_S and not _arret:
                derniere_maj = time.monotonic()
                if code_a_change():
                    journal("nouveau code : enregistrement puis redémarrage")
                    pub.attendre(120)
                    publier(donnees, env, jeton, branche, cycles)
                    if flux is not None:
                        flux.terminate()
                    return 0                                     # systemd relance sur le nouveau code
        except Exception as e:  # noqa: BLE001 - la boucle ne tombe jamais
            journal(f"erreur inattendue : {type(e).__name__}: {e}")
        reste = PERIODE_S - (time.monotonic() - t0)
        while reste > 0 and not _arret:
            time.sleep(min(reste, 5))
            reste -= 5
    if flux is not None:
        flux.terminate()
    journal("arrêt demandé : la main est rendue à GitHub")
    pub.attendre(60)
    ecrire_battement(donnees, datetime.now(timezone.utc), actif=False, cycles=cycles)
    # un seul essai court : systemd tue le service au bout de 300 s (un SIGKILL en plein commit laisse un verrou)
    enregistrer(donnees, "Serveur en direct : arrêt", essais=1, delai_push=90)
    return 0


def attendre_github(jeton: str) -> None:
    """Attend la fin d'un cycle ou d'un règlement GitHub en cours (au plus ``ATTENTE_GITHUB_MAX_S``)."""
    debut = time.monotonic()
    while github_ecrit_encore(jeton) and time.monotonic() - debut < ATTENTE_GITHUB_MAX_S and not _arret:
        journal("cycle GitHub en cours : attente de sa fin")
        time.sleep(20)

if __name__ == "__main__":
    raise SystemExit(main())
