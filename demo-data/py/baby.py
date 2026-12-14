"""Babies (0-24 months): clothes sizes, shoe sizes and accessory sizes (hats), from the WHO Child Growth Standards.

Why not the age on the label? Babies of the same age differ a lot (at 12 months, girls' length goes from about
69 to 79 cm, 2nd-98th percentile), and labels by age ("6 mois") hide that. European sizes are labelled by the
baby's HEIGHT (50, 56, 62, 68...), which is what fits. So:
  - if the parent gives the measured length (best), the size follows from it;
  - otherwise the length is estimated from the age with the WHO distribution (median and spread), and the app says
    how likely the size is to fit, with a margin for growth while the garment is worn.

Data: WHO Child Growth Standards (2006), LMS parameters (L = 1 for length and head circumference), as published in
the WHO tables (also reproduced by the Merck/MSD Manual calculators and the CDC WHO data files). Brand size charts
vary: the tables below are typical European / French / US charts and are stated as such.
"""
import math

# WHO length-for-age, 0-24 months: (median M cm, coefficient of variation S); L = 1 so SD = M * S
LENGTH_LMS = {
    'F': [(49.1477, .03790), (53.6872, .03640), (57.0673, .03568), (59.8029, .03520), (62.0899, .03486),
          (64.0301, .03463), (65.7311, .03448), (67.2873, .03441), (68.7498, .03440), (70.1435, .03444),
          (71.4818, .03452), (72.7710, .03464), (74.0150, .03479), (75.2176, .03496), (76.3817, .03514),
          (77.5099, .03534), (78.6055, .03555), (79.6710, .03576), (80.7079, .03598), (81.7182, .03620),
          (82.7036, .03643), (83.6654, .03666), (84.6040, .03688), (85.5202, .03711), (86.4153, .03734)],
    'M': [(49.8842, .03795), (54.7244, .03557), (58.4249, .03424), (61.4292, .03328), (63.8860, .03257),
          (65.9026, .03204), (67.6236, .03165), (69.1645, .03139), (70.5994, .03124), (71.9687, .03117),
          (73.2812, .03118), (74.5388, .03125), (75.7488, .03137), (76.9186, .03154), (78.0497, .03174),
          (79.1458, .03197), (80.2113, .03222), (81.2487, .03250), (82.2587, .03279), (83.2418, .03310),
          (84.1996, .03342), (85.1348, .03376), (86.0477, .03410), (86.9410, .03445), (87.8161, .03479)]}
# WHO head-circumference-for-age, 0-24 months
HEAD_LMS = {
    'F': [(33.8787, .03496), (36.5463, .03210), (38.2521, .03168), (39.5328, .03140), (40.5817, .03119),
          (41.4590, .03102), (42.1995, .03087), (42.8290, .03075), (43.3671, .03063), (43.8300, .03053),
          (44.2319, .03044), (44.5844, .03035), (44.8965, .03027), (45.1752, .03019), (45.4265, .03012),
          (45.6551, .03006), (45.8650, .02999), (46.0598, .02993), (46.2424, .02987), (46.4152, .02982),
          (46.5801, .02977), (46.7384, .02972), (46.8913, .02967), (47.0391, .02962), (47.1822, .02957)],
    'M': [(34.4618, .03686), (37.2759, .03133), (39.1285, .02997), (40.5135, .02918), (41.6317, .02868),
          (42.5576, .02837), (43.3306, .02817), (43.9803, .02804), (44.5300, .02796), (44.9998, .02792),
          (45.4051, .02790), (45.7573, .02789), (46.0661, .02789), (46.3395, .02789), (46.5844, .02791),
          (46.8060, .02792), (47.0088, .02795), (47.1962, .02797), (47.3711, .02800), (47.5357, .02803),
          (47.6919, .02806), (47.8408, .02810), (47.9833, .02813), (48.1201, .02817), (48.2515, .02821)]}

# typical charts: (label, max baby length in cm)
EU_SIZES = [('44', 44), ('50', 50), ('56', 56), ('62', 62), ('68', 68), ('74', 74), ('80', 80), ('86', 86),
            ('92', 92), ('98', 98)]
FR_SIZES = [('naissance', 50), ('1 mois', 54), ('3 mois', 60), ('6 mois', 67), ('9 mois', 71), ('12 mois', 74),
            ('18 mois', 81), ('24 mois', 86), ('36 mois', 94)]
FR_AGE = {'naissance': 0, '1 mois': 1, '3 mois': 3, '6 mois': 6, '9 mois': 9, '12 mois': 12, '18 mois': 18,
          '24 mois': 24, '36 mois': 36}
US_SIZES = [('NB', 54.6), ('0-3M', 61.0), ('3-6M', 67.3), ('6-9M', 72.4), ('12M', 77.5), ('18M', 82.6),
            ('24M', 86.4), ('2T', 91.4)]
HAT_SIZES = [('naissance (35-37 cm)', 37), ('0-3 mois (38-40 cm)', 40), ('3-6 mois (41-43 cm)', 43),
             ('6-12 mois (44-46 cm)', 46), ('12-24 mois (46-48 cm)', 48), ('2-4 ans (49-51 cm)', 51)]
Z95 = 1.96


def _lms(table, sex, age_months):
    if sex not in table:
        raise ValueError("sexe : 'F' (fille) ou 'M' (garçon)")
    if not 0 <= float(age_months) <= 24:
        raise ValueError("âge hors limites : 0 à 24 mois (au-delà, indique la taille mesurée)")
    rows = table[sex]
    a = float(age_months)
    i = min(int(a), 23)
    t = a - i
    (m0, s0), (m1, s1) = rows[i], rows[i + 1]
    m, s = m0 + t * (m1 - m0), s0 + t * (s1 - s0)
    return m, m * s


def length_at(age_months, sex):
    """WHO median length and standard deviation (cm) at that age."""
    m, sd = _lms(LENGTH_LMS, sex, age_months)
    return {'median_cm': round(m, 1), 'sd_cm': round(sd, 2)}


def head_at(age_months, sex):
    m, sd = _lms(HEAD_LMS, sex, age_months)
    return {'median_cm': round(m, 1), 'sd_cm': round(sd, 2)}


def _phi(z):
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def _pick(sizes, value):
    for lab, mx in sizes:
        if value <= mx:
            return lab, mx
    return sizes[-1]


def _pick_prob(sizes, mu, sd, p_fit):
    """Smallest size whose maximum length covers the baby with probability >= p_fit."""
    for lab, mx in sizes:
        p = _phi((mx - mu) / sd) if sd > 0 else float(mu <= mx)
        if p >= p_fit:
            return lab, mx, p
    lab, mx = sizes[-1]
    return lab, mx, (_phi((mx - mu) / sd) if sd > 0 else 1.0)


def growth_cm(age_months, sex, months_ahead):
    """Median growth (cm) between now and months_ahead later (WHO medians, capped at 24 months)."""
    a1 = min(24.0, float(age_months) + float(months_ahead))
    return length_at(a1, sex)['median_cm'] - length_at(age_months, sex)['median_cm']


def recommend_clothes(sex, age_months=None, length_cm=None, months_ahead=2, p_fit=0.9):
    """Clothes size for a baby. Best: the measured length (lying down, head to heel). months_ahead: how long the
    garment should still fit (growth margin). Returns EU (by height), FR (by age label) and US sizes."""
    if length_cm is None and age_months is None:
        raise ValueError("donne l'âge (mois) ou, mieux, la taille mesurée du bébé (cm)")
    grow = growth_cm(age_months, sex, months_ahead) if age_months is not None else 1.5 * float(months_ahead)
    if length_cm is not None:
        if not 40 <= float(length_cm) <= 100:
            raise ValueError('taille du bébé hors limites : 40-100 cm')
        mu, sd, method = float(length_cm) + grow, 1.0, 'taille mesurée'
    else:
        l = length_at(age_months, sex)
        mu, sd, method = l['median_cm'] + grow, l['sd_cm'], "estimée depuis l'âge (courbes OMS)"
    out = {'method': method, 'length_now_cm': round(mu - grow, 1), 'growth_margin_cm': round(grow, 1),
           'length_target_cm': round(mu, 1), 'plus_minus_cm': round(Z95 * sd, 1)}
    for name, sizes in (('EU', EU_SIZES), ('FR', FR_SIZES), ('US', US_SIZES)):
        lab, mx, p = _pick_prob(sizes, mu, sd, p_fit)
        out[name] = {'size': lab, 'max_length_cm': mx, 'fit_probability': round(p, 2)}
    if length_cm is None:
        out['advice'] = ("mesure ton bébé allongé (de la tête au talon) : la taille conseillée sera bien plus sûre que "
                         "l'âge écrit sur l'étiquette")
    if age_months is not None:
        by_age = next((lab for lab, a in FR_AGE.items() if a >= age_months), '36 mois')
        out['label_by_age'] = by_age
    out['note'] = 'tableaux types : les tailles varient selon les marques'
    return out


def shoe_size(foot_length_cm):
    """Baby / toddler shoes: EU = 1.5 x (foot + 1.0 cm room to grow), to the half size. The foot must be MEASURED
    (standing on a sheet, or traced): an age-based guess is not reliable enough for shoes."""
    f = float(foot_length_cm)
    if not 7 <= f <= 20:
        raise ValueError('pied du bébé hors limites : 7-20 cm')
    eu = round(1.5 * (f + 1.0) * 2) / 2
    return {'foot_length_cm': round(f, 1), 'EU': eu, 'inside_length_cm': round(f + 1.0, 1),
            'advice': 'remesure le pied tous les 2 à 3 mois : un pied de bébé grandit vite'}


def hat_size(sex, age_months=None, head_cm=None, p_fit=0.8):
    if head_cm is not None:
        mu, sd, method = float(head_cm) + 0.5, 0.5, 'tour de tête mesuré'
    elif age_months is not None:
        h = head_at(min(24.0, float(age_months) + 1), sex)
        mu, sd, method = h['median_cm'], h['sd_cm'], "estimé depuis l'âge (courbes OMS)"
    else:
        raise ValueError("donne l'âge ou le tour de tête")
    lab, mx, p = _pick_prob(HAT_SIZES, mu, sd, p_fit)
    return {'method': method, 'head_cm': round(mu, 1), 'size': lab, 'fit_probability': round(p, 2)}


def draw_fit_preview(length_cm, size_max_cm, size_label, w=360, h=420):
    """Simple picture: the baby's length next to the garment's length range, to SEE the room left (no photo needed)."""
    import numpy as np
    import cv2
    img = np.full((h, w, 3), 250, np.uint8)
    top, bottom = 40, h - 40
    scale = (bottom - top) / max(float(size_max_cm), float(length_cm)) * 0.95
    cx = w // 3
    L = float(length_cm) * scale
    # baby silhouette (head + body), feet on the bottom line
    head_r = int(L * 0.13)
    cv2.circle(img, (cx, int(bottom - L + head_r)), head_r, (190, 160, 140), -1, cv2.LINE_AA)
    cv2.ellipse(img, (cx, int(bottom - L * 0.45)), (int(L * 0.16), int(L * 0.32)), 0, 0, 360, (190, 160, 140), -1)
    cv2.line(img, (20, bottom), (w - 20, bottom), (80, 80, 80), 2)
    # garment range
    gx = 2 * w // 3
    G = float(size_max_cm) * scale
    ok = float(length_cm) <= float(size_max_cm)
    col = (60, 170, 80) if ok else (210, 60, 60)
    cv2.rectangle(img, (gx - 30, int(bottom - G)), (gx + 30, bottom), col, 3)
    cv2.putText(img, f'taille {size_label}', (gx - 55, int(bottom - G) - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1, cv2.LINE_AA)
    cv2.putText(img, f'bebe {length_cm:.0f} cm', (cx - 45, int(bottom - L) - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (60, 60, 60), 1, cv2.LINE_AA)
    room = float(size_max_cm) - float(length_cm)
    cv2.putText(img, f"marge {room:+.0f} cm", (w // 2 - 50, h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 1, cv2.LINE_AA)
    return img
