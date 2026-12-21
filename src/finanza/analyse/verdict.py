"""Verdict final : combine les cinq portes en trois niveaux (plus « non évaluable »)."""
from __future__ import annotations

DISCLAIMER = ("Aide à la décision fondée sur des règles et des données publiques, pas un conseil en "
              "investissement personnalisé. Aucun rendement n'est garanti ; tu décides seul.")


def _gate_thesis(thesis: str) -> dict:
    # La thèse est désormais écrite automatiquement par l'avis d'investisseur : elle ne bloque plus rien.
    return {"status": "écrite" if (thesis or "").strip() else "auto", "reasons": []}


def build_verdict(item: dict, quality: dict, valuation: dict, confirmation: dict, risk: dict,
                  total_risk_state: dict | None = None) -> dict:
    thesis = _gate_thesis(item.get("thesis", ""))
    q, p, c, r = quality["grade"], valuation["verdict"], confirmation["status"], risk["status"]

    reasons: list[str] = []
    if q == "non évaluable" and p != "improbable":
        level = "Non évaluable"
        reasons.append("La qualité n'est pas évaluable : pas de verdict possible sans cette porte.")
    elif q == "fragile" or p == "improbable":
        level = "Éviter"
        if q == "fragile":
            reasons.append("La qualité de l'entreprise est fragile.")
        if p == "improbable":
            reasons.append("Le prix suppose une croissance improbable.")
    else:
        level = "À étudier"
        ready = (q in ("solide", "correct") and p == "plausible" and c in ("favorable", "neutre")
                 and r == "ok")
        blocked_by_total = bool(total_risk_state and total_risk_state.get("over_cap"))
        if ready and not blocked_by_total:
            level = "Prêt à décider"
        else:
            missing = []
            if p == "exigeant":
                missing.append("le prix est exigeant")
            if p == "non évaluable":
                missing.append("le prix n'est pas évaluable")
            if c == "défavorable":
                missing.append("le marché ne confirme pas (momentum défavorable)")
            if c == "non évaluable":
                missing.append("la confirmation n'est pas évaluable")
            if r in ("frais trop lourds", "taille trop petite"):
                missing.append("le risque ou les frais ne passent pas pour ce montant")
            if r == "non évaluable":
                missing.append("la taille de position n'est pas calculable")
            if blocked_by_total:
                missing.append("le plafond de risque total est atteint")
            if missing:
                reasons.append("Pas encore prêt : " + " ; ".join(missing) + ".")

    gates_known = sum(1 for g in (q, p, c) if g != "non évaluable")
    years = quality.get("years_used", 0)
    if gates_known == 3 and years >= 3:
        confidence = "élevée"
    elif gates_known >= 2:
        confidence = "moyenne"
    else:
        confidence = "faible"

    return {
        "level": level,
        "confidence": confidence,
        "confidence_note": "La confiance mesure la complétude des données, pas la probabilité de gain.",
        "gates": {
            "these": thesis["status"], "qualite": q, "prix": p, "confirmation": c, "risque": r,
        },
        "reasons": reasons + thesis["reasons"] + quality["reasons"] + valuation["reasons"]
                   + confirmation["reasons"] + risk.get("reasons", []),
        "invalidation": _invalidation(item, quality, valuation),
        "disclaimer": DISCLAIMER,
    }


def _invalidation(item: dict, quality: dict, valuation: dict) -> list[str]:
    out: list[str] = []
    text = (item.get("invalidation") or "").strip()
    if text:
        out.append(f"Ta condition : {text}")
    for c in quality.get("criteria", []):
        if c["status"] == "ok" and c["key"] in ("roce", "gross_profitability", "fcf_conversion"):
            out.append(f"{c['label']} qui retombe sous son seuil acceptable ({c['threshold'].split('acceptable :')[1].strip()}).")
    g = valuation.get("implied_growth")
    if g is not None:
        out.append(f"Une croissance annuelle du chiffre d'affaires durablement inférieure à {g * 100:.1f} % "
                   "(le niveau que le prix suppose).")
    out.append("Un client majeur qui réduit ses commandes ou change de fournisseur (à vérifier à chaque résultat).")
    return out
