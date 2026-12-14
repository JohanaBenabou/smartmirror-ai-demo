"""Children (2-12 years): clothes size by HEIGHT, with the age only as a fallback.

Standards used
--------------
- Size designation: EN 13402 (European standard « Size designation of clothes », parts 1-3, CEN 2001-2004). For
  children the primary dimension is the BODY HEIGHT in cm, and labels follow the height (92, 98, 104 ... 152, i.e. 6 cm
  steps); chest, waist and hips are secondary dimensions. EN 13402 fixes the designation system, not one chart:
  the girths below are those of usual European children's charts (French / German high-street brands, rounded),
  stated as typical values, not as a norm.
- Height for age (only when the height is not given): WHO Child Growth Standards (2006) for 2-5 years and WHO Growth
  Reference 2007 for 5-19 years, medians rounded to 0.1 cm and standard deviations rounded to 0.1 cm (read from the
  WHO height-for-age tables at whole years). Children of the same age differ a lot (at 8 years, about 115 to 140 cm
  between the 2nd and 98th percentile), so a size from the age is given with its probability of fitting.

No photo of a child is ever needed or used: the size comes from numbers typed by the parent, and the page shows a
smooth, faceless 3D mannequin (never a generative try-on on a photo of a child).
"""
import math

# EN 13402 height designation -> usual French age label, height range (cm, body), typical chest / waist / hips (cm, body)
# (label, age label, min height, max height, chest, waist, hips)
CHART = [
    ('98', '2-3 ans', 92, 98, 53, 51, 56),
    ('104', '3-4 ans', 98, 104, 55, 52, 58),
    ('110', '4-5 ans', 104, 110, 57, 53, 60),
    ('116', '5-6 ans', 110, 116, 59, 54, 63),
    ('122', '6-7 ans', 116, 122, 61, 55, 65),
    ('128', '7-8 ans', 122, 128, 64, 57, 68),
    ('134', '8-9 ans', 128, 134, 67, 59, 71),
    ('140', '9-10 ans', 134, 140, 70, 61, 74),
    ('146', '10-11 ans', 140, 146, 73, 63, 77),
    ('152', '11-12 ans', 146, 152, 76, 65, 81),
]
AGE_LABELS = [r[1] for r in CHART]
MIN_H, MAX_H = CHART[0][2], CHART[-1][3]

# WHO height-for-age at whole years: (median cm, SD cm). 2-5 y: Child Growth Standards 2006; 5-12 y: Growth Reference 2007.
HEIGHT_FOR_AGE = {
    'F': {2: (85.7, 3.2), 3: (95.1, 3.7), 4: (102.7, 4.2), 5: (109.4, 4.6), 6: (115.1, 5.0), 7: (120.8, 5.4),
          8: (126.6, 5.8), 9: (132.5, 6.2), 10: (138.6, 6.6), 11: (144.9, 7.0), 12: (151.2, 7.3)},
    'M': {2: (87.1, 3.2), 3: (96.1, 3.7), 4: (103.3, 4.1), 5: (110.0, 4.6), 6: (116.0, 4.9), 7: (121.7, 5.3),
          8: (127.3, 5.6), 9: (132.6, 6.0), 10: (137.8, 6.3), 11: (143.1, 6.9), 12: (149.1, 7.4)},
}
CHEST_TOL_CM = 1.0      # body chest up to 1 cm above the chart still fits (knit garments give a little)

PRIVACY = "aucune photo d'enfant : la taille vient seulement des chiffres saisis, rien n'est enregistré"
NOTE = ("tableau type européen (désignation par la stature, norme EN 13402) : les tailles varient selon les marques, "
        "compare avec le tableau de la marque si tu l'as")


def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def height_at(age_years, sex=None):
    """WHO median height and SD (cm) at that age (linear between whole years). sex None = average of girls and boys."""
    a = float(age_years)
    if not 2 <= a <= 12:
        raise ValueError("âge hors limites : 2 à 12 ans (avant 2 ans, voir la page Bébé)")
    if sex not in ('F', 'M', None):
        raise ValueError("sexe : 'F' (fille) ou 'M' (garçon)")
    sexes = [sex] if sex else ['F', 'M']
    i = min(int(a), 11)
    t = a - i
    ms, sds = [], []
    for s in sexes:
        (m0, s0), (m1, s1) = HEIGHT_FOR_AGE[s][i], HEIGHT_FOR_AGE[s][i + 1]
        ms.append(m0 + t * (m1 - m0))
        sds.append(s0 + t * (s1 - s0))
    m = sum(ms) / len(ms)
    # mixed: the two medians differ a little, the spread is the larger SD plus half the gap between the medians
    sd = max(sds) + abs(ms[0] - ms[-1]) / 2
    return {'median_cm': round(m, 1), 'sd_cm': round(sd, 2)}


def growth_cm_per_month(age_years, sex=None):
    a = min(max(float(age_years), 2.0), 11.0)
    return (height_at(a + 1, sex)['median_cm'] - height_at(a, sex)['median_cm']) / 12


def row_of(label):
    return next((r for r in CHART if label in (r[0], r[1])), None)


def _row_dict(r):
    return {'eu': r[0], 'age_label': r[1], 'height_min_cm': r[2], 'height_max_cm': r[3], 'chest_cm': r[4],
            'waist_cm': r[5], 'hips_cm': r[6]}


def chart():
    return [_row_dict(r) for r in CHART]


def recommend(sex=None, age_years=None, height_cm=None, chest_cm=None, waist_cm=None, months_ahead=3, p_fit=0.8):
    """Children's clothes size. Best: the measured height (standing, without shoes). months_ahead: how long the garment
    should still fit (growth margin). chest / waist (optional) can move the size up, never down."""
    if age_years is None and height_cm is None:
        raise ValueError("donne la taille de l'enfant (cm) ou, à défaut, son âge (ans)")
    if height_cm is not None and not 80 <= float(height_cm) <= 175:
        raise ValueError("taille de l'enfant hors limites : 80-175 cm")
    grow = round(growth_cm_per_month(age_years if age_years is not None else 7, sex) * float(months_ahead), 1)
    notes = []
    if height_cm is not None:
        mu, sd, method = float(height_cm) + grow, 0.0, 'stature mesurée'
        now = float(height_cm)
    else:
        h = height_at(age_years, sex)
        mu, sd, method = h['median_cm'] + grow, h['sd_cm'], "estimée depuis l'âge (courbes OMS)"
        now = h['median_cm']
    # smallest size whose max height covers the child (with probability p_fit when the height is estimated)
    pick, prob = CHART[-1], None
    for r in CHART:
        p = _phi((r[3] - mu) / sd) if sd > 0 else float(mu <= r[3])
        if p >= p_fit:
            pick, prob = r, p
            break
    else:
        prob = _phi((CHART[-1][3] - mu) / sd) if sd > 0 else float(mu <= CHART[-1][3])
    if mu > MAX_H:
        notes.append("plus grand que le 12 ans du tableau : passer aux tailles adolescent (14 ans) ou adulte XS")
    if now < MIN_H:
        notes.append("plus petit que le 2-3 ans du tableau : voir les tailles bébé (page Bébé)")
    by_height = pick
    # chest / waist: only ever move the size UP (a garment too narrow does not fit, a longer one can be rolled up)
    if chest_cm is not None:
        c = float(chest_cm)
        if not 40 <= c <= 100:
            raise ValueError('tour de poitrine hors limites : 40-100 cm')
        k = CHART.index(pick)
        while k < len(CHART) - 1 and c > CHART[k][4] + CHEST_TOL_CM:
            k += 1
        if CHART[k] is not pick:
            notes.append(f"tour de poitrine {c:.0f} cm : taille plus grande ({CHART[k][1]}) pour être à l'aise, manches et jambes "
                         "un peu longues (à retrousser)")
            pick = CHART[k]
        if c > CHART[-1][4] + CHEST_TOL_CM:
            notes.append("tour de poitrine au-delà du tableau enfant : regarde les tailles adolescent")
    if waist_cm is not None:
        w = float(waist_cm)
        if not 40 <= w <= 100:
            raise ValueError('tour de taille hors limites : 40-100 cm')
        k = CHART.index(pick)
        if w > CHART[k][5] + 2:
            k2 = k
            while k2 < len(CHART) - 1 and w > CHART[k2][5] + 2:
                k2 += 1
            notes.append(f"tour de taille {w:.0f} cm : pour les bas, prends {CHART[k2][1]} ou une taille élastique / réglable")
        elif w < CHART[k][5] - 4:
            notes.append(f"tour de taille {w:.0f} cm, plus fin que le tableau : choisis un bas à taille réglable (boutonnière élastique)")
    out = {'method': method, 'height_now_cm': round(now, 1), 'growth_margin_cm': grow, 'height_target_cm': round(mu, 1),
           'size': pick[1], 'eu': pick[0], 'height_range': f"{pick[2]}-{pick[3]} cm",
           'row': _row_dict(pick), 'by_height': by_height[1],
           'fit_probability': round(prob, 2) if prob is not None else None,
           'notes': notes, 'note': NOTE, 'privacy': PRIVACY}
    if sd > 0:
        out['plus_minus_cm'] = round(1.96 * sd, 1)
        out['advice'] = ("mesure ton enfant debout, sans chaussures, dos au mur : la taille conseillée sera bien plus sûre "
                         "que l'âge écrit sur l'étiquette")
    if age_years is not None:
        out['label_by_age'] = AGE_LABELS[min(max(int(float(age_years)) - 2, 0), len(AGE_LABELS) - 1)]
    out['chart'] = chart()
    return out
