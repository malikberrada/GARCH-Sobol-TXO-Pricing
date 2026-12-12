"""Immutable design, checks of the existing distribution and seed inventory."""
import csv
from hashlib import sha256
from importlib import metadata
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PLAN_HASH = "de373c1d379aef3aeb0f544e59ac3ca1d769b33974701d82135ad565a82bf3e9"
COMPACT = "76515354fa12e772f80f870e96e284da3e31af03b2009c92987508bdfa61df6a"


def digest(p):
    return sha256(Path(p).read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_plan():
    path = HERE / "protocol.json"
    require(digest(path) == PLAN_HASH, "Le protocole a changé.")
    return json.loads(path.read_bytes())


P = read_plan()
TS = P["primary_steps"] + P["extension_steps"]
K = np.array(P["strikes_over_forward"], dtype=float)
NAMES = [c[0] for c in P["cases"]]
METHODS = P["methods"]
PAIR, FULL = METHODS[:2]
B = P["timing"]
KEYS = [f"k{i+1}" for i in range(len(K))]


def write_csv(path, rows):
    with Path(path).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+"\n",
                          encoding="utf-8", newline="\n")


def slot(t, r):
    return B["seed_base"] + (TS.index(t)*B["rounds"] + r)*B["stride"]


def audit_seeds():
    from better_garch.convergence import REFSEEDS, SEEDS, scenarios
    from better_garch.validation7 import GROUPS, K as previous_k
    old = (set(SEEDS) | set(GROUPS["additional"]) | set(REFSEEDS) |
           {x+100000 for x in REFSEEDS} |
           {131, 491, 1373, 9173, 313, 291, 7, 33, 7841, 1069, 15217, 45053})
    new = P["test_seeds"] + [s for group in P["ref_seeds"].values() for s in group]
    new += B["warm_seeds"] + [P["bootstrap"]["seed"]]
    start, stop = B["seed_base"], slot(TS[-1], B["rounds"]-1)+B["stride"]
    require(len(set(new)) == len(new) and not old.intersection(new), "Collision de graines")
    require(max(set(new) | old) < start < stop < 2**32 and min(new) >= 0, "Plages superposées")
    require(not set(K).intersection(previous_k), "Grille historique réutilisée")
    parents = set(SEEDS) | set(GROUPS["additional"]) | set(REFSEEDS)
    # Exact downstream seeded Sobol streams on the locked fixed-budget study.
    def inner(parents):
        return [int(x) for s in parents for x in np.random.SeedSequence(s).generate_state(16)]
    old_children = set(inner(parents))
    fresh = inner(P["test_seeds"]+P["ref_seeds"][PAIR]+P["ref_seeds"][FULL])
    require(len(fresh)==len(set(fresh)) and not set(fresh).intersection(old | old_children | set(new)),
            "Collision dans les sous-graines du test à budget fixe")
    for a in parameters():
        require(not any(np.array_equal(a, b) for _, _, b in scenarios()), "État historique")
    return {"fixed_test_scrambles":len(P["test_seeds"]), "checked_child_seeds":len(fresh),
            "new_strikes":len(K), "new_states":len(NAMES), "timing_seed_range":[start,stop-1]}


def parameters():
    from better_garch.components import component_vector, parent_dynamics, VarianceComponents
    from better_garch.component_api import load_components
    from better_garch.study import unconditional
    dyn = parent_dynamics()
    spec = VarianceComponents(**load_components()["chosen"])
    h = unconditional(dyn.physical)
    ans = []
    for _, f, s, u, p, scale in P["cases"]:
        a = component_vector(dyn, spec, h*f, h*s, u)
        a[13], a[15] = p, scale
        ans.append(a)
    return ans


def check_release():
    manifest = ROOT / "SHA256SUMS.json"
    require(digest(manifest) in (P["release_sha256"], COMPACT),
            "Placer jcf070 dans les sources originales Better-GARCH 0.7.0.")
    for rel, expected in json.loads(manifest.read_bytes()).items():
        require(digest(ROOT/rel)==expected, "Entrée 0.7.0 modifiée : "+rel)
    return digest(manifest)


def check_installation():
    from better_garch import v07
    require(metadata.version("better-garch")==v07.__version__=="0.7.0", "Installer la wheel 0.7.0.")
    v07.verify()
    for name in ("engine", "cuda", "stratified", "sobol7", "components", "validation5", "convergence"):
        require(digest(Path(v07.__file__).with_name(name+".py")) ==
                digest(ROOT/"src"/"better_garch"/(name+".py")), "Installation différente : "+name)
    return audit_seeds()
