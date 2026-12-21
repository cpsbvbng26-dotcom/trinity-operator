#!/usr/bin/env python3
"""Check the certificates of Theorem R8 (the game G3) in exact rational arithmetic.

    python3 games/g3/check.py            # every file in games/g3/certificates/
    python3 games/g3/check.py --break    # break each certificate in several ways; each must fail

This file does not import games/g3/generate.py and uses only the standard library. It recomputes
everything it can from the definitions and trusts the certificate file for nothing else.

What a passing certificate proves, for its discount factor delta (with 1/2 <= delta < 1):

  (1) Self-generation. Every point x of P23(delta) is (1 - delta) a + delta y for a profile
      a in {0,1}^3 and a convex combination y of the points, with phi_i(y) >= (1 - delta)/delta
      for every cooperator i of a. With public randomization this gives P23(delta) in E(delta).

  (2) Maximality. Let M_k be the supremum of lambda_k . x over E(delta) for the facet normals
      lambda_k of P23(delta), and eta_k = M_k - h_k, which is >= 0 by (1). Facets of three kinds
      are taken as already valid on E(delta): individual rationality (phi_i >= 0), payoffs at
      most 1, and the gap bound x_j - x_i <= delta (Proposition R9 of the paper). These are
      hypotheses here, proved in the paper, not checked by this file. For every other facet k
      and profile a, a dual vector mu >= 0 of the linear programme that bounds lambda_k . y over
      continuations y gives
          (1 - delta) lambda_k . a + delta mu . b(h) <= h_k,
      and so eta_k <= delta * sum over unknown facets j of mu_j eta_j. A profile may instead
      carry an infeasibility certificate that does not use the unknown facets; such a profile
      has no continuation for any values M. If delta times the largest weight that a dual
      vector puts on the unknown facets is below 1, then eta = 0 and E(delta) is in P23(delta).

  The facet list is recomputed from the points by brute force over triples (every facet of a
  polytope in R^3 is spanned by three of its vertices), so the inequalities cut out exactly the
  convex hull of the points. Together, (1) and (2) give E(delta) = P23(delta).
"""
import copy
import itertools
import json
import os
import sys
from fractions import Fraction as F

HERE = os.path.dirname(os.path.abspath(__file__))
CERTS = os.path.join(HERE, "certificates")
PHI = ((-1, 1, 1), (1, -1, 1), (1, 1, -1))
PROFILES = list(itertools.product((0, 1), repeat=3))


def frac(s):
    if not isinstance(s, str):
        raise ValueError("numbers are written as strings")
    return F(s)


def dot(u, v):
    return sum(x * y for x, y in zip(u, v))


def phi(i, y):
    return dot(PHI[i], y)


def candidate_points(d):
    e = 1 - d
    base = [(e, F(1), F(1)), (d, F(1), e), (1 - e * e, d * e, d), (d * d + e, d * d + e / 2, e / 2)]
    pts = {(F(1), F(1), F(1)), (F(0), F(0), F(0))}
    for b in base:
        for p in itertools.permutations(range(3)):
            pts.add((b[p[0]], b[p[1]], b[p[2]]))
    return pts


def supporting_planes(pts):
    """All planes through three of the points with every point on one side, normalised so that the
    first non-zero coordinate of the outward normal has absolute value 1."""
    out = set()
    P = sorted(pts)
    for A, B, C in itertools.combinations(P, 3):
        u = [B[i] - A[i] for i in range(3)]
        v = [C[i] - A[i] for i in range(3)]
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        if n == [0, 0, 0]:
            continue
        h = dot(n, A)
        side = [dot(n, X) - h for X in P]
        if all(s <= 0 for s in side):
            pass
        elif all(s >= 0 for s in side):
            n, h = [-t for t in n], -h
        else:
            continue
        m = abs(next(t for t in n if t != 0))
        out.add((tuple(t / m for t in n), h / m))
    return out


def known(n, h, d):
    n = list(n)
    if h == 0 and any(n == [-t for t in PHI[i]] for i in range(3)):
        return "individually rational"
    if h == 1 and sorted(n) == [0, 0, 1]:
        return "payoff at most 1"
    if h == d and sorted(n) == [-1, 0, 1]:
        return "gap at most delta"
    return None


def constraint_rows(facets, a, d):
    eps = (1 - d) / d
    rows = [(n, h) for n, h in facets]
    rows += [(tuple(F(1) if j == i else F(0) for j in range(3)), F(1)) for i in range(3)]
    rows += [(tuple(F(-1) if j == i else F(0) for j in range(3)), F(0)) for i in range(3)]
    rows += [(tuple(F(-t) for t in PHI[i]), -eps) for i in range(3) if a[i] == 1]
    return rows


def check(cert):
    """Return a list of problems; empty means the certificate proves E(delta) = P23(delta)."""
    bad = []
    try:
        d = frac(cert["delta"])
    except Exception:
        return ["delta is not a rational number"]
    if not (F(1, 2) <= d < 1):
        return ["delta is outside [1/2, 1)"]
    eps = (1 - d) / d

    # the points, and the facets recomputed from them
    try:
        pts = [tuple(frac(t) for t in p) for p in cert["points"]]
    except Exception:
        return ["a point is not three rational numbers"]
    if set(pts) != candidate_points(d) or len(pts) != len(set(pts)):
        bad.append("the points are not P23(delta)")
    try:
        facets = [(tuple(frac(t) for t in f["normal"]), frac(f["rhs"])) for f in cert["facets"]]
    except Exception:
        return bad + ["a facet is not written as rational numbers"]
    if set(facets) != supporting_planes(candidate_points(d)) or len(facets) != len(set(facets)):
        bad.append("the facets are not those of the convex hull of P23(delta)")
    for f, (n, h) in zip(cert["facets"], facets):
        if f.get("known") != known(n, h, d):
            bad.append("facet %s <= %s is labelled %r" % ([str(t) for t in n], h, f.get("known")))
    unknown = [k for k, (n, h) in enumerate(facets) if known(n, h, d) is None]

    # (1) self-generation
    covered = set()
    for e in cert["self_generation"]:
        try:
            x = tuple(frac(t) for t in e["point"])
            a = tuple(e["profile"])
            w = [frac(t) for t in e["weights"]]
        except Exception:
            bad.append("a self-generation entry cannot be read")
            continue
        if a not in PROFILES or len(w) != len(pts):
            bad.append("self-generation of %s: profile or weights malformed" % (x,))
            continue
        if any(t < 0 for t in w) or sum(w) != 1:
            bad.append("self-generation of %s: the weights are not a convex combination" % (x,))
            continue
        y = tuple(sum(w[v] * pts[v][i] for v in range(len(pts))) for i in range(3))
        if tuple((1 - d) * a[i] + d * y[i] for i in range(3)) != x:
            bad.append("self-generation of %s: x is not (1-delta)a + delta y" % (x,))
        for i in range(3):
            if a[i] == 1 and phi(i, y) < eps:
                bad.append("self-generation of %s: player %d's incentive constraint fails" % (x, i + 1))
        covered.add(x)
    if covered != set(pts):
        bad.append("self-generation does not cover every point")

    # (2) maximality
    seen = set()
    weight = F(0)
    for e in cert["maximality"]:
        try:
            k = e["facet"]
            a = tuple(e["profile"])
        except Exception:
            bad.append("a maximality entry cannot be read")
            continue
        if k not in unknown or a not in PROFILES or (k, a) in seen:
            bad.append("maximality entry for facet %r and profile %r is not expected" % (k, a))
            continue
        seen.add((k, a))
        rows = constraint_rows(facets, a, d)
        lam, hk = facets[k]
        if ("dual" in e) == ("farkas" in e):
            bad.append("facet %d, profile %s: give exactly one of dual and farkas" % (k, a))
            continue
        key = "dual" if "dual" in e else "farkas"
        try:
            v = [frac(t) for t in e[key]]
        except Exception:
            bad.append("facet %d, profile %s: the vector cannot be read" % (k, a))
            continue
        if len(v) != len(rows) or any(t < 0 for t in v):
            bad.append("facet %d, profile %s: the vector has the wrong length or a negative entry" % (k, a))
            continue
        combo = tuple(sum(v[c] * rows[c][0][t] for c in range(len(rows))) for t in range(3))
        rhs = sum(v[c] * rows[c][1] for c in range(len(rows)))
        if key == "dual":
            if combo != lam:
                bad.append("facet %d, profile %s: the dual vector does not reproduce the normal" % (k, a))
            if (1 - d) * dot(lam, a) + d * rhs > hk:
                bad.append("facet %d, profile %s: the bound exceeds the facet value" % (k, a))
            weight = max(weight, sum(v[j] for j in unknown))
        else:
            if any(v[j] != 0 for j in unknown):
                bad.append("facet %d, profile %s: the infeasibility certificate uses an unknown facet" % (k, a))
            if combo != (0, 0, 0) or rhs >= 0:
                bad.append("facet %d, profile %s: the infeasibility certificate is not one" % (k, a))
    if seen != {(k, a) for k in unknown for a in PROFILES}:
        bad.append("maximality does not cover every unknown facet and profile")
    if not d * weight < 1:
        bad.append("delta times the largest weight on the unknown facets is %s, not below 1" % (d * weight))
    return bad


def load_all():
    out = {}
    for name in sorted(os.listdir(CERTS)):
        if name.endswith(".json"):
            with open(os.path.join(CERTS, name), encoding="utf-8") as fh:
                out[name] = json.load(fh)
    return out


def breaks(cert):
    """Ways to spoil a certificate. Each must make check() report a problem."""
    def edit(f):
        c = copy.deepcopy(cert)
        f(c)
        return c
    first_dual = next(i for i, e in enumerate(cert["maximality"]) if "dual" in e)
    nz = next(c for c, t in enumerate(cert["maximality"][first_dual]["dual"]) if F(t) != 0)
    d = F(cert["delta"])
    return [
        ("another discount factor", edit(lambda c: c.__setitem__("delta", str(d + F(1, 1000))))),
        ("a point moved", edit(lambda c: c["points"][3].__setitem__(0, str(F(c["points"][3][0]) + F(1, 100))))),
        ("a facet dropped", edit(lambda c: c["facets"].pop())),
        ("a facet value raised", edit(lambda c: c["facets"][0].__setitem__("rhs", str(F(c["facets"][0]["rhs"]) + 1)))),
        ("an unknown facet labelled known", edit(lambda c: next(f for f in c["facets"] if f["known"] is None).__setitem__("known", "gap at most delta"))),
        ("a weight changed", edit(lambda c: c["self_generation"][2]["weights"].__setitem__(0, str(F(c["self_generation"][2]["weights"][0]) + F(1, 7))))),
        ("a profile changed", edit(lambda c: c["self_generation"][4].__setitem__("profile", [1 - t for t in c["self_generation"][4]["profile"]]))),
        ("a point left ungenerated", edit(lambda c: c["self_generation"].pop())),
        ("a dual entry changed", edit(lambda c: c["maximality"][first_dual]["dual"].__setitem__(nz, str(F(c["maximality"][first_dual]["dual"][nz]) * 2)))),
        ("a dual entry made negative", edit(lambda c: c["maximality"][first_dual]["dual"].__setitem__(nz, "-1"))),
        ("a maximality entry dropped", edit(lambda c: c["maximality"].pop())),
        ("a dual turned into an infeasibility certificate", edit(lambda c: c["maximality"][first_dual].__setitem__("farkas", c["maximality"][first_dual].pop("dual")))),
    ]


# The nine discount factors of part (2) of the theorem, as printed in the paper.
THEOREM = ("51/100", "11/20", "3/5", "5/8", "13/20", "2/3", "69/100", "7/10", "707/1000")
WORDS = {8: "8", 9: "nine", 12: "12", 23: "23", 24: "24", 96: "96"}


def readme_problems(certs):
    """The counts that README.md states, recomputed from the certificates and from breaks()."""
    with open(os.path.join(HERE, "README.md"), encoding="utf-8") as fh:
        text = " ".join(fh.read().split())
    bad = []
    deltas = [F(c["delta"]) for c in certs.values()]
    if sorted(deltas) != sorted(F(s) for s in THEOREM):
        bad.append("the certificates are not exactly the nine discount factors of the theorem")
    listed = ", ".join(THEOREM[:-1]) + " and " + THEOREM[-1]
    if listed not in text:
        bad.append("README does not list the discount factors of the theorem in order")
    first = next(iter(certs.values()))
    unknown = sum(1 for f in first["facets"] if f["known"] is None)
    ways = len(breaks(first))
    weights = set()
    for c in certs.values():
        unk = [k for k, f in enumerate(c["facets"]) if f["known"] is None]
        weights |= {sum(F(e["dual"][j]) for j in unk) for e in c["maximality"] if "dual" in e}
        farkas = sum(1 for e in c["maximality"] if "farkas" in e)
        if farkas:
            bad.append("README says no certificate uses an infeasibility certificate, but %d do" % farkas)
        if len(c["points"]) != len(first["points"]) or len(c["facets"]) != len(first["facets"]):
            bad.append("the numbers of points and facets differ between certificates")
    claims = [
        ("%s discount factors" % WORDS.get(len(certs), len(certs)), "the number of certificates"),
        ("this gives %d points and %d facets" % (len(first["points"]), len(first["facets"])), "points and facets"),
        ("%d of the %d facets" % (len(first["facets"]) - unknown, len(first["facets"])), "the known facets"),
        ("other %d facets and each of the %d profiles" % (unknown, len(PROFILES)), "the other facets"),
        ("all %d pairs of a facet and a profile" % (unknown * len(PROFILES)), "the pairs"),
        ("spoil each certificate in %d ways" % ways, "the ways to break"),
        ("spoils each certificate in %d ways" % ways, "the ways to break"),
    ]
    for phrase, what in claims:
        if phrase not in text:
            bad.append("README does not state %s as computed: %r" % (what, phrase))
    if max(weights) != 1 or "exactly 1 at every value" not in text:
        bad.append("README says the largest weight is exactly 1; it is %s" % max(weights))
    return bad


def main(argv):
    certs = load_all()
    if not certs:
        print("no certificates in", os.path.relpath(CERTS))
        return 1
    readme = readme_problems(certs)
    for b in readme:
        print("FAIL README: " + b)
    failed = 0
    if "--break" in argv:
        for name, cert in certs.items():
            if check(cert):
                print("FAIL %s does not pass before breaking" % name)
                failed += 1
                continue
            missed = [label for label, spoiled in breaks(cert) if not check(spoiled)]
            for label in missed:
                print("MISSED %s: %s" % (name, label))
            failed += len(missed)
            print("%s: %d ways to break it, %d caught" % (name, len(breaks(cert)), len(breaks(cert)) - len(missed)))
        print("broken certificates not caught: %d" % failed)
        return 1 if failed or readme else 0
    for name, cert in certs.items():
        bad = check(cert)
        if bad:
            failed += 1
            print("FAIL %s" % name)
            for b in bad[:8]:
                print("     " + b)
        else:
            print("ok   %s: E(delta) = P23(delta) for delta = %s" % (name, cert["delta"]))
    print("%d certificates, %d failed; README problems: %d" % (len(certs), failed, len(readme)))
    return 1 if failed or readme else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
