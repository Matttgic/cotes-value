"""Les pauses de réessai et d'espacement des requêtes ne doivent pas ralentir les tests.

Seul `time.sleep` des modules de lecture est neutralisé (chacun reçoit un `time` de remplacement) ;
l'horloge globale, elle, n'est pas touchée : les tests de budgets et de fils gardent leur vrai temps.
Un test qui veut observer les pauses remplace `module.time.sleep` lui-même, comme avant.

Aucun test n'ouvre le WebSocket swarm (OlyBet, Vbet) : `Swarm` lève une erreur. Un test de cycle qui ne remplace pas
`collecter` d'un de ces lecteurs ne joint donc pas le site depuis l'intégration continue (curl_cffi y est installé).
La revérification Unibet avant l'envoi Pushover (cotes/alertes/verif_unibet.py) n'ouvre pas de session non plus : les
alertes partent « non vérifiées », comme avant elle.
"""
import hashlib
import time

import pytest


def pytest_make_parametrize_id(config, val, argname):
    """Identifiant stable pour un gzip passé en paramètre : son en-tête porte l'heure de compression, qui changeait
    l'identifiant d'une collecte à l'autre. Avec pytest-xdist (``-n``), deux processus qui collectaient à des secondes
    différentes ne voyaient plus les mêmes tests et la session s'arrêtait."""
    if isinstance(val, bytes) and len(val) >= 10 and val[:3] == b"\x1f\x8b\x08":
        return "gzip-" + hashlib.sha256(val[:4] + bytes(4) + val[8:]).hexdigest()[:12]
    return None


class _TempsSansPause:
    def __getattr__(self, nom):
        return getattr(time, nom)

    @staticmethod
    def sleep(_secondes):
        return None


class _SwarmInterdit:
    def __init__(self, *args, **kwargs):
        raise ConnectionError("swarm : pas de réseau dans les tests")


@pytest.fixture(autouse=True)
def _sans_swarm_reel(monkeypatch):
    from cotes.direct import olybet
    monkeypatch.setattr(olybet, "Swarm", _SwarmInterdit)


@pytest.fixture(autouse=True)
def _sans_pauses_reelles(monkeypatch):
    from cotes import pinnacle, smarkets
    from cotes.direct import matchbook
    for module in (pinnacle, smarkets, matchbook):
        monkeypatch.setattr(module, "time", _TempsSansPause())



def pytest_configure(config):
    config.addinivalue_line("markers", "regle_betclic: test de la règle Betclic réelle (observé sous 10 % d'écart)")
    config.addinivalue_line("markers", "regle_mise: test de la mise minimale réelle (observé sous 4 € pour 1 000 €)")


@pytest.fixture(scope="session", autouse=True)
def _betclic_bookmaker_quelconque():
    """Les données de test prennent Betclic comme bookmaker quelconque, à petit écart et petite mise. Depuis le 3/12/2026,
    la règle jouée s'applique à tous les paris (Betclic sous 10 %, mise < 4 € : observés) et les sortirait des bilans
    testés. Session entière, pour les constructions partagées par un module. La règle réelle se teste avec
    ``_regle_betclic_reelle``."""
    from cotes import simulation
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(simulation, "BOOKMAKERS_OBSERVES", ())
        mp.setattr(simulation, "MISE_MIN_JEU", 0.0)
        yield


@pytest.fixture(autouse=True)
def _regle_betclic_reelle(request, monkeypatch):
    """Règle Betclic réelle pour test_regle_prise.py et les tests marqués ``regle_betclic`` ; mise minimale réelle pour
    les tests marqués ``regle_mise``."""
    if (request.module.__name__.rsplit(".", 1)[-1] == "test_regle_prise"
            or request.node.get_closest_marker("regle_betclic")):
        from cotes import simulation
        monkeypatch.setattr(simulation, "BOOKMAKERS_OBSERVES", ("Betclic",))
    if request.node.get_closest_marker("regle_mise"):
        from cotes import simulation
        monkeypatch.setattr(simulation, "MISE_MIN_JEU", 4.0)


@pytest.fixture(autouse=True)
def _sans_verif_unibet_reelle(monkeypatch):
    from cotes.alertes import verif_unibet

    def interdit():
        raise ConnectionError("unibet.fr : pas de réseau dans les tests")
    monkeypatch.setattr(verif_unibet, "_session", interdit)
