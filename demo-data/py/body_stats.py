"""Body measurements WITHOUT a photo: bust, waist and hips estimated from height + weight (+ age).

Model: one linear regression per measurement, on polynomial features of height, weight and age (BMI included),
trained in notebook 09 on ANSUR II (US Army 2012, public release, real tape measurements: 1,986 women,
4,082 men). The model is a small JSON file (coefficients + error quantiles), so the backend needs no
scikit-learn. Works whatever the clothes, which the photo method cannot do (loose dress).

Fusion: when the photo measurement is also available and reliable, the two estimates are combined with
inverse-variance weights; otherwise the statistical estimate is kept and the reason is given.

ANSUR definitions: bust = chest circumference at bust-point level; waist = at the navel (omphalion); hips =
buttock circumference (fullest). Size charts use the NATURAL waist (narrowest point), which is smaller than the
navel waist, more so when the BMI is high: about 5 cm at BMI 20 and 13.6 cm at BMI 34.5 (mean of 97 women with
obesity, Nutrients 2018, PMC5852815). Women only: men's trousers are sized at the navel / hip-bone level,
which is what ANSUR measured, so the men's waist is kept as is. The model therefore returns the navel waist (what ANSUR measured) and a
natural-waist estimate = navel waist - offset(BMI), with 3 cm more uncertainty. This offset is an approximation
from the literature, not learnt from ANSUR, and is stated as such.
"""
import json
import math
from pathlib import Path

ZONES = ('bust', 'waist', 'hips')
ZONE_FR = {'bust': 'tour de poitrine', 'waist': 'tour de taille', 'hips': 'tour de hanches'}
Z95 = 1.96
NAT_WAIST_OFFSET = ((20.0, 5.0), (34.5, 13.6))     # (BMI, navel - natural waist in cm), linear, clipped to [3, 16]
NAT_WAIST_EXTRA_SD = 3.0 / Z95                     # extra uncertainty of that offset (95 % = +/- 3 cm)


def natural_waist_offset(bmi):
    (b0, o0), (b1, o1) = NAT_WAIST_OFFSET
    return float(min(16.0, max(3.0, o0 + (bmi - b0) * (o1 - o0) / (b1 - b0))))


SILHOUETTES = {'A': 'en A (hanches plus larges que la poitrine)', 'H': 'en H (droite, peu de taille marquée)',
               'V': 'en V (épaules / poitrine plus larges que les hanches)', 'X': 'en X (sablier, taille marquée)'}
SIL_FEATS = ['sil_A', 'sil_V', 'sil_X', 'sil_A_bmi', 'sil_V_bmi', 'sil_X_bmi']


def silhouette_of(bust, waist, hips, thr):
    """Silhouette class from tape measurements (used to label ANSUR; the user picks it from 4 drawings)."""
    if hips - bust > thr['a_gap']:
        return 'A'
    if bust - hips > thr['v_gap']:
        return 'V'
    return 'X' if waist / hips < thr['x_ratio'] else 'H'


def features(height_cm, weight_kg, age=None, names=None, silhouette=None):
    """Feature vector, by name, for the polynomial model (same code in training and serving)."""
    h, w = float(height_cm) / 100.0, float(weight_kg)
    bmi = w / (h * h)
    f = {'1': 1.0, 'h': h, 'w': w, 'bmi': bmi, 'h2': h * h, 'w2': w * w / 100.0, 'hw': h * w,
         'bmi2': bmi * bmi / 10.0, 'sqrt_w_h': math.sqrt(w / h)}
    if age is not None:
        a = float(age) / 10.0
        f.update({'age': a, 'age2': a * a, 'age_bmi': a * bmi / 10.0})
    if silhouette is not None:
        for c in 'AVX':
            f[f'sil_{c}'] = 1.0 if silhouette == c else 0.0
            f[f'sil_{c}_bmi'] = f[f'sil_{c}'] * bmi / 10.0
    return [f[n] for n in names] if names else f


class BodyStats:
    def __init__(self, path):
        self.models = json.loads(Path(path).read_text())       # {'F': {...}, 'M': {...}}

    def available(self, sex):
        return sex in self.models

    def estimate(self, height_cm, weight_kg, age=None, sex='F', silhouette=None, bra_size=None):
        if sex not in self.models:
            raise ValueError(f'modèle indisponible pour : {sex}')
        if not 120 <= float(height_cm) <= 220:
            raise ValueError('taille hors limites : 120-220 cm')
        if not 30 <= float(weight_kg) <= 250:
            raise ValueError('poids hors limites : 30-250 kg')
        if age is not None and not 16 <= float(age) <= 100:
            raise ValueError('âge hors limites : 16-100 ans')
        if silhouette is not None and silhouette not in SILHOUETTES:
            raise ValueError('silhouette inconnue : A, H, V ou X')
        key = ('with_age' if age is not None else 'no_age') + ('_sil' if silhouette else '')
        m = self.models[sex].get(key) or self.models[sex]['with_age' if age is not None else 'no_age']
        used_sil = silhouette if key in self.models[sex] else None
        bmi = float(weight_kg) / (float(height_cm) / 100) ** 2
        lo, hi = m['train_range']['bmi']
        out, details = {}, []
        for z in ZONES:
            zm = m['zones'][z]
            x = features(height_cm, weight_kg, age, zm['features'], used_sil)
            cm = sum(c * v for c, v in zip(zm['coef'], x))
            pm = zm['q95_abs_err_cm']
            for b0, b1, q in zm.get('q95_by_bmi', []):              # margin of this BMI range (measured in CV)
                if b0 <= bmi < b1:
                    pm = q
            if not lo <= bmi <= hi:
                pm *= 1.5                                        # outside the training range: wider margin
            d = {'zone': z, 'zone_fr': ZONE_FR[z], 'cm': round(cm, 1), 'plus_minus_cm': round(pm, 1),
                 'mae_cv_cm': zm['mae_cv_cm']}
            if z == 'waist' and sex == 'F':                      # natural waist for women's size charts (module doc)
                off = natural_waist_offset(bmi)
                d.update({'navel_cm': round(cm, 1), 'natural_offset_cm': round(off, 1),
                          'cm': round(cm - off, 1), 'zone_fr': 'tour de taille (taille naturelle)',
                          'plus_minus_cm': round(math.sqrt(pm ** 2 + (Z95 * NAT_WAIST_EXTRA_SD) ** 2), 1)})
                cm -= off
            if z == 'bust' and bra_size:                         # combine with the bust implied by the bra size
                bb = bust_from_bra(bra_size)
                vs, vb = (d['plus_minus_cm'] / Z95) ** 2, BRA_SD_CM ** 2
                cm = (cm / vs + bb / vb) / (1 / vs + 1 / vb)
                d.update({'cm': round(cm, 1), 'from_bra_cm': round(bb, 1),
                          'plus_minus_cm': round(Z95 * math.sqrt(1 / (1 / vs + 1 / vb)), 1)})
            out[z] = round(cm, 1)
            details.append(d)
        warnings = []
        if not lo <= bmi <= hi:
            warnings.append(f'IMC {bmi:.0f} en dehors des données d\'apprentissage ({lo:.0f}-{hi:.0f}) : marge élargie')
        if bra_size:
            warnings.append('taille de soutien-gorge : conversion standard EU, précision supposée (± 8 cm à 95 %), '
                            'non vérifiée sur ANSUR')
        return {'measures': out, 'details': details, 'method': 'stats', 'source': m['source'],
                'confidence': 'moyenne' if not warnings or (bra_size and len(warnings) == 1) else 'faible',
                'warnings': warnings, 'silhouette': used_sil,
                'inputs': {'height_cm': float(height_cm), 'weight_kg': float(weight_kg), 'age': age, 'sex': sex,
                           'silhouette': silhouette, 'bra_size': bra_size}}

    def foot(self, height_cm, sex='F', weight_kg=None):
        fm = self.models[sex].get('foot')
        if not fm:
            raise ValueError('modèle de pied indisponible')
        x = features(height_cm, weight_kg if weight_kg else fm['mean_weight'], None, fm['features'])
        return {'foot_length_cm': round(sum(c * v for c, v in zip(fm['coef'], x)), 1),
                'plus_minus_cm': fm['q95_abs_err_cm'], 'mae_cv_cm': fm['mae_cv_cm'], 'source': fm['source']}


# ---------------------------------------------------------------- bra size (EU) -> bust
CUPS = ['AA', 'A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']
BRA_SD_CM = 4.0          # assumption: band rounding (±2.5 cm), cup step (2 cm) and ill-fitting bras; not learnt


def parse_bra(size):
    import re
    m = re.fullmatch(r'\s*(\d{2,3})\s*([A-Ha-h]{1,2})\s*', str(size))
    if not m:
        raise ValueError('taille de soutien-gorge attendue comme 85B (système européen)')
    band, cup = int(m.group(1)), m.group(2).upper()
    if cup not in CUPS:
        raise ValueError('bonnet inconnu')
    if not 60 <= band <= 130:
        raise ValueError('tour de dos hors limites (60-130, système européen)')
    return band, cup


def bust_from_bra(size):
    """EU sizing: band = underbust (cm, by 5), each cup = +2 cm, AA = 10-12 cm over the band (middle: 11)."""
    band, cup = parse_bra(size)
    return band + 11.0 + 2.0 * CUPS.index(cup)


def fuse(stats_res, photo_res=None):
    """Combine the statistical estimate with the photo measurement (inverse-variance) when the photo is reliable."""
    if not photo_res or photo_res.get('confidence') != 'bonne':
        why = 'pas de photo' if not photo_res else f"photo de confiance « {photo_res.get('confidence')} »"
        return {**stats_res, 'fusion': f'estimation taille + poids seule ({why})'}
    by_z = {d['zone']: d for d in photo_res['details']}
    out, details = {}, []
    for d in stats_res['details']:
        p = by_z[d['zone']]
        vs, vp = (d['plus_minus_cm'] / Z95) ** 2, (p['plus_minus_cm'] / Z95) ** 2
        cm = (d['cm'] / vs + p['cm'] / vp) / (1 / vs + 1 / vp)
        pm = Z95 * math.sqrt(1 / (1 / vs + 1 / vp))
        out[d['zone']] = round(cm, 1)
        details.append({'zone': d['zone'], 'zone_fr': d['zone_fr'], 'cm': round(cm, 1), 'plus_minus_cm': round(pm, 1),
                        'stats_cm': d['cm'], 'photo_cm': p['cm'],
                        'weight_photo': round((1 / vp) / (1 / vs + 1 / vp), 2)})
    return {'measures': out, 'details': details, 'method': 'fusion', 'confidence': 'bonne', 'warnings': [],
            'fusion': 'photo + taille/poids (pondération par la précision de chaque méthode)'}
