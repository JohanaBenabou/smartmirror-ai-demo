"""SmartMirror AI — garments v2: every garment family (tops, bottoms, dresses), product sheets,
family-aware size recommendation, per-size fit zones and the fit map overlay.

Pure Python (+ numpy / PIL for the fit map): usable in light mode, tests and on GPU.
"""
import json
import re

import smartstylist as S   # notebook 04 module (parse_attributes, FABRICS, SIZE_CHART, recommend_size...)

# Denim is missing from notebook 04's fabric guide (dresses only): added here for jeans, jackets, shorts...
S.FABRICS.setdefault('denim', {
    'keywords': ['denim', 'jean '], 'stretch': 'low', 'title': 'Denim (toile de jean)',
    'text': """Coton tissé sergé, épais et résistant. **Élasticité : faible** (denim brut) à **moyenne** si la description indique « stretch » (coton + élasthanne). Poids : moyen à lourd. Tombé : structuré, se patine et se détend un peu au porté. Saison : toute l'année.
**Conseil taille** : un jean brut se détend d'environ 1 cm à la taille après quelques ports ; un jean stretch peut se prendre près du corps.
**Entretien** : laver à l'envers à 30 °C, peu souvent, pour garder la couleur ; éviter le sèche-linge (rétrécissement).""",
})

# v60 — children's clothes (2-12 years): categories prefixed like the baby ones, so that a kids' coat is never taken for
# an adult outer layer, and kids' items never land in an adult look or an adult photo try-on
KIDS_CATS = ['kids_dress', 'kids_tshirt', 'kids_sweatshirt', 'kids_jeans', 'kids_leggings', 'kids_skirt', 'kids_shirt',
             'kids_pants', 'kids_shorts', 'kids_pyjama', 'kids_puffer']
KIDS_GENDERS = ('fille', 'garçon', 'mixte')
FAMILY = {**{c: 'upper' for c in ['jacket', 'shirt', 'top', 'sweater', 'cardigan', 'hoodie', 'blazer', 'vest', 'coat']},
          **{c: 'lower' for c in ['pants', 'shorts', 'skirt', 'jeans']}, 'dress': 'dress', 'coat_dress': 'dress', 'set': 'set',
          # products that are not rendered on a photo of the person (each has its own preview page)
          **{c: 'accessory' for c in ['hat', 'cap', 'beanie', 'sunglasses', 'bag', 'scarf', 'belt', 'watch', 'necklace', 'earrings']},
          **{c: 'shoes' for c in ['sneakers', 'boots', 'heels', 'sandals', 'loafers']},
          **{c: 'baby' for c in ['baby_bodysuit', 'baby_sleepsuit', 'baby_dress', 'baby_hat', 'baby_booties']},
          **{c: 'underwear' for c in ['bra', 'sports_bra', 'briefs', 'boxers']},
          # v60 — children 2-12 years (kids.py): never rendered on a photo (child protection), 3D mannequin on /enfants
          **{c: 'kids' for c in KIDS_CATS}}
MASK_MODE = {'upper': 'upper', 'lower': 'lower', 'dress': 'overall', 'set': 'overall',   # a 2-piece set: top + bottom at once
             'accessory': 'none', 'shoes': 'none', 'baby': 'none', 'underwear': 'none', 'kids': 'none'}
# where each family is previewed: on the person's photo (try-on model) or on its own page
PREVIEW = {'upper': 'photo', 'lower': 'photo', 'dress': 'photo', 'set': 'photo', 'accessory': 'accessoires',
           'shoes': 'accessoires', 'baby': 'bebe', 'underwear': 'lingerie',
           'kids': 'enfants'}
NO_PHOTO = {f for f, p in PREVIEW.items() if p != 'photo'}
# worn open over another garment: can be tried on over a dress or a jumpsuit (the dress stays below the hem)
OUTER = {'blazer', 'jacket', 'coat', 'cardigan', 'vest'}

CAT_FR = {'jacket': 'veste', 'shirt': 'chemise', 'top': 'top', 'sweater': 'pull', 'cardigan': 'cardigan',
          'hoodie': 'sweat à capuche', 'blazer': 'blazer', 'vest': 'gilet', 'coat': 'manteau', 'pants': 'pantalon',
          'jeans': 'jean', 'shorts': 'short', 'skirt': 'jupe', 'dress': 'robe', 'coat_dress': 'robe-manteau', 'set': 'ensemble 2 pièces',
          'hat': 'chapeau', 'cap': 'casquette', 'beanie': 'bonnet', 'sunglasses': 'lunettes de soleil', 'bag': 'sac',
          'scarf': 'écharpe', 'belt': 'ceinture', 'watch': 'montre', 'necklace': 'collier', 'earrings': "boucles d'oreilles",
          'sneakers': 'baskets', 'boots': 'bottines', 'heels': 'escarpins', 'sandals': 'sandales', 'loafers': 'mocassins',
          'baby_bodysuit': 'body bébé', 'baby_sleepsuit': 'pyjama bébé', 'baby_dress': 'robe bébé', 'baby_hat': 'bonnet bébé',
          'baby_booties': 'chaussons bébé', 'bra': 'soutien-gorge', 'sports_bra': 'brassière de sport', 'briefs': 'culotte / slip',
          'boxers': 'boxer', 'kids_dress': 'robe enfant', 'kids_tshirt': 't-shirt enfant', 'kids_sweatshirt': 'sweat enfant',
          'kids_jeans': 'jean enfant', 'kids_leggings': 'legging enfant', 'kids_skirt': 'jupe enfant',
          'kids_shirt': 'chemise enfant', 'kids_pants': 'pantalon enfant', 'kids_shorts': 'short enfant',
          'kids_pyjama': 'pyjama enfant', 'kids_puffer': 'doudoune enfant'}
FAMILY_FR = {'upper': 'haut', 'lower': 'bas', 'dress': 'robe', 'set': 'ensemble', 'accessory': 'accessoire',
             'shoes': 'chaussures', 'baby': 'bébé', 'underwear': 'sous-vêtement',
             'kids': 'enfant'}
# which body measurements matter for each family
FAMILY_DIMS = {'upper': ('bust', 'waist'), 'lower': ('waist', 'hips'), 'dress': ('bust', 'waist', 'hips'), 'set': ('bust', 'waist', 'hips'),
               'accessory': (), 'shoes': (), 'baby': (), 'underwear': ('bust', 'hips'), 'kids': ()}
ZONE_FR = {'bust': 'poitrine', 'waist': 'tour de taille', 'hips': 'hanches'}

LOWER_CUTS = [('wide-leg', 'large'), ('wide leg', 'large'), ('palazzo', 'large'), ('skinny', 'slim'), ('slim', 'slim'),
              ('straight', 'droite'), ('flared', 'évasée'), ('bootcut', 'évasée'), ('a-line', 'trapèze'),
              ('pleated', 'plissée'), ('pencil', 'crayon'), ('cargo', 'cargo'), ('jogger', 'jogging'),
              ('biker', 'cycliste'), ('high-waisted', 'taille haute'), ('high waisted', 'taille haute')]
LOWER_LENGTH = [('maxi', 'longue'), ('midi', 'midi'), ('mini', 'mini'), ('cropped', 'courte (7/8)'),
                ('ankle', 'cheville'), ('knee', 'au genou')]
UPPER_CUTS = [('oversized', 'oversize'), ('cropped', 'courte (crop)'), ('fitted', 'ajustée'), ('slim', 'ajustée'),
              ('double-breasted', 'croisée'), ('boxy', 'carrée'), ('relaxed', 'décontractée'), ('loose', 'ample')]
LOOSE = {'large', 'évasée', 'trapèze', 'plissée', 'oversize', 'ample', 'décontractée', 'carrée', 'jogging', 'cargo'}


# Women's chart extended past 46 (notebook 14: the 34-46 chart fitted only 53 % of ANSUR II women).
# In place, so notebook 04's size-chart document (same list object) shows the new sizes too.
if S.SIZE_CHART[-1][0] == '46':
    S.SIZE_CHART.extend([('48', 108, 90, 116), ('50', 112, 94, 120), ('52', 116, 98, 124), ('54', 120, 102, 128)])

# Men's chart (EU suit sizes, body measurements in cm: chest, waist, hips) — demo shop, like the women's chart
MEN_SIZE_CHART = [('44', 88, 76, 92), ('46', 92, 80, 96), ('48', 96, 84, 100), ('50', 100, 88, 104),
                  ('52', 104, 92, 108), ('54', 108, 96, 112), ('56', 112, 100, 116), ('58', 116, 104, 120),
                  ('60', 120, 108, 124), ('62', 124, 112, 128), ('64', 128, 116, 132)]
MEN_LETTER = {'44': 'XS', '46': 'S', '48': 'M', '50': 'L', '52': 'XL', '54': 'XXL', '56': '3XL', '58': '4XL', '60': '5XL', '62': '6XL', '64': '7XL'}
MEN_WORDS = re.compile(r"\b(man|men|male|boy|gentleman|mens|menswear)\b|\bmen's\b|\bman's\b")


def gender_of(item):
    """'homme' or 'femme': explicit field first, else the caption ('a man wearing…', "men's shirt").
    Children's clothes (family 'kids'): 'fille', 'garçon' or 'mixte' (default 'mixte')."""
    g = item.get('gender')
    if family_of(item) == 'kids':
        return g if g in KIDS_GENDERS else 'mixte'
    if g in ('homme', 'femme'):
        return g
    return 'homme' if MEN_WORDS.search(item.get('caption', '').lower()) else 'femme'


def chart_for(meta):
    """Size chart of this item: its own (imported from the shop's page, body cm) or the demo shop's chart."""
    meta = meta or {}
    if meta.get('size_chart'):
        return meta['size_chart']
    return MEN_SIZE_CHART if meta.get('gender') == 'homme' else S.SIZE_CHART


def chart_dims(chart):
    """Measurements present for every size of the chart (an imported chart may lack the hips, for instance)."""
    col = {'bust': 1, 'waist': 2, 'hips': 3}
    return [d for d in ('bust', 'waist', 'hips') if chart and all(len(r) > col[d] and r[col[d]] is not None for r in chart)]


def usable_measures(measures, meta):
    """Measurements that matter for the family AND exist in the item's chart."""
    dims = chart_dims(chart_for(meta))
    return {d: v for d, v in family_measures(measures, meta.get('family', 'dress')).items() if d in dims}


class _chart:
    """Temporarily use the right chart inside smartstylist.recommend_size (which reads S.SIZE_CHART)."""
    def __init__(self, meta):
        self.chart = chart_for(meta)

    def __enter__(self):
        self.old, S.SIZE_CHART = S.SIZE_CHART, self.chart

    def __exit__(self, *a):
        S.SIZE_CHART = self.old


def family_of(item):
    return item.get('family') or FAMILY.get(item.get('category', 'dress'), 'dress')


def _first(c, pairs):
    return next((fr for en, fr in pairs if en in c), None)


def garment_attributes(item):
    a = S.parse_attributes(item['caption'])
    c = S.norm(item['caption'])
    if 'denim' in c or (item.get('category') == 'jeans' and a['tissu'] in (None, 'coton')):
        a['tissu'] = 'denim'
    fam = family_of(item)
    if fam == 'lower':
        a['coupe'] = _first(c, LOWER_CUTS) or a.get('coupe')
        a['longueur'] = _first(c, LOWER_LENGTH)
        a['manches'] = None
    elif fam == 'upper':
        a['coupe'] = _first(c, UPPER_CUTS) or (a.get('coupe') if a.get('coupe') not in ('robe-chemise',) else None)
        a['longueur'] = 'courte (crop)' if 'crop' in c else None
    return a


RIGID = ('cuir', 'métal', 'acier', 'acétate', 'laiton', 'caoutchouc', 'or', 'argent')
ELASTANE = ('élasthanne', 'elasthanne', 'elastane', 'lycra', 'spandex')


def stretch_from_composition(comp):
    """Elasticity from a declared composition: elastane share first, then rigid materials, then the main fibre."""
    el = sum(c['pct'] for c in comp if any(e in c['fibre'].lower() for e in ELASTANE))
    if el >= 10:
        return 'high'
    if el >= 3:
        return 'medium'
    main = max(comp, key=lambda c: c['pct'])['fibre'].lower()
    if any(main.startswith(r) for r in RIGID):
        return 'none'
    fab = S.FABRICS.get(main.split()[0])
    return fab['stretch'] if fab else 'low'


def declared_doc(item, fam):
    """Sheet of a product whose composition and sizes are declared (generated product photos, notebook 18)."""
    comp = item['composition']
    main = max(comp, key=lambda c: c['pct'])['fibre']
    stretch = stretch_from_composition(comp)
    noun = CAT_FR.get(item.get('category'), FAMILY_FR[fam])
    gender = gender_of(item)
    lines = [f"# Fiche produit {item['id']} — {item['name']}", S.DEMO_NOTE,
             f"**Identifiant** : {item['id']}", f"**Type** : {noun} ({FAMILY_FR[fam]}), {gender}",
             f"**Description** : {item['caption']}",
             '## Matière', 'Composition : ' + ', '.join(f"{c['pct']} % {c['fibre']}" for c in comp) + '.',
             f"Élasticité : **{S.STRETCH_FR[stretch]}**" + (' (part d\'élasthanne)' if stretch in ('high', 'medium') else '') + '.',
             '## Tailles', 'Tailles disponibles : ' + ', '.join(item.get('sizes') or ['non précisées']) + '.']
    if item.get('generated'):
        lines.append("Photo produit générée par IA pour la boutique de démonstration (aucune personne).")
    if fam == 'kids':
        lines.append("Vêtement enfant (2-12 ans) : la taille se choisit selon la stature de l'enfant (désignation EN 13402), "
                     "page Enfants. Pas d'essayage sur photo (protection des enfants) : aperçu sur le mannequin 3D.")
    meta = {'dress_id': item['id'], 'garment_id': item['id'], 'family': fam, 'category': item.get('category'),
            'fabric': main, 'stretch': stretch, 'silhouette': 'inconnue', 'name': item['name'], 'gender': gender}
    return {'doc_id': f"produit-{item['id']}", 'type': 'produit', 'title': f"Fiche {item['id']} — {item['name']}",
            'text': '\n'.join(lines), 'meta': meta}


VERIFIED = ('fabric', 'stretch', 'fit', 'description')


def product_doc(item):
    """Product sheet + the fields checked by hand on the photo (notebook 18): name, fabric, stretch, cut, description.
    The automatic caption of the dataset can describe the whole outfit (e.g. "suit with flared pants" for a blazer)."""
    doc = _product_doc_auto(item)
    if not any(item.get(k) for k in VERIFIED):
        return doc
    m = doc['meta']
    m['fabric'] = item.get('fabric') or m['fabric']
    m['stretch'] = item.get('stretch') or m['stretch']
    m['silhouette'] = item.get('fit') or m['silhouette']
    lines = ['## Fiche vérifiée sur la photo (prioritaire sur la description automatique)',
             f"- Article : {item['name']}", f"- Tissu : {m['fabric']}", f"- Élasticité : {S.STRETCH_FR.get(m['stretch'], m['stretch'])}",
             f"- Coupe : {m['silhouette']}"]
    if item.get('colors'):
        lines.append('- Couleur(s) : ' + ', '.join(item['colors']))
    if item.get('description'):
        lines.append(f"- Description : {item['description']}")
    # the checked sheet goes first, and the automatic lines that it corrects are dropped (cut, caption of the outfit)
    auto = [l for l in doc['text'].split('\n')[1:]
            if not l.lstrip('-* ').lower().startswith(('coupe', 'description d', '**description d', 'silhouette'))]
    doc['text'] = '\n'.join([doc['text'].split('\n')[0]] + lines + auto)
    return doc


def _product_doc_auto(item):
    """Product sheet for any garment (dresses keep notebook 04's exact sheet)."""
    fam = family_of(item)
    if item.get('composition') and fam in NO_PHOTO:
        return declared_doc(item, fam)
    if fam == 'dress':
        return S.product_doc(item)
    a = garment_attributes(item)
    fab = S.FABRICS.get(a['tissu']) if a['tissu'] else None
    stretch = fab['stretch'] if fab else None
    if a['tissu'] == 'denim' and 'stretch' in S.norm(item['caption']):
        stretch = 'medium'
    noun = CAT_FR.get(item.get('category'), FAMILY_FR[fam])
    lines = [f"# Fiche produit {item['id']} — {item['name']}", S.DEMO_NOTE,
             f"**Identifiant** : {item['id']}", f"**Type** : {noun} ({FAMILY_FR[fam]})",
             f"**Description d'origine (OpenVTON, en anglais)** : {item['caption']}", '## Caractéristiques visibles']
    fields = [('Couleur(s)', 'couleurs'), ('Coupe', 'coupe')]
    fields += [('Longueur', 'longueur')] if fam == 'lower' else [('Manches', 'manches'), ('Encolure', 'encolure')]
    for label, key in fields:
        v = a.get(key)
        v = ', '.join(v) if isinstance(v, list) else v
        lines.append(f"- {label} : {v if v else 'non précisé dans la description'}")
    lines.append('## Tissu')
    if fab:
        lines.append(f"Tissu indiqué dans la description : **{fab['title']}**. Élasticité typique : "
                     f"**{S.STRETCH_FR[stretch]}**. Voir le guide des tissus, section « {fab['title']} ».")
        lines.append(fab['text'])
    else:
        lines.append("Le tissu n'est **pas précisé** dans la description : composition, élasticité et entretien "
                     "inconnus. Se fier à l'étiquette du vêtement.")
    lines.append('## Tailles et ajustement')
    gender = gender_of(item)
    chart = MEN_SIZE_CHART if gender == 'homme' else S.SIZE_CHART
    sizes = ', '.join(f"{s} ({MEN_LETTER[s]})" if gender == 'homme' else s for s, *_ in chart)
    lines.append(f"Vêtement **{gender}**. Tailles disponibles (boutique de démo) : {sizes} (EU).")
    dims = ', '.join(ZONE_FR[d] for d in FAMILY_DIMS[fam])
    lines.append(f"Pour un {noun}, les mensurations utiles sont : **{dims}**.")
    if a.get('coupe') in LOOSE:
        lines.append(f"Coupe {a['coupe']} : le vêtement laisse de l'aisance ; en cas d'hésitation, la taille habituelle suffit.")
    meta = {'dress_id': item['id'], 'garment_id': item['id'], 'family': fam, 'category': item.get('category'),
            'fabric': a['tissu'] or 'inconnu', 'stretch': stretch or 'inconnue', 'silhouette': a.get('coupe') or 'inconnue',
            'name': item['name'], 'gender': gender}
    return {'doc_id': f"produit-{item['id']}", 'type': 'produit', 'title': f"Fiche {item['id']} — {item['name']}",
            'text': '\n'.join(l for l in lines if l), 'meta': meta}


def build_corpus(items):
    return S.static_docs() + [product_doc(it) for it in items]


# ------------------------------------------------------------------ sizing
def family_measures(measures, family):
    """Keep only the measurements that matter for this garment family."""
    if not measures:
        return {}
    return {d: measures.get(d) for d in FAMILY_DIMS[family] if measures.get(d)}


def recommend(measures, meta, fit='normal'):
    fam = meta.get('family', 'dress')
    m = usable_measures(measures, meta)
    silhouette = meta.get('silhouette')
    loose = silhouette in S.LOOSE_BOTTOM or silhouette in LOOSE
    with _chart(meta):
        reco = S.recommend_size(m, meta.get('stretch'), 'trapèze' if (loose and fam != 'upper') else silhouette, fit)
    reco['family'] = fam
    reco['gender'] = meta.get('gender', 'femme')
    if reco['gender'] == 'homme' and reco.get('size') in MEN_LETTER:
        reco['size_letter'] = MEN_LETTER[reco['size']]
    reco['used'] = list(m)
    if meta.get('size_chart'):
        reco['chart'] = 'article'          # the item's own size table (imported)
        reco.setdefault('notes', []).append("Taille calculée avec le tableau des tailles de cet article (fiche du vendeur).")
    return reco


STATUS = {  # status -> (label, RGBA colour)
    'trop_serre': ('trop serré', (220, 38, 38, 140)),
    'pres_du_corps': ('près du corps', (245, 158, 11, 130)),
    'juste': ('juste', (34, 160, 90, 120)),
    'ample': ('ample', (37, 99, 235, 120)),
}


def fit_zones(measures, meta, size):
    """For a chosen size: per-zone ease (chart − body, cm) and a status, using the fabric stretch."""
    fam = meta.get('family', 'dress')
    row = next((r for r in chart_for(meta) if r[0] == str(size)), None)
    if row is None:
        raise ValueError(f'taille inconnue : {size}')
    stretch = meta.get('stretch')
    tol = S.STRETCH_TOLERANCE_CM.get(stretch, 0)
    loose = meta.get('silhouette') in S.LOOSE_BOTTOM or meta.get('silhouette') in LOOSE
    col = {'bust': 1, 'waist': 2, 'hips': 3}
    zones = []
    for d, body in usable_measures(measures, meta).items():
        gap = row[col[d]] - body
        if loose and ((fam == 'upper' and d != 'bust') or (fam != 'upper' and d == 'hips')):
            gap_eff = gap + 6       # loose cut: extra built-in ease
        else:
            gap_eff = gap
        if gap_eff < -tol:
            st = 'trop_serre'
        elif gap_eff < 0:
            st = 'pres_du_corps'
        elif gap_eff < 6:
            st = 'juste'
        else:
            st = 'ample'
        label = STATUS[st][0]
        txt = (f"{ZONE_FR[d]} : {label} ({'+' if gap >= 0 else '−'}{abs(gap):.0f} cm"
               + (f", tissu stretch ±{tol} cm" if tol else '') + ")")
        zones.append({'zone': d, 'zone_fr': ZONE_FR[d], 'body_cm': body, 'chart_cm': row[col[d]], 'ease_cm': gap,
                      'status': st, 'label': label, 'text': txt})
    worst = max(zones, key=lambda z: ['ample', 'juste', 'pres_du_corps', 'trop_serre'].index(z['status'])) if zones else None
    verdict = ('à éviter : trop petit' if worst and worst['status'] == 'trop_serre' else
               'porté près du corps' if worst and worst['status'] == 'pres_du_corps' else
               'bonne taille' if zones and all(z['status'] == 'juste' for z in zones) else
               'confortable / ample' if zones else 'mensurations manquantes')
    return {'size': str(size), 'family': fam, 'zones': zones, 'verdict': verdict}


def zone_rows(landmarks, family, h):
    """y-centre and half-height (px) of the bust / waist / hips bands from pose landmarks (pixel coords)."""
    sh = (landmarks[11][1] + landmarks[12][1]) / 2
    hp = (landmarks[23][1] + landmarks[24][1]) / 2
    t = max(hp - sh, 1)
    ys = {'bust': sh + 0.30 * t, 'waist': sh + 0.68 * t, 'hips': hp + 0.10 * t}
    return {z: (int(min(max(y, 0), h - 1)), max(int(0.08 * t), 4)) for z, y in ys.items()}


def _font(size):
    """DejaVu Sans (shipped with matplotlib, so always available) at a readable size."""
    from PIL import ImageFont
    paths = ['DejaVuSans.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf']
    try:
        import matplotlib
        paths.insert(0, f"{matplotlib.get_data_path()}/fonts/ttf/DejaVuSans.ttf")
    except Exception:
        pass
    for p in paths:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default(size=size)


def draw_fitmap(img_rgb, landmarks, body_mask, fit):
    """Colour bands over the body (red too tight, orange close-fitting, green right, blue loose) + legend.
    img_rgb: HxWx3 uint8; landmarks: (33, >=2) pixel coords; body_mask: HxW bool (person pixels)."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    h, w = img_rgb.shape[:2]
    base = Image.fromarray(img_rgb).convert('RGBA')
    over = np.zeros((h, w, 4), np.uint8)
    rows = zone_rows(landmarks, fit['family'], h)
    sw = abs(landmarks[11][0] - landmarks[12][0])
    cx = (landmarks[11][0] + landmarks[12][0] + landmarks[23][0] + landmarks[24][0]) / 4
    xs = [landmarks[i][0] for i in (11, 12, 23, 24)]
    tx0, tx1 = min(xs) - 0.06 * sw, max(xs) + 0.06 * sw          # torso only: the arms hang outside the shoulders
    for z in fit['zones']:
        y, hh = rows[z['zone']]
        y0, y1 = max(y - hh, 0), min(y + hh, h)
        band = np.zeros((h, w), bool)
        x0, x1 = int(max(tx0, 0)), int(min(tx1, w))
        band[y0:y1, x0:x1] = True
        band &= body_mask
        over[band] = STATUS[z['status']][1]
    out = Image.alpha_composite(base, Image.fromarray(over, 'RGBA'))
    d = ImageDraw.Draw(out)
    font = _font(max(14, min(w // 24, h // 30)))
    sk = dict(stroke_width=2, stroke_fill=(255, 255, 255, 255))
    for z in fit['zones']:
        y, _ = rows[z['zone']]
        label = f"{z['zone_fr']} : {z['label']} ({'+' if z['ease_cm'] >= 0 else '−'}{abs(z['ease_cm']):.0f} cm)"
        tw = d.textbbox((0, 0), label, font=font)[2]
        right, left = int(tx1 + 0.35 * sw) + 6, int(tx0 - 0.35 * sw) - 6 - tw
        x = right if right + tw <= w - 4 else left if left >= 4 else max(4, int(cx - tw / 2))
        d.text((x, y - font.size // 2 if hasattr(font, 'size') else y), label,
               fill=(15, 15, 15, 255), font=font, **sk)
    d.text((8, 8), f"Taille {fit['size']} : {fit['verdict']}", fill=(20, 20, 20, 255), font=font, **sk)
    # legend
    y = h - 8 - (font.size if hasattr(font, 'size') else 12)
    x = 8
    for st in ['trop_serre', 'pres_du_corps', 'juste', 'ample']:
        lab, col = STATUS[st]
        sq = font.size if hasattr(font, 'size') else 12
        d.rectangle([x, y, x + sq, y + sq], fill=col[:3] + (255,))
        d.text((x + sq + 4, y), lab, fill=(20, 20, 20, 255), font=font, **sk)
        x += sq + 12 + d.textbbox((0, 0), lab, font=font)[2]
    return out.convert('RGB')
