"""Shoe sizes from the foot length (or, failing that, from the height with the ANSUR II foot model).

EU (Paris point) sizing: one size = 2/3 cm of last length; the last is about 1.5 cm longer than the foot.
So EU size = 1.5 x (foot length + 1.5 cm), rounded to the nearest half size. UK and US conversions are the
usual approximations (they vary a little between brands, which the app says).
"""
import math

ALLOWANCE_CM = 1.5


def eu_from_foot(foot_cm):
    return round(1.5 * (float(foot_cm) + ALLOWANCE_CM) * 2) / 2


def foot_from_eu(eu):
    return float(eu) / 1.5 - ALLOWANCE_CM


def conversions(eu, sex='F'):
    uk = eu - 33.0
    us = uk + (2.0 if sex == 'F' else 1.0)
    return {'EU': eu, 'UK': round(uk * 2) / 2, 'US': round(us * 2) / 2}


def recommend(foot_length_cm=None, known_eu=None, height_cm=None, weight_kg=None, sex='F', stats=None):
    """Order of preference: measured foot > size the user already wears > estimate from the height."""
    if foot_length_cm:
        if not 8 <= float(foot_length_cm) <= 35:
            raise ValueError('longueur du pied hors limites : 8-35 cm')
        foot, pm, method = float(foot_length_cm), 0.5, 'pied mesuré'
    elif known_eu:
        if not 16 <= float(known_eu) <= 50:
            raise ValueError('pointure hors limites : 16-50')
        foot, pm, method = foot_from_eu(known_eu), 0.4, 'pointure habituelle'
    elif height_cm and stats is not None:
        f = stats.foot(height_cm, sex, weight_kg)
        foot, pm, method = f['foot_length_cm'], f['plus_minus_cm'], 'estimée depuis la taille (ANSUR II)'
    else:
        raise ValueError('donne la longueur du pied, ta pointure habituelle, ou ta taille')
    eu = eu_from_foot(foot)
    lo, hi = eu_from_foot(foot - pm), eu_from_foot(foot + pm)
    out = {'foot_length_cm': round(foot, 1), 'plus_minus_cm': round(pm, 1), 'method': method,
           'size': conversions(eu, sex), 'range_eu': [lo, hi],
           'advice': ('mesure ton pied (talon contre un mur, sur une feuille) pour une pointure fiable'
                      if method.startswith('estimée') else 'les pointures varient un peu selon les marques')}
    if method.startswith('estimée'):
        out['confidence'] = 'faible'
    return out
