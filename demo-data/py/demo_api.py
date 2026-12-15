"""Online demo: the server's sizing routes, run in the browser by Pyodide with the SAME Python modules as the API.

Only the routes that are pure computation (tables, growth standards, the ANSUR II statistical model, rules) are here:
kids, baby, lingerie, shoes, size estimate from height + weight, maternity size, weight corrected for a missing limb,
size and fit zones for any measurements (garments.py on the shop's catalogue) and the AI stylist's looks (looks.py).
Checked against the real server: 3105 recorded sizes and 511 recorded looks are reproduced identically.
Nothing here needs a GPU, a photo or a network call. Each function mirrors the body of its route in backend/app/main.py
(same validation ranges as the Pydantic models), and returns the localized JSON the server would send.

Entry point: handle(path, body_json) -> JSON string {"ok": true, "data": ...} or {"ok": false, "status": 422, "detail": "..."}.
"""
import json
import sys
import types

# inclusive.py imports numpy at module level for its image helpers (not used here): a stub avoids loading numpy.
if "numpy" not in sys.modules:
    sys.modules["numpy"] = types.ModuleType("numpy")

import i18n_server as L  # noqa: E402
import kids as KD  # noqa: E402
import baby as BB  # noqa: E402
import lingerie as LG  # noqa: E402
import shoes as SH  # noqa: E402
import body_stats as BS  # noqa: E402

_STATS = None
_META = None
_LOOK_CATALOG = None


def _meta(gid):
    """Garment sheets built as the server does (services.Catalog): raw shop catalogue -> garments.build_corpus."""
    global _META
    if _META is None:
        import garments as G
        items = json.load(open("raw_catalog.json", encoding="utf-8"))
        for it in items:
            it.setdefault("category", "dress")
            it["family"] = G.family_of(it)
            it["gender"] = G.gender_of(it)
        _META = {d["meta"]["dress_id"]: d["meta"] for d in G.build_corpus(items) if "meta" in d}
        for it in items:
            m = _META.setdefault(it["id"], {})
            m.setdefault("family", it["family"]); m.setdefault("category", it["category"]); m.setdefault("gender", it["gender"])
    m = _META.get(gid) if gid else None
    if not m:
        raise NotFound(f"Vêtement inconnu : {gid}")
    return m


class NotFound(Exception):
    pass


def _stats():
    global _STATS
    if _STATS is None:
        _STATS = BS.BodyStats("ansur2.json")
    return _STATS


class Invalid(ValueError):
    pass


def _num(body, key, lo=None, hi=None, required=False, default=None):
    v = body.get(key)
    if v is None or v == "":
        if required:
            raise Invalid(f"champ manquant : {key}")
        return default
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise Invalid(f"valeur invalide : {key}")
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise Invalid(f"{key} doit être entre {lo:g} et {hi:g}")
    return v


def _choice(body, key, allowed, default=None, required=False):
    v = body.get(key, default)
    if v is None and not required:
        return None
    if v not in allowed:
        raise Invalid(f"valeur invalide : {key}")
    return v


def _measures(b):
    m = {"bust": _num(b, "bust", 50, 200), "waist": _num(b, "waist", 40, 200), "hips": _num(b, "hips", 50, 220)}
    return {k: v for k, v in m.items() if v}


def size_recommend(b, lang):
    import garments as G
    gid = b.get("garment_id") or b.get("dress_id")
    meta = _meta(gid)
    m = _measures(b)
    fit = _choice(b, "fit", ("ajusté", "normal", "ample"), "normal")
    if meta.get("family") == "kids":
        raise ValueError("vêtement enfant : la taille se calcule selon la stature de l'enfant (page Enfants, /kids/sizes)")
    if not G.usable_measures(m, meta):
        dims = G.chart_dims(G.chart_for(meta))
        need = ", ".join(d for d in G.FAMILY_DIMS[meta["family"]] if d in dims) or ", ".join(G.FAMILY_DIMS[meta["family"]])
        raise ValueError(f"Indiquer au moins une mensuration utile pour ce vêtement ({need}).")
    reco = G.recommend(m, meta, fit)
    fz = G.fit_zones(m, meta, reco["size"])
    return L.localize({"garment_id": gid, "dress_id": gid, "family": meta["family"], "fabric": meta["fabric"],
                       "stretch": meta["stretch"], **reco, "fit_zones": fz["zones"], "verdict": fz["verdict"], "lang": lang}, lang)


def size_fit(b, lang):
    import garments as G
    meta = _meta(b.get("garment_id"))
    if not b.get("size"):
        raise Invalid("champ manquant : size")
    return L.localize(G.fit_zones(_measures(b), meta, str(b["size"])), lang)


def stylist_looks(b, lang):
    """The rule engine of the AI stylist, on the catalogue the demo shows (hidden items are passed by the page)."""
    import looks as LK
    global _LOOK_CATALOG
    if _LOOK_CATALOG is None:
        _LOOK_CATALOG = json.load(open("catalog.json", encoding="utf-8"))
    hidden = set(b.get("_hidden") or [])
    cat = [g for g in _LOOK_CATALOG if g["id"] not in hidden and g.get("family") != "underwear" and not g.get("imported")]
    meas = b.get("measures") or None
    if meas:
        meas = {k: _num(meas, k) for k in ("bust", "waist", "hips")}
    return LK.propose(cat, who=_choice(b, "who", ("moi_femme", "moi_homme", "couple", "famille", "maman_bebe", "papa_bebe", "enfants"), "moi_femme"),
                      styles=list(b.get("styles") or [])[:8], style_text=str(b.get("style_text") or "")[:300],
                      occasion=_choice(b, "occasion", ("quotidien", "travail", "mariage", "soiree", "weekend", "vacances", "sport", "fete"), "quotidien"),
                      season=_choice(b, "season", ("toutes", "ete", "hiver", "mi-saison"), "toutes"),
                      liked=list(b.get("liked_colors") or [])[:10], mode=_choice(b, "mode", ("propositions", "relook"), "propositions"),
                      n=int(_num(b, "n", 1, 12, default=8)), measures=meas, shape=_choice(b, "shape", ("A", "V", "X", "H")),
                      anchor_id=b.get("anchor_id") or None)


def body_estimate(b, lang):
    out = _stats().estimate(_num(b, "height_cm", 120, 220, True), _num(b, "weight_kg", 30, 250, True),
                            _num(b, "age", 16, 100), _choice(b, "sex", ("F", "M"), "F"),
                            _choice(b, "silhouette", ("A", "H", "V", "X")), b.get("bra_size") or None)
    return L.localize(out, lang)


def size_shoes(b, lang):
    return L.localize(SH.recommend(_num(b, "foot_length_cm", 8, 35), _num(b, "known_eu", 16, 50),
                                   _num(b, "height_cm", 120, 220), _num(b, "weight_kg", 30, 250),
                                   _choice(b, "sex", ("F", "M"), "F"), _stats()), lang)


def lingerie_sizes(b, lang):
    return L.localize(LG.lingerie_sizes(_choice(b, "sex", ("F", "M"), required=True), _num(b, "height_cm", 120, 220),
                                        _num(b, "underbust_cm", 55, 160), _num(b, "bust_cm", 60, 190),
                                        _num(b, "waist_cm", 50, 170), _num(b, "hips_cm", 65, 180)), lang)


def baby_sizes(b, lang):
    sex = _choice(b, "sex", ("F", "M"), required=True)
    age, length = _num(b, "age_months", 0, 24), _num(b, "length_cm", 40, 100)
    head, foot = _num(b, "head_cm", 30, 55), _num(b, "foot_cm", 7, 20)
    out = {"clothes": BB.recommend_clothes(sex, age, length, _num(b, "months_ahead", 0, 12, default=2))}
    if age is not None or head is not None:
        out["hat"] = BB.hat_size(sex, age, head)
    out["shoes"] = ({**BB.shoe_size(foot), "size": BB.shoe_size(foot)} if foot else {
        "advice": "mesure le pied (debout sur une feuille, ou trace son contour) : une pointure ne se devine pas d'après l'âge"})
    return L.localize(out, lang)


def kids_sizes(b, lang):
    return L.localize(KD.recommend(_choice(b, "sex", ("F", "M")), _num(b, "age_years", 2, 12), _num(b, "height_cm", 80, 175),
                                   _num(b, "chest_cm", 40, 100), _num(b, "waist_cm", 40, 100),
                                   _num(b, "months_ahead", 0, 12, default=3)), lang)


def maternity(b, lang):
    import inclusive as INC
    import smartstylist as S
    weeks = _num(b, "weeks", 0, 42, True)
    height, weight = _num(b, "height_cm", 120, 220), _num(b, "prepreg_weight_kg", 30, 250)
    usual = b.get("usual_size") or None
    if usual is not None and len(str(usual)) > 4:
        raise Invalid("valeur invalide : usual_size")
    prepreg = _stats().estimate(height, weight, sex="F")["measures"] if height and weight else None
    return L.localize(INC.maternity(weeks, prepreg, usual, S.recommend_size), lang)


def corrected_weight(b, lang):
    import inclusive as INC
    missing = b.get("missing")
    if not isinstance(missing, list):
        raise Invalid("valeur invalide : missing")
    return INC.corrected_weight(_num(b, "weight_kg", 20, 250, True), missing)


ROUTES = {
    "/body/estimate": body_estimate,
    "/size/shoes": size_shoes,
    "/lingerie/sizes": lingerie_sizes,
    "/baby/sizes": baby_sizes,
    "/kids/sizes": kids_sizes,
    "/inclusive/maternity": maternity,
    "/inclusive/weight": corrected_weight,
    "/size/recommend": size_recommend,
    "/size/fit": size_fit,
    "/stylist/looks": stylist_looks,
}


def handle(path, body_json):
    b = json.loads(body_json or "{}")
    lang = b.get("lang") if b.get("lang") in ("fr", "en", "he") else "fr"
    fn = ROUTES.get(path)
    if fn is None:
        return json.dumps({"ok": False, "status": 404, "detail": "route"})
    try:
        return json.dumps({"ok": True, "data": fn(b, lang)}, ensure_ascii=False)
    except NotFound as e:
        return json.dumps({"ok": False, "status": 404, "detail": str(e)}, ensure_ascii=False)
    except ValueError as e:              # Invalid is a ValueError too: same 422 as the server
        return json.dumps({"ok": False, "status": 422, "detail": L.error(e, lang)}, ensure_ascii=False)
