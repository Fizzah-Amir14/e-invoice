from playwright.sync_api import sync_playwright

from src.dataset import load_examples
from src.render import LAYOUTS, browser_channel, make_env
from src.splits import HELD_OUT, SEEN, SPLITS, build_split


def test_held_out_layouts_never_used_for_development():
    dev_layouts = set(SPLITS["dev"]["layouts"]) | set(SPLITS["test_seen"]["layouts"])
    assert not dev_layouts & set(SPLITS["test_heldout"]["layouts"])


def test_every_split_layout_exists():
    assert set(SEEN) | set(HELD_OUT) <= set(LAYOUTS)


def test_splits_use_different_seeds_and_prefixes():
    seeds = [cfg["seed"] for cfg in SPLITS.values()]
    prefixes = [cfg["prefix"] for cfg in SPLITS.values()]
    assert len(set(seeds)) == len(seeds)
    assert len(set(prefixes)) == len(prefixes)


def _build(tmp_path, name="test_heldout", n=4):
    cfg = {**SPLITS[name], "n": n}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=browser_channel())
        info = build_split(name, cfg, browser.new_page(), make_env(), root=tmp_path)
        browser.close()
    return info


def test_split_is_reproducible(tmp_path):
    first = _build(tmp_path / "a")
    second = _build(tmp_path / "b")
    assert first["sha256"] == second["sha256"]


def test_split_loads_with_its_layouts(tmp_path):
    _build(tmp_path)
    examples = load_examples(tmp_path / "test_heldout")
    assert len(examples) == 4
    assert {e.layout for e in examples} == set(HELD_OUT)
    assert all(e.id.startswith("th_") for e in examples)