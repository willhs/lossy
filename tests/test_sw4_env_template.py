"""`.env.sw4.tpl` is the SW4 run's whole key list (research 0048, "Secrets")."""
import importlib.util
from pathlib import Path

REPO = Path(__file__).parent.parent
CHECK = REPO / "docs/research/0048-sw4-dress-rehearsal/check_ready.py"


def _check_ready():
    spec = importlib.util.spec_from_file_location("check_ready_0048", CHECK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_template_holds_exactly_the_keys_sw4_reads():
    cr = _check_ready()
    refs = cr.read_template(str(REPO / ".env.sw4.tpl"))
    assert set(refs) == set(cr.SW4_KEYS)


def test_template_points_at_the_budgie_vault_only():
    refs = _check_ready().read_template(str(REPO / ".env.sw4.tpl"))
    for key, ref in refs.items():
        assert ref == f"op://lossy-budgie/{key}/credential"


def test_template_is_a_subset_of_the_full_template():
    full = _check_ready().read_template(str(REPO / ".env.tpl"))
    sw4 = _check_ready().read_template(str(REPO / ".env.sw4.tpl"))
    assert set(sw4) <= set(full)


def test_read_template_skips_comments_and_blank_lines(tmp_path):
    p = tmp_path / "t.tpl"
    p.write_text("# note\n\nA=op://v/A/credential\n B = op://v/B/credential \n")
    assert _check_ready().read_template(str(p)) == {"A": "op://v/A/credential", "B": "op://v/B/credential"}
