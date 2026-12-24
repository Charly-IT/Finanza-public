"""États du marché crypto : modèle de Markov caché à quatre états, et portefeuille fictif qui suit une règle par état.

Quatre états : « monte », « baisse », « stagne », « explose » (les prix se resserrent avant une cassure). Pour chaque crypto, le
modèle apprend sur les bougies passées, puis donne à chaque nouvelle bougie la probabilité de chaque état, sans jamais regarder
les suivantes. Rien n'est joué sous le seuil de confiance.

Règle par état :
- monte   : acheter un repli ;
- baisse  : vendre à découvert un rebond ;
- stagne  : jouer le retour au milieu quand le cours touche un bord de sa fourchette ;
- explose : suivre la cassure de la fourchette.
Protection à 1,2 ATR, mise plafonnée à 20 % du capital, une seule position par crypto, aucun levier. Quand plusieurs signaux tombent
ensemble, les plus sûrs passent d'abord ; une fois le capital engagé, les autres sont suivis à blanc.

Tout est fictif : aucun ordre n'est envoyé, aucun compte n'est relié. Hypothèses, choisies du côté prudent :
- entrée à l'ouverture de la bougie qui suit le signal ; si protection et objectif tombent dans la même bougie, la protection compte ;
- frais et glissement comptés à l'entrée et à la sortie ; le financement des positions n'est pas compté.
Deux façons de miser : « fixe » (20 % du capital à chaque signal) ou « kelly » (selon les résultats déjà connus de la règle). Avec
Kelly, sans avantage mesuré, la mise vaut zéro : le signal est suivi à blanc, pour continuer à mesurer.

Écrit sans bibliothèque de calcul : l'installateur reste léger. Les boucles sont déroulées à la main, c'est voulu."""
from __future__ import annotations

import math
import time
from typing import Optional

STATES = ("monte", "baisse", "stagne", "explose")
SEUIL = 0.80                 # probabilité minimale pour agir
STOP_ATR = 1.2               # protection, en multiples de l'ATR
OBJECTIF_ATR = {"monte": 1.8, "baisse": 1.8, "stagne": 1.2, "explose": 2.4}
MISE_MAX = 0.20              # part maximale du capital sur une position
FRAIS = 0.00045              # frais d'un ordre immédiat sur Hyperliquid, par passage
GLISSEMENT = 0.0002          # écart d'exécution supposé, par passage
DUREE_MAX = 48               # bougies avant de sortir quoi qu'il arrive
RANGE_N = 20                 # bougies de la fourchette
CHAUFFE = 120                # bougies nécessaires avant la première observation fiable
APPRENTISSAGE = 1500         # bougies utilisées pour apprendre
REAPPREND = 1000             # bougies entre deux apprentissages
POIDS = 0.3                  # deux bougies voisines disent presque la même chose : chacune ne compte que pour une part
MIN_ESSAIS = 30              # essais avant de croire une statistique
MEMOIRE = 400                # derniers essais gardés par état
COURBE_MAX = 400             # points gardés sur la courbe du capital
SOUFFLE = 0.02               # pause entre deux calculs lourds : l'app reste fluide pendant l'apprentissage


# ---------- observations ----------
def _ema(x: list, n: int) -> list:
    k, v, out = 2 / (n + 1), x[0], []
    for xi in x:
        v += k * (xi - v)
        out.append(v)
    return out


def prepare(bars: list) -> dict:
    """bars : [[t_ms, o, h, l, c, v], …] closes, de la plus ancienne à la plus récente."""
    t, o, h, l, c = ([float(b[i]) for b in bars] for i in range(5))
    prev = [c[0]] + c[:-1]
    tr = [max(b - a, abs(b - p), abs(a - p)) for a, b, p in zip(l, h, prev)]
    atr = _ema(tr, 27)                                   # même lissage qu'un ATR de Wilder à 14 bougies
    rel = [x / p for x, p in zip(tr, prev)]
    vc, vl = _ema(rel, 10), _ema(rel, 100)
    r = [math.log(x / p) for x, p in zip(c, prev)]
    sd = [math.sqrt(max(x, 1e-14)) for x in _ema([x * x for x in r], 100)]
    k, cum, s = 6, [], 0.0
    for x in r:
        s += x
        cum.append(s)
    rk = math.sqrt(k)
    mom = [0.0 if i < k else (cum[i] - cum[i - k]) / (sd[i] * rk) for i in range(len(c))]          # élan, en écarts-types
    ef, es = _ema(c, 8), _ema(c, 34)
    obs = [(min(4.0, max(-4.0, m)), min(5.0, max(-5.0, (a - b) / max(z, 1e-12))),                  # tendance, en ATR
            min(1.5, max(-1.5, math.log(max(x, 1e-12) / max(y, 1e-12)))))                          # sous zéro : le marché se resserre
           for m, a, b, z, x, y in zip(mom, ef, es, atr, vc, vl)]
    n = RANGE_N
    return {"t": t, "o": o, "h": h, "l": l, "c": c, "atr": atr, "ef": ef, "obs": obs,
            "haut": [math.nan if i < n else max(h[i - n:i]) for i in range(len(c))],               # fourchette des bougies PRÉCÉDENTES
            "bas": [math.nan if i < n else min(l[i - n:i]) for i in range(len(c))]}


# ---------- modèle de Markov caché ----------
def _vues(obs: list, mu: list, var: list) -> list:
    """Vraisemblance de chaque bougie dans chaque état, ramenée à 1 pour l'état le plus probable."""
    k, exp = -0.5 * POIDS, math.exp
    (a0, a1, a2), (b0, b1, b2), (c0, c1, c2), (d0, d1, d2) = mu
    (e0, e1, e2), (f0, f1, f2), (g0, g1, g2), (h0, h1, h2) = [[k / v for v in row] for row in var]
    ka, kb, kc, kd = (k * sum(math.log(2 * math.pi * v) for v in row) for row in var)
    out = []
    for x, y, z in obs:
        la = ka + e0 * (x - a0) ** 2 + e1 * (y - a1) ** 2 + e2 * (z - a2) ** 2
        lb = kb + f0 * (x - b0) ** 2 + f1 * (y - b1) ** 2 + f2 * (z - b2) ** 2
        lc = kc + g0 * (x - c0) ** 2 + g1 * (y - c1) ** 2 + g2 * (z - c2) ** 2
        ld = kd + h0 * (x - d0) ** 2 + h1 * (y - d1) ** 2 + h2 * (z - d2) ** 2
        top = max(la, lb, lc, ld)
        out.append((exp(la - top), exp(lb - top), exp(lc - top), exp(ld - top)))
    return out


def _quantile(xs: list, q: float) -> float:
    s = sorted(xs)
    p = q * (len(s) - 1)
    i = int(p)
    return s[i] + (s[min(i + 1, len(s) - 1)] - s[i]) * (p - i)


def _depart(obs: list) -> tuple:
    """Point de départ : chaque état placé là où son nom l'attend, le reste est appris."""
    n, col = len(obs), list(zip(*obs))
    m = [sum(x) / n for x in col]
    s = [math.sqrt(sum((v - a) ** 2 for v in x) / n) + 1e-6 for x, a in zip(col, m)]
    lo, hi = _quantile(col[2], 0.15), _quantile(col[2], 0.6)
    mu = [[m[0] + s[0] * .7, m[1] + s[1], m[2]], [m[0] - s[0] * .7, m[1] - s[1], m[2]], [0.0, 0.0, hi], [0.0, 0.0, lo]]
    return mu, [[x * x * 0.6 for x in s] for _ in range(4)], [(x - 1e-6) ** 2 * 0.02 + 1e-6 for x in s]


def apprendre(obs: list, tours: int = 15) -> Optional[dict]:
    """Apprentissage (Baum-Welch) du modèle d'une crypto. None si ses états ne se laissent pas nommer."""
    n = len(obs)
    mu, var, plancher = _depart(obs)
    A = [[0.88 if i == j else 0.04 for j in range(4)] for i in range(4)]
    pi = [0.25] * 4
    for _ in range(tours):
        B = _vues(obs, mu, var)
        (a00, a01, a02, a03), (a10, a11, a12, a13), (a20, a21, a22, a23), (a30, a31, a32, a33) = A
        # aller : probabilité de chaque état en ne connaissant que le passé
        b = B[0]
        p0, p1, p2, p3 = pi[0] * b[0], pi[1] * b[1], pi[2] * b[2], pi[3] * b[3]
        s = p0 + p1 + p2 + p3
        p0, p1, p2, p3 = p0 / s, p1 / s, p2 / s, p3 / s
        al, sc = [(p0, p1, p2, p3)], [s]
        for i in range(1, n):
            b0, b1, b2, b3 = B[i]
            q0 = (p0 * a00 + p1 * a10 + p2 * a20 + p3 * a30) * b0
            q1 = (p0 * a01 + p1 * a11 + p2 * a21 + p3 * a31) * b1
            q2 = (p0 * a02 + p1 * a12 + p2 * a22 + p3 * a32) * b2
            q3 = (p0 * a03 + p1 * a13 + p2 * a23 + p3 * a33) * b3
            s = q0 + q1 + q2 + q3
            p0, p1, p2, p3 = q0 / s, q1 / s, q2 / s, q3 / s
            al.append((p0, p1, p2, p3))
            sc.append(s)
        # retour : la même chose vue de la fin, avec les comptes nécessaires à la mise à jour
        w, m = [0.0] * 4, [[0.0] * 6 for _ in range(4)]
        T = [[0.0] * 4 for _ in range(4)]
        (t00, t01, t02, t03), (t10, t11, t12, t13), (t20, t21, t22, t23), (t30, t31, t32, t33) = T
        e0 = e1 = e2 = e3 = 1.0
        g0 = g1 = g2 = g3 = 0.0
        w0 = w1 = w2 = w3 = 0.0
        u = [0.0] * 24
        for i in range(n - 1, -1, -1):
            r0, r1, r2, r3 = al[i]
            if i < n - 1:
                b0, b1, b2, b3 = B[i + 1]
                s = sc[i + 1]
                z0, z1, z2, z3 = b0 * e0 / s, b1 * e1 / s, b2 * e2 / s, b3 * e3 / s
                e0 = a00 * z0 + a01 * z1 + a02 * z2 + a03 * z3
                e1 = a10 * z0 + a11 * z1 + a12 * z2 + a13 * z3
                e2 = a20 * z0 + a21 * z1 + a22 * z2 + a23 * z3
                e3 = a30 * z0 + a31 * z1 + a32 * z2 + a33 * z3
                t00 += r0 * z0; t01 += r0 * z1; t02 += r0 * z2; t03 += r0 * z3          # noqa: E702
                t10 += r1 * z0; t11 += r1 * z1; t12 += r1 * z2; t13 += r1 * z3          # noqa: E702
                t20 += r2 * z0; t21 += r2 * z1; t22 += r2 * z2; t23 += r2 * z3          # noqa: E702
                t30 += r3 * z0; t31 += r3 * z1; t32 += r3 * z2; t33 += r3 * z3          # noqa: E702
            g0, g1, g2, g3 = r0 * e0, r1 * e1, r2 * e2, r3 * e3
            s = g0 + g1 + g2 + g3
            g0 /= s; g1 /= s; g2 /= s; g3 /= s                                          # noqa: E702
            w0 += g0; w1 += g1; w2 += g2; w3 += g3                                      # noqa: E702
            x, y, z = obs[i]
            for j, g in ((0, g0), (6, g1), (12, g2), (18, g3)):
                gx, gy, gz = g * x, g * y, g * z
                u[j] += gx; u[j + 1] += gy; u[j + 2] += gz                              # noqa: E702
                u[j + 3] += gx * x; u[j + 4] += gy * y; u[j + 5] += gz * z              # noqa: E702
        T = [[t00, t01, t02, t03], [t10, t11, t12, t13], [t20, t21, t22, t23], [t30, t31, t32, t33]]
        A = [[A[i][j] * T[i][j] + 1.0 for j in range(4)] for i in range(4)]             # + 1 : aucun passage impossible
        A = [[v / sum(row) for v in row] for row in A]
        s = g0 + g1 + g2 + g3 + 4e-3
        pi = [(g + 1e-3) / s for g in (g0, g1, g2, g3)]
        w = [w0 + 1e-9, w1 + 1e-9, w2 + 1e-9, w3 + 1e-9]
        m = [u[j:j + 6] for j in (0, 6, 12, 18)]
        mu = [[m[k][d] / w[k] for d in range(3)] for k in range(4)]
        var = [[max(m[k][d + 3] / w[k] - mu[k][d] ** 2, plancher[d]) for d in range(3)] for k in range(4)]
    o = _nommer(mu)
    return None if o is None else {"mu": [mu[k] for k in o], "var": [var[k] for k in o], "A": [[A[i][j] for j in o] for i in o], "pi": [pi[k] for k in o]}


def _nommer(mu: list) -> Optional[list]:
    """Le plus haussier « monte », le plus baissier « baisse », le plus resserré des deux autres « explose ».
    None si aucun état ne monte ou ne baisse vraiment : le modèle n'est alors pas utilisable."""
    way = [m[0] + m[1] for m in mu]
    up, dn = way.index(max(way)), way.index(min(way))
    if not mu[up][1] > 0 > mu[dn][1]:
        return None
    rest = sorted((i for i in range(4) if i not in (up, dn)), key=lambda i: mu[i][2])
    return [up, dn, rest[1], rest[0]]


def filtre(m: dict, obs: list, alpha: Optional[list] = None) -> list:
    """Probabilité de chaque état à chaque bougie, sans jamais regarder les suivantes."""
    A, a, out = m["A"], alpha, []
    for b in _vues(obs, m["mu"], m["var"]):
        p = m["pi"] if a is None else [a[0] * A[0][j] + a[1] * A[1][j] + a[2] * A[2][j] + a[3] * A[3][j] for j in range(4)]
        x = [p[j] * b[j] + 1e-12 for j in range(4)]
        s = x[0] + x[1] + x[2] + x[3]
        a = [v / s for v in x]
        out.append(a)
    return out


# ---------- règles ----------
def signal(etat: str, d: dict, i: int) -> int:
    """+1 achat, −1 vente à découvert, 0 rien, à la clôture de la bougie i."""
    c, hi, lo = d["c"][i], d["haut"][i], d["bas"][i]
    if not hi > lo:
        return 0
    if etat == "monte":
        return 1 if c < d["ef"][i] else 0
    if etat == "baisse":
        return -1 if c > d["ef"][i] else 0
    if etat == "explose":
        return 1 if c > hi else -1 if c < lo else 0
    p = (c - lo) / (hi - lo)
    return 1 if p <= 0.1 else -1 if p >= 0.9 else 0


def ouvrir(etat: str, sens: int, d: dict, i: int, prix: float, t: float) -> Optional[dict]:
    """Position ouverte au prix `prix` après le signal de la bougie i."""
    atr = d["atr"][i]
    if not atr > 0 or prix - STOP_ATR * atr <= 0:
        return None
    but = prix + sens * OBJECTIF_ATR[etat] * atr
    if etat == "stagne":                                 # objectif : le milieu de la fourchette
        but = (d["haut"][i] + d["bas"][i]) / 2
        if (but - prix) * sens <= 0:
            return None
    return {"etat": etat, "sens": sens, "entree": prix, "stop": prix - sens * STOP_ATR * atr, "but": but, "t": int(t), "n": 0}


def suivre(p: dict, d: dict, i: int, proba: float) -> Optional[tuple]:
    """Fait avancer la position d'une bougie. Renvoie (prix de sortie, motif) si elle se ferme."""
    p["n"] += 1
    s, o, h, l = p["sens"], d["o"][i], d["h"][i], d["l"][i]
    if (o - p["stop"]) * s <= 0:
        return o, "protection"                           # ouverture au-delà de la protection : on sort à ce prix
    if (l if s > 0 else h) * s <= p["stop"] * s:
        return p["stop"], "protection"
    if (h if s > 0 else l) * s >= p["but"] * s:
        return p["but"], "objectif"
    if proba < 0.5:
        return d["c"][i], "etat"
    if p["n"] >= DUREE_MAX:
        return d["c"][i], "duree"
    return None


def resultat(p: dict, sortie: float) -> float:
    """Rendement net de la position, en part de la mise (frais et glissement des deux passages compris)."""
    return p["sens"] * (sortie / p["entree"] - 1) - 2 * (FRAIS + GLISSEMENT)


def kelly(rets: list) -> dict:
    """Demi-Kelly d'une règle : f = p − (1 − p) / b, divisé par deux, entre 0 et MISE_MAX.
    p : part de gagnants ; b : gain moyen ÷ perte moyenne. Zéro tant qu'il y a trop peu d'essais ou pas d'avantage."""
    g, q = [r for r in rets if r > 0], [-r for r in rets if r <= 0]
    n = len(rets)
    out = {"n": n, "gagnants": len(g), "reussite": len(g) / n if n else None, "moyenne": sum(rets) / n if n else None, "mise": 0.0}
    if n < MIN_ESSAIS or not g:
        return out
    if not q:
        out["mise"] = MISE_MAX
        return out
    p, b = len(g) / n, (sum(g) / len(g)) / max(sum(q) / len(q), 1e-9)
    out["mise"] = min(MISE_MAX, max(0.0, (p - (1 - p) / b) / 2))
    return out


# ---------- portefeuille fictif ----------
def nouveau(capital: float, mise: str = "fixe", essais: Optional[dict] = None) -> dict:
    """État complet d'une simulation, enregistrable tel quel."""
    return {"capital": capital, "solde": capital, "sans_frais": capital, "mise": mise,
            "essais": {e: list((essais or {}).get(e, []))[-MEMOIRE:] for e in STATES},
            "cryptos": {}, "journal": [], "ecartes": 0, "joues": 0, "gagnants": 0, "courbe": [], "pas": 1, "tours": 0}


def fermer(S: dict, coin: str, sortie: float, t: int, motif: str, journal: int = 200) -> None:
    """Clôt la position fictive d'une crypto et compte son résultat."""
    C = S["cryptos"][coin]
    pos, C["pos"] = C["pos"], None
    r = resultat(pos, sortie)
    S["essais"][pos["etat"]] = (S["essais"][pos["etat"]] + [round(r, 6)])[-MEMOIRE:]
    if pos["mise"] > 0:
        S["solde"] += pos["mise"] * r
        S["sans_frais"] *= 1 + pos["part"] * (r + 2 * (FRAIS + GLISSEMENT))
        S["joues"] += 1
        S["gagnants"] += int(r > 0)
    S["journal"] = (S["journal"] + [{"crypto": coin, "etat": pos["etat"], "sens": pos["sens"], "de": pos["t"], "a": t,
                                     "entree": pos["entree"], "sortie": sortie, "motif": motif, "mise": round(pos["mise"], 4),
                                     "r": round(r, 6)}])[-journal:]


def _entrer(S: dict, coin: str, d: dict, i: int) -> None:
    """Ouvre, à l'ouverture de la bougie i, la position signalée à la bougie précédente."""
    C = S["cryptos"][coin]
    etat, sens = C["att"][:2]
    C["att"] = None
    pos = ouvrir(etat, sens, d, i - 1, d["o"][i], d["t"][i])
    if pos:
        engage = sum(x["pos"]["mise"] for x in S["cryptos"].values() if x.get("pos"))
        part = MISE_MAX if S["mise"] == "fixe" else kelly(S["essais"][etat])["mise"]
        voulu, libre = part * S["solde"], S["solde"] - engage
        pos["mise"] = min(voulu, libre) if libre >= voulu / 2 else 0.0           # pas de position avec les miettes du capital
        pos["part"] = pos["mise"] / S["solde"] if S["solde"] > 0 else 0.0
        C["pos"] = pos


def _bougie(S: dict, coin: str, d: dict, i: int, p: list, journal: int) -> None:
    """Une bougie close d'une crypto : suivi de la position, puis nouveau signal."""
    C = S["cryptos"][coin]
    pos = C["pos"]
    if pos:
        fin = suivre(pos, d, i, p[STATES.index(pos["etat"])])
        if fin:
            fermer(S, coin, fin[0], int(d["t"][i]), fin[1], journal)
    k = p.index(max(p))
    if not C["pos"]:
        s = signal(STATES[k], d, i)
        if s and p[k] < SEUIL:
            S["ecartes"] += 1
        elif s:
            C["att"] = [STATES[k], s, round(p[k], 6)]


def avancer(S: dict, lots: dict, journal: int = 200) -> None:
    """Fait avancer la simulation. lots : {crypto: (données préparées, première bougie à jouer, probabilités)}.
    Les cryptos avancent ensemble, dans l'ordre du temps : elles partagent le même capital."""
    file: dict = {}
    for coin, (d, i0, P) in lots.items():
        S["cryptos"].setdefault(coin, {"pos": None, "att": None})
        for j in range(len(P)):
            file.setdefault(d["t"][i0 + j], []).append((coin, j))
    sure = lambda x: (-(S["cryptos"][x[0]]["att"] + [0])[2], x[0])  # noqa: E731
    for t in sorted(file):
        for coin, j in sorted((x for x in file[t] if S["cryptos"][x[0]]["att"]), key=sure):    # toutes les entrées avant toute sortie
            _entrer(S, coin, lots[coin][0], lots[coin][1] + j)
        for coin, j in sorted(file[t]):
            d, i0, P = lots[coin]
            _bougie(S, coin, d, i0 + j, P[j], journal)
        S["tours"] += 1
        if S["tours"] % S["pas"] == 0:
            S["courbe"].append([int(t), round(S["solde"], 4), round(S["sans_frais"], 4)])
            if len(S["courbe"]) > COURBE_MAX:
                S["courbe"], S["pas"] = S["courbe"][::2], S["pas"] * 2


def tester(cours: dict, capital: float, mise: str = "fixe") -> Optional[dict]:
    """Rejoue le passé en avançant dans le temps : chaque modèle n'apprend que sur ce qui précède.
    cours : {crypto: bougies}. Renvoie None s'il n'y a pas assez d'historique."""
    besoin = CHAUFFE + APPRENTISSAGE
    long = max((len(b) for b in cours.values()), default=0)
    ok = {c: b for c, b in cours.items() if len(b) >= max(besoin + 200, 0.9 * long)}      # une crypto récente ne raccourcit pas le test
    if not ok:
        return None
    n = min(len(b) for b in ok.values())
    prep = {c: prepare(b[-n:]) for c, b in ok.items()}
    S, noms = nouveau(capital, mise), list(prep)
    modeles, alpha = {}, {}
    for s0 in range(besoin, n, REAPPREND):
        for c in noms:
            m = apprendre(prep[c]["obs"][s0 - APPRENTISSAGE:s0])
            if m:
                modeles[c], alpha[c] = m, filtre(m, prep[c]["obs"][s0 - 200:s0])[-1]
            time.sleep(SOUFFLE)
        lots = {}
        for c, m in modeles.items():
            P = filtre(m, prep[c]["obs"][s0:s0 + REAPPREND], alpha[c])
            alpha[c] = P[-1]
            lots[c] = (prep[c], s0, P)
        avancer(S, lots, journal=100000)
    J = S["journal"]
    if not J:
        return None
    cout = 2 * (FRAIS + GLISSEMENT)
    net = sum(x["r"] for x in J) / len(J)
    t = prep[noms[0]]["t"]
    return {"positions": len(J), "joues": S["joues"], "gagnants": sum(x["r"] > 0 for x in J) / len(J), "brut": net + cout, "net": net, "cout": cout,
            "solde": round(S["solde"], 2), "sans_frais": round(S["sans_frais"], 2), "capital": capital, "ecartes": S["ecartes"],
            "jours": round((t[-1] - t[besoin]) / 86400000, 1), "du": int(t[besoin]), "au": int(t[-1]), "cryptos": noms, "essais": S["essais"]}
