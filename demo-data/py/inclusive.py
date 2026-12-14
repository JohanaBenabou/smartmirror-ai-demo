"""SmartMirror for everyone: pregnancy, missing limb (amputation), wheelchair (seated photo), cane / limp.

- Pregnancy: maternity clothes are sized by the PRE-PREGNANCY size (that is how maternity brands label them); the
  belly is not a size, it is room that the garment provides. So the app estimates the pre-pregnancy measurements
  (usual size, or height + weight before pregnancy) and gives practical advice by trimester. The waist is left out
  of the size choice after the 1st trimester; the bust grows (about +1 to 2 cup sizes), so a little room is added.
- Missing limb: the body weight no longer reflects the trunk, which is what clothes fit. The weight is corrected with
  the published share of each segment in the total body weight (Osterkamp, J Am Diet Assoc 1995, from Brunnstrom):
  hand 0.7 %, forearm + hand 2.3 %, whole arm 5.0 %, foot 1.5 %, below-knee (lower leg + foot) 5.9 %,
  whole leg 16.0 %.
- Wheelchair: measurements from a seated photo; trousers for a seated person need a longer back rise and a
  length measured seated. Stature can be estimated from the sitting height (ANSUR II), so the photo of a seated
  person still gives the height when it is not typed.
- Cane / crutch / walker: thin objects held next to the body are removed from the outline before measuring.
"""
import numpy as np

LIMB_FRACTION = {'main': 0.007, 'avant-bras et main': 0.023, 'bras entier': 0.050, 'pied': 0.015,
                 'sous le genou': 0.059, 'jambe entière': 0.160}
LIMB_FRACTION_EN = {'main': 'hand', 'avant-bras et main': 'forearm and hand', 'bras entier': 'whole arm',
                    'pied': 'foot', 'sous le genou': 'below knee', 'jambe entière': 'whole leg'}


def corrected_weight(weight_kg, missing=()):
    """Weight the person would have with all limbs (what the body-measurement models were trained on).
    missing: list of LIMB_FRACTION keys (one per missing segment, e.g. ['sous le genou'] or two items for both)."""
    f = 0.0
    for m in missing:
        if m not in LIMB_FRACTION:
            raise ValueError(f"segment inconnu : {m} (au choix : {', '.join(LIMB_FRACTION)})")
        f += LIMB_FRACTION[m]
    if f >= 0.5:
        raise ValueError('trop de segments indiqués')
    return {'weight_kg': round(float(weight_kg), 1), 'missing': list(missing), 'missing_fraction': round(f, 3),
            'corrected_weight_kg': round(float(weight_kg) / (1 - f), 1)}


# ---------------- pregnancy ----------------
BUST_GROWTH_CM = {1: 2.0, 2: 4.0, 3: 6.0}     # typical bust increase by trimester (about 1 to 2 cup sizes overall)


def trimester(weeks):
    w = float(weeks)
    if not 0 <= w <= 42:
        raise ValueError('semaines de grossesse : 0 à 42')
    return 1 if w < 14 else 2 if w < 28 else 3


def maternity(weeks, prepreg=None, usual_size=None, recommend_size=None):
    """prepreg: {'bust','waist','hips'} before pregnancy (from the usual size chart or from height + pre-pregnancy
    weight with BodyStats); usual_size: the EU size worn before pregnancy; recommend_size: the chart function
    (smartstylist.recommend_size). Returns the maternity size and advice."""
    t = trimester(weeks)
    out = {'weeks': float(weeks), 'trimester': t,
           'rule': "taille maternité = taille d'avant la grossesse (c'est ainsi que les marques maternité taillent)"}
    if prepreg and recommend_size:
        m = {'bust': prepreg['bust'] + BUST_GROWTH_CM[t], 'hips': prepreg['hips']}
        if t == 1:
            m['waist'] = prepreg['waist']
        r = recommend_size(m)
        out['size'] = r['size']
        out['measures_used'] = {k: round(v, 1) for k, v in m.items()}
    elif usual_size:
        out['size'] = str(usual_size)
    else:
        raise ValueError("donne ta taille habituelle d'avant la grossesse, ou ta taille et ton poids d'avant")
    out['advice'] = {
        1: ["ta taille habituelle convient encore souvent ; préfère les tailles élastiques",
            "poitrine : prévois un peu plus de place (soutien-gorge souvent +1 bonnet)"],
        2: ["vêtements maternité de ta taille d'avant (bandeau ou ceinture réglable)",
            "le tour de ventre n'est pas une taille : c'est la place que le vêtement prévoit"],
        3: ["vêtements maternité de ta taille d'avant ; robes et hauts avec de l'aisance au ventre",
            "poitrine : jusqu'à environ +2 bonnets ; préfère les matières extensibles"]}[t]
    return out


# ---------------- cane / crutch removal ----------------
def remove_thin(mask, max_width_px):
    """Remove thin vertical-ish structures (cane, crutch, walker legs) from a person mask: an opening with a
    horizontal kernel wider than the object deletes it while the legs and trunk (much wider) stay."""
    import cv2
    k = max(3, int(max_width_px) | 1)
    m = mask.astype(np.uint8)
    opened = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((1, k), np.uint8))
    # the handle held by the hand is a thin horizontal bar stuck to the body: a vertical opening removes it,
    # applied only close to the removed stick so the rest of the outline is untouched
    stick = (m > 0) & (opened == 0)
    if stick.sum() > 0:
        kv = max(3, int(0.6 * max_width_px) | 1)
        near = cv2.dilate(stick.astype(np.uint8), np.ones((k, 2 * k + 1), np.uint8)) > 0
        vert = cv2.morphologyEx(opened, cv2.MORPH_OPEN, np.ones((kv, 1), np.uint8))
        opened = np.where(near, vert, opened).astype(np.uint8)
    # keep only the largest connected component (the person)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(opened)
    if n <= 1:
        return mask
    keep = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    return lab == keep


# ---------------- seated (wheelchair) ----------------
SEATED_NOTES = ["pantalon : fourche plus haute dans le dos, longueur mesurée assis",
                "hauts : un peu plus courts devant, sans boutons dans le dos",
                "tissus souples ; pas de poches arrière ni de coutures épaisses aux fesses"]
