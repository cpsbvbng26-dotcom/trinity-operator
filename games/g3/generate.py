#!/usr/bin/env python3
"""Write exact certificates for Theorem R8 of the golden-window paper (the game G3).

    python3 games/g3/generate.py              # the nine discount factors of Theorem R8(2)
    python3 games/g3/generate.py 3/5 7/10      # any rational discount factors in [1/2, 1/sqrt 2]
    python3 games/g3/generate.py --check       # regenerate in memory; fail if a written file differs

For each discount factor delta it writes games/g3/certificates/delta-<p>-<q>.json with

  * the candidate set P23(delta): its points and the inequalities of its facets;
  * part 1 (self-generation): for every point, an action profile, the continuation value as a
    convex combination of the points, and the incentive constraints it meets;
  * part 2 (maximality): for every facet not already known to hold on E(delta) and every action
    profile, either a dual vector of the linear programme that bounds the facet value, or an
    infeasibility certificate that does not depend on the unknown facet values.

Everything is computed in exact rational arithmetic (fractions.Fraction) with a small simplex
method; nothing is rounded. The checker, games/g3/check.py, is written separately and does not
import this file. The model follows the paper: payoffs in the normalised coordinates of the game
G3, profile a in {0,1}^3 (1 = cooperate), stage payoff a, phi_i(y) = -y_i + y_j + y_k, and a
cooperator's incentive constraint phi_i(y) >= (1 - delta) / delta.
"""
import itertools
import json
import os
import sys
from fractions import Fraction as Fr

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "certificates")
DELTAS = ["51/100", "11/20", "3/5", "5/8", "13/20", "2/3", "69/100", "7/10", "707/1000"]
PHI = [[-1, 1, 1], [1, -1, 1], [1, 1, -1]]


# ------------------------------------------------------------------ the candidate set

def points(d):
    e = 1 - d
    V = {(Fr(1), Fr(1), Fr(1)), (Fr(0), Fr(0), Fr(0))}
    for b in [(e, Fr(1), Fr(1)), (d, Fr(1), e), (1 - e * e, d * e, d), (d * d + e, d * d + e / 2, e / 2)]:
        for p in itertools.permutations(range(3)):
            V.add(tuple(b[p[k]] for k in range(3)))
    return sorted(V)


def cross(u, v):
    return (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])


def facets(V):
    F = {}
    for A, B, C in itertools.combinations(V, 3):
        n = cross(tuple(B[i] - A[i] for i in range(3)), tuple(C[i] - A[i] for i in range(3)))
        if n == (0, 0, 0):
            continue
        h = sum(n[i] * A[i] for i in range(3))
        s = [sum(n[i] * P[i] for i in range(3)) - h for P in V]
        if all(x <= 0 for x in s):
            pass
        elif all(x >= 0 for x in s):
            n = tuple(-t for t in n)
            h = -h
        else:
            continue
        m = abs(next(t for t in n if t != 0))
        F[(tuple(t / m for t in n), h / m)] = True
    return sorted(F)


def known_kind(n, h, d):
    n = list(n)
    if any(n == [-t for t in PHI[i]] for i in range(3)) and h == 0:
        return "individually rational"
    if sorted(n) == [0, 0, 1] and h == 1:
        return "payoff at most 1"
    if sorted(n) == [-1, 0, 1] and h == d:
        return "gap at most delta"
    return None


# ------------------------------------------------------------------ an exact simplex method

def simplex(A, b, c):
    """Minimise c.x subject to A x = b, x >= 0, exactly. Returns x, or None if infeasible.
    Two phases, Bland's rule; rows with negative right-hand side are negated first."""
    m, n = len(A), len(A[0])
    A = [row[:] for row in A]
    b = b[:]
    for i in range(m):
        if b[i] < 0:
            A[i] = [-t for t in A[i]]
            b[i] = -b[i]
    # phase 1 with artificial variables n .. n+m-1
    T = [A[i] + [Fr(1) if j == i else Fr(0) for j in range(m)] + [b[i]] for i in range(m)]
    basis = [n + i for i in range(m)]

    def pivot(r, col):
        p = T[r][col]
        T[r] = [t / p for t in T[r]]
        for i in range(m):
            if i != r and T[i][col] != 0:
                f = T[i][col]
                T[i] = [T[i][j] - f * T[r][j] for j in range(len(T[r]))]
        basis[r] = col

    def run(cost, allowed):
        while True:
            z = [sum(cost[basis[i]] * T[i][j] for i in range(m)) - cost[j] for j in range(len(T[0]) - 1)]
            enter = next((j for j in range(len(z)) if j in allowed and z[j] > 0), None)
            if enter is None:
                return True
            rows = [(T[i][-1] / T[i][enter], basis[i], i) for i in range(m) if T[i][enter] > 0]
            if not rows:
                return False  # unbounded
            r = min(rows)[2]
            pivot(r, enter)

    total = n + m
    cost1 = [Fr(0)] * n + [Fr(1)] * m
    run(cost1, set(range(total)))
    if sum(T[i][-1] for i in range(m) if basis[i] >= n) != 0:
        return None
    # drive artificial variables out of the basis where possible
    for r in range(m):
        if basis[r] >= n:
            col = next((j for j in range(n) if T[r][j] != 0), None)
            if col is not None:
                pivot(r, col)
    cost2 = list(c) + [Fr(0)] * m
    if not run(cost2, set(range(n))):
        return "unbounded"
    x = [Fr(0)] * n
    for i in range(m):
        if basis[i] < n:
            x[basis[i]] = T[i][-1]
    return x


# ------------------------------------------------------------------ certificates

def rows_for(F, a, d):
    """The constraints on a continuation value y for profile a, as (normal, right-hand side at M = h).
    Order: the facets, y_i <= 1, -y_i <= 0, then -phi_i(y) <= -(1-d)/d for each cooperator i."""
    eps = (1 - d) / d
    R = [(list(n), h) for n, h in F]
    R += [([Fr(1) if j == i else Fr(0) for j in range(3)], Fr(1)) for i in range(3)]
    R += [([Fr(-1) if j == i else Fr(0) for j in range(3)], Fr(0)) for i in range(3)]
    R += [([Fr(-t) for t in PHI[i]], -eps) for i in range(3) if a[i] == 1]
    return R


def self_generation(V, d):
    eps = (1 - d) / d
    out = []
    for x in V:
        found = None
        for a in itertools.product([0, 1], repeat=3):
            y = [(x[i] - (1 - d) * a[i]) / d for i in range(3)]
            if any(sum(PHI[i][j] * y[j] for j in range(3)) < eps for i in range(3) if a[i] == 1):
                continue
            A = [[v[t] for v in V] for t in range(3)] + [[Fr(1)] * len(V)]
            w = simplex(A, y + [Fr(1)], [Fr(0)] * len(V))
            if isinstance(w, list):
                found = {"point": [str(t) for t in x], "profile": list(a), "weights": [str(t) for t in w]}
                break
        if found is None:
            raise SystemExit("delta %s: point %s is not generated" % (d, x))
        out.append(found)
    return out


def maximality(F, kinds, d):
    U = [k for k in range(len(F)) if kinds[k] is None]
    out = []
    for k in U:
        lam, hk = list(F[k][0]), F[k][1]
        for a in itertools.product([0, 1], repeat=3):
            R = rows_for(F, a, d)
            m = len(R)
            # dual vector: mu >= 0, sum mu_c A_c = lam, sum mu_c b_c + s = (h_k - (1-d) lam.a) / d,
            # minimising the weight on the unknown facets
            target = (hk - (1 - d) * sum(lam[t] * a[t] for t in range(3))) / d
            A = [[R[c][0][t] for c in range(m)] + [Fr(0)] for t in range(3)]
            A.append([R[c][1] for c in range(m)] + [Fr(1)])
            cost = [Fr(1) if c in U else Fr(0) for c in range(m)] + [Fr(0)]
            mu = simplex(A, lam + [target], cost)
            if isinstance(mu, list):
                out.append({"facet": k, "profile": list(a), "dual": [str(t) for t in mu[:m]]})
                continue
            # infeasibility that does not depend on the unknown facets: z >= 0, z = 0 on them,
            # sum z_c A_c = 0, sum z_c b_c = -1
            keep = [c for c in range(m) if c not in U]
            A = [[R[c][0][t] for c in keep] for t in range(3)] + [[R[c][1] for c in keep]]
            z = simplex(A, [Fr(0), Fr(0), Fr(0), Fr(-1)], [Fr(0)] * len(keep))
            if not isinstance(z, list):
                raise SystemExit("delta %s: no certificate for facet %d and profile %s" % (d, k, a))
            full = [Fr(0)] * m
            for c, v in zip(keep, z):
                full[c] = v
            out.append({"facet": k, "profile": list(a), "farkas": [str(t) for t in full]})
    return out


def certificate(s):
    d = Fr(s)
    V = points(d)
    F = facets(V)
    kinds = [known_kind(n, h, d) for n, h in F]
    return {
        "delta": str(d),
        "model": "games/g3/generate.py (docstring); Theorem R8 of hexagon:2612.04870",
        "points": [[str(t) for t in v] for v in V],
        "facets": [{"normal": [str(t) for t in n], "rhs": str(h), "known": kinds[i]} for i, (n, h) in enumerate(F)],
        "self_generation": self_generation(V, d),
        "maximality": maximality(F, kinds, d),
    }


def render(c):
    return json.dumps(c, indent=1) + "\n"


def main(argv):
    if "--check" in argv:
        differ = 0
        for s in DELTAS:
            d = Fr(s)
            path = os.path.join(OUT, "delta-%d-%d.json" % (d.numerator, d.denominator))
            with open(path, encoding="utf-8") as fh:
                same = fh.read() == render(certificate(s))
            print("%s %s" % ("same   " if same else "DIFFERS", os.path.basename(path)))
            differ += not same
        names = sorted(n for n in os.listdir(OUT) if n.endswith(".json"))
        expected = sorted("delta-%d-%d.json" % (Fr(s).numerator, Fr(s).denominator) for s in DELTAS)
        if names != expected:
            print("the files in certificates/ are not exactly the certificates of the listed discount factors")
            differ += 1
        return 1 if differ else 0
    os.makedirs(OUT, exist_ok=True)
    for s in (argv or DELTAS):
        c = certificate(s)
        d = Fr(s)
        path = os.path.join(OUT, "delta-%d-%d.json" % (d.numerator, d.denominator))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(render(c))
        n_dual = sum(1 for e in c["maximality"] if "dual" in e)
        print("delta %-9s points %d  facets %d (unknown %d)  dual %d  farkas %d  -> %s" % (
            s, len(c["points"]), len(c["facets"]), sum(1 for f in c["facets"] if f["known"] is None),
            n_dual, len(c["maximality"]) - n_dual, os.path.relpath(path, os.path.dirname(os.path.dirname(HERE)))))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
