"""Lingerie and underwear sizes from measurements (no photo).

Underwear is never rendered on a photo of a real person: the app shows a neutral mannequin built from the
measurements instead (see the /lingerie page). This module only computes sizes.

Bra sizes follow EN 13402 / the usual European system:
  - band (EU) = underbust rounded to the nearest 5 cm (65, 70, 75 ...); FR band = EU + 15; UK/US band in inches;
  - cup = bust - underbust, 2 cm per cup letter (AA 10-12 cm, A 12-14, B 14-16 ...).
Briefs (women) use the hip measurement, boxers (men) the waist; tables are the usual French / European ones and
differ slightly between brands, so every answer carries the gap to the next size.
"""
import math

EU_CUPS = ['AA', 'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J']
UK_CUPS = ['AA', 'A', 'B', 'C', 'D', 'DD', 'E', 'F', 'FF', 'G', 'GG']
US_CUPS = ['AA', 'A', 'B', 'C', 'D', 'DD', 'DDD', 'G', 'H', 'I', 'J']
CUP_START_CM, CUP_STEP_CM = 10.0, 2.0

# (FR size, letter, hip max in cm) — women's briefs
BRIEFS_F = [(34, 'XS', 88), (36, 'S', 92), (38, 'M', 96), (40, 'M', 100), (42, 'L', 104), (44, 'XL', 108),
            (46, 'XXL', 113), (48, '3XL', 119), (50, '4XL', 125), (52, '5XL', 131), (54, '6XL', 137)]
# (letter, waist max in cm) — men's boxers / briefs
BOXERS_M = [('S', 79), ('M', 86), ('L', 94), ('XL', 102), ('XXL', 110), ('3XL', 118), ('4XL', 126), ('5XL', 134)]


def _check(name, v, lo, hi):
    if v is None or not (lo <= v <= hi):
        raise ValueError(f"{name} : valeur attendue entre {lo} et {hi} cm")


def bra_size(underbust_cm, bust_cm):
    """Bra size (EU, FR, UK, US) from underbust and bust circumferences, with the sister size when the band is
    between two sizes and a note when the cup is between two letters."""
    _check('tour de dessous de poitrine', underbust_cm, 55, 160)
    _check('tour de poitrine', bust_cm, 60, 190)
    diff = bust_cm - underbust_cm
    if diff < CUP_START_CM - 2:
        raise ValueError("le tour de poitrine doit dépasser le dessous de poitrine d'au moins 8 cm : vérifie les deux mesures")
    band = int(5 * math.floor(underbust_cm / 5 + 0.5))     # 72.5 -> 75 (no banker's rounding)
    band_gap = underbust_cm - band                       # -2.5 .. +2.5 cm
    idx = max(0, int((diff - CUP_START_CM) // CUP_STEP_CM))
    if idx >= len(EU_CUPS):
        raise ValueError("bonnet au-delà du J : une mesure en boutique spécialisée est conseillée")
    cup_pos = (diff - CUP_START_CM) / CUP_STEP_CM - idx  # 0..1 inside the cup interval
    inch = int(round((band + 10) / 2.5))
    out = {'EU': f"{band}{EU_CUPS[idx]}", 'FR': f"{band + 15}{EU_CUPS[idx]}", 'UK': f"{inch}{UK_CUPS[idx]}",
           'US': f"{inch}{US_CUPS[idx]}", 'band_cm': band, 'cup': EU_CUPS[idx], 'difference_cm': round(diff, 1)}
    notes = []
    if abs(band_gap) >= 1.5:
        # sister size: one band step towards the measurement, one cup the other way (same cup volume)
        sb, si = (band + 5, idx - 1) if band_gap > 0 else (band - 5, idx + 1)
        if 0 <= si < len(EU_CUPS):
            out['sister'] = {'EU': f"{sb}{EU_CUPS[si]}", 'FR': f"{sb + 15}{EU_CUPS[si]}"}
            notes.append(f"dessous de poitrine entre deux tours ({underbust_cm:g} cm) : essaie aussi {out['sister']['EU']} (même volume de bonnet)")
    if cup_pos > 0.8 and idx + 1 < len(EU_CUPS):
        notes.append(f"bonnet proche du {EU_CUPS[idx + 1]} : si le haut du bonnet marque, prends le bonnet au-dessus")
    elif cup_pos < 0.2 and idx > 0:
        notes.append(f"bonnet proche du {EU_CUPS[idx - 1]} : si le bonnet baille, prends le bonnet en dessous")
    out['fit'] = 'entre deux tailles' if notes else 'ok'
    out['notes'] = notes
    return out


def briefs_size(sex, hips_cm=None, waist_cm=None):
    """Women: briefs size from the hips. Men: boxers / briefs size from the waist."""
    if sex == 'F':
        _check('tour de hanches', hips_cm, 70, 160)
        prev = 84
        for fr, letter, hi in BRIEFS_F:
            if hips_cm <= hi:
                margin = hi - hips_cm
                return {'FR': fr, 'EU': fr, 'letter': letter, 'measure': 'hanches', 'cm': hips_cm,
                        'fit': 'entre deux tailles' if margin < 1 else 'ok',
                        'notes': [f"tu es à {margin:g} cm de la taille au-dessus : les modèles sans élasthanne peuvent serrer"] if margin < 1 else []}
            prev = hi
        raise ValueError("au-delà du 54 : vérifie le tableau de la marque")
    _check('tour de taille', waist_cm, 55, 160)
    for letter, hi in BOXERS_M:
        if waist_cm <= hi:
            margin = hi - waist_cm
            return {'letter': letter, 'measure': 'taille', 'cm': waist_cm, 'fit': 'entre deux tailles' if margin < 1 else 'ok',
                    'notes': [f"tu es à {margin:g} cm de la taille au-dessus"] if margin < 1 else []}
    raise ValueError("au-delà du 5XL : vérifie le tableau de la marque")


def lingerie_sizes(sex, height_cm=None, underbust_cm=None, bust_cm=None, waist_cm=None, hips_cm=None):
    out = {'privacy': "aucune photo : l'aperçu se fait sur un mannequin construit avec tes mesures"}
    if sex == 'F':
        if underbust_cm is not None and bust_cm is not None:
            out['bra'] = bra_size(underbust_cm, bust_cm)
        if hips_cm is not None:
            out['briefs'] = briefs_size('F', hips_cm=hips_cm)
    else:
        if waist_cm is not None:
            out['briefs'] = briefs_size('M', waist_cm=waist_cm)
    if len(out) == 1:
        raise ValueError("donne au moins dessous de poitrine + poitrine, ou hanches (femme) / taille (homme)")
    return out
