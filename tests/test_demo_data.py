"""Le jeu de démonstration doit toujours rester valide (il passe par les mêmes règles métier)."""

import importlib.util
from pathlib import Path


def _load_demo_module():
    path = Path(__file__).resolve().parent.parent / "tools" / "demo_data.py"
    spec = importlib.util.spec_from_file_location("demo_data", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_demo_data_seeds_a_coherent_inventory(services):
    _load_demo_module().seed(services)
    dashboard = services.stats.dashboard()
    assert (dashboard.sites, dashboard.networks, dashboard.equipment) == (3, 4, 11)
    assert len(dashboard.scan_history) == 6
    assert len(services.interventions.list()) == 5
    albi = next(s for s in services.sites.list() if s.code == "ALB")
    assert len(services.topology.links_for_site(albi.id)) == 5
