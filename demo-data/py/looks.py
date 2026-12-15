"""Styliste IA : complete looks from the catalogue, for one person, a couple, a family or babies.

The user gives her style (one or several of STYLES, or a free sentence), an occasion and,
optionally, a season and colours she likes. Two modes:
  - 'propositions' : many complete outfits in her style for the occasion;
  - 'relook'       : outfits that take her a step towards a new style, keeping one piece of hers.

Every look is a real combination of catalogue items (top + bottom or a dress, an optional
layer, shoes, accessories), scored with general rules: style of each piece, formality needed
by the occasion, dress codes (no white for a wedding guest), season, colour harmony
(neutrals + at most one accent colour family, one patterned piece) and coherence between the
pieces. Group looks (couple / parents and children) pick one shared palette so that everybody
matches. Nothing here is tuned to a particular garment: the rules read the catalogue fields
(category, fabric, colours, silhouette), so imported items are styled the same way.

Reasons are short fixed French phrases (translated by the site, EN / HE); the free text
"avis du styliste" for a look comes from the RAG SmartStylist (/stylist/ask).
"""
from __future__ import annotations

import itertools
import re
import unicodedata

STYLES = ('chic', 'casual', 'street', 'boheme', 'minimal', 'sport', 'romantique', 'rock')
OCCASIONS = ('quotidien', 'travail', 'mariage', 'soiree', 'weekend', 'vacances', 'sport', 'fete')
SEASONS = ('toutes', 'ete', 'hiver', 'mi-saison')

# relooking: towards which styles each style can move (kept close enough to stay wearable)
RELOOK = {
    'casual': ('chic', 'minimal'), 'street': ('casual', 'chic'), 'chic': ('boheme', 'romantique'),
    'sport': ('casual', 'street'), 'boheme': ('minimal', 'chic'), 'minimal': ('romantique', 'rock'),
    'romantique': ('rock', 'minimal'), 'rock': ('romantique', 'chic'),
}

# words of a free description -> styles
KEYWORDS = {
    'chic': 'chic elegant elegante classe classique tailleur habille raffine bureau working',
    'casual': 'casual decontracte simple confort confortable tous les jours jean basique cool',
    'street': 'street streetwear urbain sneakers hip hop oversize skate',
    'boheme': 'boheme boho hippie fleuri lin nature ethnique',
    'minimal': 'minimal minimaliste sobre epure neutre noir et blanc basique',
    'sport': 'sport sportif sportive athleisure jogging running',
    'romantique': 'romantique feminin feminine doux douce fleurs dentelle robe',
    'rock': 'rock punk cuir noir dechire grunge',
}

NEUTRAL = {'noir', 'blanc', 'ivoire', 'creme', 'beige', 'gris', 'gris anthracite', 'marron', 'bleu marine',
           'camel', 'dore', 'argente', 'nude', 'kaki', 'beige rose', 'ecru', 'taupe', 'chocolat', ''}
PATTERN = {'a fleurs', 'multicolore', 'imprime', 'raye', 'a carreaux', 'motif'}
WHITE = {'blanc', 'ivoire', 'creme', 'ecru'}

TOP = {'top', 'shirt', 'sweater', 'cardigan', 'hoodie', 't-shirt', 'blouse', 'polo'}
OUTER = {'blazer', 'coat', 'jacket', 'vest', 'parka', 'cardigan'}
ONE_PIECE = {'dress', 'coat_dress', 'set', 'jumpsuit'}
LOWER = {'jeans', 'pants', 'shorts', 'skirt', 'trousers', 'leggings'}
JEWEL = {'necklace', 'earrings', 'watch', 'bracelet', 'ring'}

# formality 0 (sport) .. 3 (ceremony)
FORMAL = {'heels': 3, 'loafers': 3, 'blazer': 3, 'coat_dress': 3, 'necklace': 3, 'earrings': 3, 'watch': 3,
          'shirt': 2, 'pants': 2, 'coat': 2, 'skirt': 2, 'bag': 2, 'belt': 2, 'boots': 1.5, 'jacket': 1.5,
          'dress': 2, 'set': 1, 'sweater': 1, 'cardigan': 1, 'jeans': 1, 'top': 1, 'sandals': 1, 'sunglasses': 1,
          'hat': 1.5, 'scarf': 1.5, 'vest': 1.5, 'sneakers': 0.5, 'hoodie': 0, 'shorts': 0, 'cap': 0, 'beanie': 0.5}
DRESSY = {'satin', 'velours', 'soie', 'taffetas', 'mousseline', 'cachemire', 'tweed', 'dentelle', 'crepe'}
CASUAL_FAB = {'denim', 'polaire', 'nylon', 'polyester (maille)', 'maille_bandage', 'crochet', 'jersey'}

# what each occasion asks: [min formality of the look, max], banned categories
OCC = {
    'quotidien': (0.5, 2.2, set()),
    'weekend':   (0.3, 2.0, set()),
    'travail':   (1.4, 3.0, {'hoodie', 'shorts', 'cap', 'beanie', 'sunglasses'}),
    'mariage':   (2.1, 3.0, {'hoodie', 'shorts', 'cap', 'beanie', 'jeans', 'sneakers', 'sunglasses'}),
    'fete':      (1.8, 3.0, {'hoodie', 'shorts', 'cap', 'beanie', 'sneakers'}),
    'soiree':    (1.9, 3.0, {'hoodie', 'shorts', 'cap', 'beanie', 'sunglasses'}),
    'vacances':  (0.0, 2.0, {'coat', 'beanie', 'heels'}),
    'sport':     (0.0, 0.9, {'heels', 'loafers', 'blazer', 'coat_dress', 'skirt', 'shirt', 'necklace', 'earrings', 'bag'}),
}
TITLES = {
    ('mariage', 1): 'Invitée élégante', ('mariage', 0): 'Invité élégant',
    ('soiree', 1): 'Soirée glamour', ('soiree', 0): 'Soirée chic',
    ('fete', 1): 'Fête de famille', ('fete', 0): 'Fête de famille',
    ('travail', 1): 'Au bureau', ('travail', 0): 'Au bureau',
    ('vacances', 1): 'En vacances', ('vacances', 0): 'En vacances',
    ('sport', 1): 'Sport et confort', ('sport', 0): 'Sport et confort',
    ('weekend', 1): 'Week-end détente', ('weekend', 0): 'Week-end détente',
    ('quotidien', 1): 'Tous les jours', ('quotidien', 0): 'Tous les jours',
}
STYLE_NAME = {'chic': 'chic', 'casual': 'décontracté', 'street': 'streetwear', 'boheme': 'bohème',
              'minimal': 'minimaliste', 'sport': 'sportswear', 'romantique': 'romantique', 'rock': 'rock'}


def _n(s) -> str:
    s = unicodedata.normalize('NFKD', str(s or '').lower().replace('’', "'"))
    return ''.join(c for c in s if not unicodedata.combining(c)).strip()


def styles_from_text(text: str) -> list[str]:
    """Styles named in a free sentence ('plutôt classique mais confortable' -> chic, casual)."""
    t = ' ' + re.sub(r'[^a-z ]', ' ', _n(text)) + ' '
    hits = []
    for s, words in KEYWORDS.items():
        n = sum(f' {w} ' in t for w in words.split() + [words]) + sum(1 for w in words.split(' ') if len(w) > 5 and w in t)
        if n:
            hits.append((n, s))
    return [s for _, s in sorted(hits, reverse=True)]


# ---------------------------------------------------------------- one item
def colours(it) -> list[str]:
    out = []
    for c in it.get('colors') or []:
        out += [_n(x) for x in str(c).split('/') if _n(x)]
    return out


def hue(c: str) -> str | None:
    """Colour family of a non-neutral colour ('bleu ciel' -> 'bleu'); None for neutrals / patterns."""
    if c in NEUTRAL or c in PATTERN:
        return None
    for fam in ('bleu', 'vert', 'rouge', 'rose', 'violet', 'jaune', 'orange', 'turquoise', 'bordeaux', 'corail'):
        if c.startswith(fam):
            return {'turquoise': 'bleu', 'bordeaux': 'rouge', 'corail': 'orange', 'violet': 'rose'}.get(fam, fam)
    return c


EVENING_FAB = {'satin', 'velours', 'taffetas', 'sequins', 'paillettes', 'lame'}
HEADWEAR = {'hat', 'beanie', 'cap'}


def evening(it) -> bool:
    """A piece made for the evening (satin, velvet, slip dress, bodycon): not for the office or every day."""
    name, fab = _n(it.get('name')), _n(it.get('fabric'))
    return it.get('family') in ('dress', 'lower', 'upper') and (
        fab in EVENING_FAB or 'nuisette' in name or 'denude' in name or (fab == 'maille_bandage' and it.get('family') == 'dress'))


def formality(it) -> float:
    cat, fab = it.get('category', ''), _n(it.get('fabric'))
    f = FORMAL.get(cat, 1.0)
    if cat in ('dress', 'skirt', 'top', 'set'):
        f += 1 if fab in DRESSY else (-0.5 if fab in CASUAL_FAB else 0)
    if cat in ('jacket', 'vest') and fab in ('lin', 'laine'):
        f += 0.7
    if cat in ('jacket', 'vest', 'coat') and fab in ('nylon', 'polaire', 'polyester'):
        f -= 0.7
    if cat == 'sneakers' and fab == 'cuir':
        f += 0.5
    if cat == 'pants' and fab == 'denim':
        f -= 1
    return max(0.0, min(3.0, f))


_TAGS = {}


def style_tags(it) -> dict[str, float]:
    k = (it.get('id'), it.get('name'))
    if k not in _TAGS:
        _TAGS[k] = _style_tags(it)
    return _TAGS[k]


def _style_tags(it) -> dict[str, float]:
    cat, fab = it.get('category', ''), _n(it.get('fabric'))
    sil, name = _n(it.get('silhouette')), _n(it.get('name'))
    cols = colours(it)
    t = dict.fromkeys(STYLES, 0.0)
    f = formality(it)
    t['chic'] += max(0.0, f - 1.2)
    t['casual'] += 1.0 if 0.5 <= f <= 1.5 else 0.3
    if cat in ('hoodie', 'sneakers', 'cap', 'shorts') or 'cargo' in name or 'dechire' in name \
            or (('oversize' in sil or 'ample' in sil or 'large' in sil) and cat in TOP | {'jeans', 'pants', 'jacket'}):
        t['street'] += 1.2
    if cat in ('hoodie', 'shorts', 'sneakers', 'cap', 'sports_bra', 'leggings') or fab in ('maille_bandage', 'polyester (maille)'):
        t['sport'] += 1.0 if cat != 'cap' else 0.5
    if fab in ('lin', 'mousseline', 'crochet', 'coton') and (cat in ONE_PIECE | {'skirt', 'shirt'}) or cat in ('sandals', 'hat') \
            or 'fleurs' in ' '.join(cols) or 'longue' in name or 'maxi' in _n(it.get('length')):
        t['boheme'] += 1.0
    if cols and all(c in NEUTRAL for c in cols) and not any(c in PATTERN for c in cols):
        t['minimal'] += 1.0 if ('droite' in sil or 'ajustee' in sil or not sil or sil == 'inconnue') else 0.6
    if cat in ('dress', 'skirt') and ('evasee' in sil or 'plissee' in sil or 'portefeuille' in sil or 'cintree' in sil) \
            or 'fleurs' in ' '.join(cols) or any(c.startswith(('rose', 'violet')) for c in cols) or cat in ('heels', 'necklace', 'earrings') \
            or 'bouffant' in name or 'smock' in name:
        t['romantique'] += 1.0
    if 'noir' in cols and (fab in ('cuir', 'denim', 'velours', 'taffetas') or cat in ('boots', 'jacket', 'belt')) \
            or 'dechire' in name or cat == 'boots':
        t['rock'] += 1.0
    if cat in ('hoodie', 'shorts') :
        t['chic'] = 0.0
    return t


def season_ok(it, season: str) -> bool:
    cat, fab, name = it.get('category', ''), _n(it.get('fabric')), _n(it.get('name'))
    if season == 'ete':
        return not (cat in ('coat', 'beanie', 'boots', 'scarf') or fab in ('laine', 'cachemire', 'polaire', 'velours')
                    or 'doudoune' in name or 'matelasse' in name)
    if season == 'hiver':
        return not (cat in ('shorts', 'sandals') or fab in ('lin',) and cat != 'shirt' or 'manches courtes' in name
                    or 'debardeur' in name or 'nuisette' in name)
    return True


# ---------------------------------------------------------------- morphology and quality
SHAPES = {'A': 'silhouette en A', 'V': 'silhouette en V', 'X': 'silhouette en X (sablier)', 'H': 'silhouette en H'}


def body_shape(bust=None, waist=None, hips=None):
    """A / V / X / H from tape measurements (same classes as the Mensurations page)."""
    if not (bust and hips):
        return None
    if hips - bust > 5:
        return 'A'
    if bust - hips > 5:
        return 'V'
    return 'X' if waist and waist / hips < 0.75 else 'H'


def _words(it):
    return ' '.join(_n(it.get(k)) for k in ('silhouette', 'name', 'length', 'caption'))


def shape_fit(it, shape):
    """(+score, reason) of a piece for a body shape: general dressing rules, read from cut / name / category."""
    if not shape or _role(it) in ('shoes', 'acc', None):
        return 0.0, None
    w, cat, role = _words(it), it.get('category', ''), _role(it)
    marked = any(k in w for k in ('cintre', 'ceintur', 'portefeuille', 'wrap', 'peplum', 'ajuste', 'fitted', 'belted'))
    flared = any(k in w for k in ('evase', 'plisse', 'trapeze', 'a-line', 'large', 'wide', 'flare', 'patineuse'))
    clingy = any(k in w for k in ('moulant', 'bodycon', 'cycliste', 'slim', 'skinny'))
    boxy = any(k in w for k in ('ample', 'oversize', 'droite', 'boxy'))
    structured = cat in ('blazer', 'jacket') or 'epaule' in w
    if shape == 'X':
        if marked or (clingy and role == 'one'):
            return 0.6, 'Coupe qui marque la taille : idéal pour ta silhouette en X'
        if boxy and role in ('one', 'top'):
            return -0.4, None
    if shape == 'A':
        if role in ('top', 'outer') and structured:
            return 0.6, 'Haut structuré qui équilibre tes hanches (silhouette en A)'
        if role in ('lower', 'one') and flared:
            return 0.5, 'Bas évasé qui flatte une silhouette en A'
        if role == 'lower' and clingy:
            return -0.6, None
    if shape == 'V':
        if role in ('lower', 'one') and flared:
            return 0.6, 'Bas ample qui équilibre tes épaules (silhouette en V)'
        if role in ('top', 'outer') and structured and 'epaule' in w:
            return -0.4, None
    if shape == 'H':
        if marked or (role == 'top' and 'crop' in w):
            return 0.6, 'Taille marquée qui dessine des courbes (silhouette en H)'
        if boxy and role == 'one':
            return -0.3, None
    return 0.0, None


NOBLE = {'laine', 'cachemire', 'soie', 'lin', 'coton bio', 'cuir', 'alpaga', 'mohair', 'tweed'}
SYNTH = {'polyester', 'acrylique', 'nylon', 'polyamide', 'elasthanne', 'viscose'}


def quality(it):
    """(-1..+1, reason) of the fabric: natural / noble fibres vs mostly synthetic (composition if known)."""
    comp = it.get('composition') or []
    if comp:
        nat = sum(float(c.get('pct') or 0) for c in comp if _n(c.get('fibre')) not in SYNTH)
        tot = sum(float(c.get('pct') or 0) for c in comp) or 100
        share = nat / tot
        if share >= 0.8:
            return 0.5, 'Matière de qualité : majoritairement naturelle'
        if share < 0.3:
            return -0.3, 'Matière surtout synthétique : moins respirante'
        return 0.0, None
    fab = _n(it.get('fabric'))
    if fab in NOBLE:
        return 0.4, 'Matière de qualité : ' + str(it.get('fabric'))
    if fab in SYNTH or fab == 'maille_bandage':
        return -0.2, None
    return 0.0, None


# ---------------------------------------------------------------- one look
def _role(it) -> str | None:
    fam, cat = it.get('family'), it.get('category', '')
    if fam in ('underwear', 'baby', 'kids'):        # kids (v60): only in kids_looks, never in an adult look
        return None
    if fam == 'shoes':
        return 'shoes'
    if fam == 'accessory':
        return 'acc'
    if fam in ('dress', 'set') or cat in ONE_PIECE:
        return 'one'
    if fam == 'lower' or cat in LOWER:
        return 'lower'
    if cat in OUTER - {'cardigan'}:
        return 'outer'
    return 'top'


def score_look(pieces, wanted: dict[str, float], occasion: str, liked: set[str] = frozenset(), shape=None, site=None):
    """(score, reasons) of a list of catalogue items worn together."""
    lo, hi, banned = OCC.get(occasion, OCC['quotidien'])
    reasons = []
    if any(p.get('category') in banned for p in pieces):
        return -99.0, []
    main = [p for p in pieces if _role(p) in ('top', 'lower', 'one', 'outer')]
    if sum(p.get('category') in HEADWEAR for p in pieces) > 1:
        return -99.0, []
    eve = any(evening(p) for p in main)
    if eve and occasion in ('travail', 'sport', 'vacances'):
        return -99.0, []
    fm = [formality(p) for p in main]
    f = sum(fm) / len(fm)
    s = 0.0
    if f < lo:
        s -= 3 * (lo - f)
    elif f > hi:
        s -= 2 * (f - hi)
    else:
        s += 1.0
    spread = max(fm) - min(fm)
    s -= 0.6 * max(0.0, spread - 1.5)                       # a hoodie with a satin skirt: no
    # style of every piece (main pieces count double)
    st = 0.0
    for p in pieces:
        t = style_tags(p)
        w = 2.0 if p in main else 0.7
        st += w * sum(wanted.get(k, 0) * v for k, v in t.items())
    s += st / (2 * len(main) + 0.7 * (len(pieces) - len(main)))
    # colours: neutrals + one accent family, a single patterned piece
    hues, pats, allc = set(), 0, []
    for p in pieces:
        c = colours(p)
        allc += c
        hues |= {h for h in map(hue, c) if h}
        pats += any(x in PATTERN for x in c) or (p.get('category') in TOP | ONE_PIECE and len(c) >= 3)
    if len(hues) <= 1:
        s += 0.8
        reasons.append('Couleurs harmonieuses' if hues else 'Palette neutre facile à porter')
    elif len(hues) == 2:
        s -= 0.2
    else:
        s -= 1.2 * (len(hues) - 2)
    if pats > 1:
        s -= 1.0
    if eve and occasion in ('quotidien', 'weekend'):
        s -= 1.0
    if eve and occasion == 'soiree':
        s += 0.3
    acc = [p for p in pieces if _role(p) == 'acc']
    if occasion in ('mariage', 'soiree', 'fete', 'travail'):
        s += 0.25 * min(2, sum(p.get('category') in JEWEL | {'bag', 'belt'} for p in acc))   # a dressed look is finished with jewellery / a bag
    if occasion in ('vacances',) and any(p.get('category') in ('sunglasses', 'hat') for p in acc):
        s += 0.2
    if liked and any(c in liked or (hue(c) or '') in liked for c in allc):
        s += 0.8
        reasons.append('Dans tes couleurs préférées')
    # dress codes
    if occasion == 'mariage':
        lead = [p for p in main if _role(p) in ('one', 'top', 'outer')]
        if any(colours(p) and colours(p)[0] in WHITE for p in lead if p.get('gender') == 'femme'):
            return -99.0, []                              # a guest never wears white
        reasons.append('Respecte le code : pas de blanc pour une invitée' if any(p.get('gender') == 'femme' for p in main) else 'Tenue habillée pour une cérémonie')
    if lo <= f <= hi:
        reasons.append({'mariage': 'Assez habillé pour un mariage', 'soiree': 'Parfait pour une soirée',
                        'travail': 'Correct pour le travail', 'fete': 'Assez habillé pour une fête',
                        'vacances': 'Léger pour les vacances', 'sport': 'Confortable pour bouger'}.get(occasion, 'Facile à porter au quotidien'))
    if spread <= 1.0:
        reasons.append('Pièces du même niveau d\'élégance')
    qual = [quality(p) for p in main]
    lead_synth = any(v < 0 for (v, _), p in zip(qual, main) if _role(p) in ('one', 'top', 'lower'))
    for p, (qv, qwhy) in zip(main, qual):            # morphology and fabric quality of the main pieces
        v, why = shape_fit(p, shape)
        s += v
        if why and why not in reasons:
            reasons.insert(0, why)
        s += 0.6 * qv
        if (qwhy and qv > 0 and not lead_synth and _role(p) in ('one', 'top', 'lower') and qwhy not in reasons
                and not any(r.startswith('Matière') for r in reasons)):
            reasons.append(qwhy)
    if site:
        same = sum(1 for p in pieces if p.get('site') == site)
        s += 0.4 * max(0, same - 1)
        if same > 1:
            reasons.insert(0, 'Pièces du même site : une seule commande')
    return s, reasons


def _candidates(items, gender, occasion, season):
    lo, hi, banned = OCC.get(occasion, OCC['quotidien'])
    by = {'top': [], 'lower': [], 'one': [], 'outer': [], 'shoes': [], 'acc': []}
    for it in items:
        if it.get('gender') not in (gender, 'unisexe', None) or it.get('category') in banned or not season_ok(it, season):
            continue
        r = _role(it)
        if r:
            by[r].append(it)
    return by


def looks_for(items, gender: str, styles, occasion='quotidien', season='toutes', liked=(), n=6,
              mode='propositions', bonus=None, shape=None, anchor=None):
    """Best distinct complete looks for one person. bonus(look) -> extra score (shared palette)."""
    styles = [s for s in styles if s in STYLES] or ['casual']
    if mode == 'relook':
        target = []
        for s in styles:
            target += [x for x in RELOOK[s] if x not in styles and x not in target]
        wanted = {s: 0.6 for s in styles} | {s: 1.0 for s in target[:2]}
    else:
        target = []
        wanted = {s: 1.0 for s in styles}
    liked = {_n(c) for c in liked}
    by = _candidates(items, gender, occasion, season)
    site = None
    if anchor is not None:                       # complete THIS article: every look is built around it
        r = _role(anchor)
        site = anchor.get('site')
        if r in by:
            by[r] = [anchor]
        if r == 'one':
            by['top'] = []
        elif r in ('top', 'lower'):
            by['one'] = []
        if r == 'outer':
            by['outer'] = [anchor]
    bases = [[o] for o in by['one']] + [[t, b] for t, b in itertools.product(by['top'], by['lower'])]
    # a coat is part of the look only when the season asks for it
    outers = ([] if anchor is not None and _role(anchor) == 'outer' else [None]) + [o for o in by['outer'] if o.get('category') not in ('coat', 'parka') or season in ('hiver', 'mi-saison')]
    if occasion in ('mariage', 'travail', 'soiree') and gender == 'homme':
        outers = by['outer'] or [None]                     # a man's ceremony look has a jacket
    if anchor is not None and _role(anchor) == 'outer':
        outers = [anchor]
    shoes = by['shoes'] or [None]
    accs = by['acc']
    def bridge(look):        # relooking: one piece she already likes + pieces of the new style
        if mode != 'relook':
            return 0.0
        mine = any(max(style_tags(p)[s] for s in styles) >= 1 for p in look if _role(p) != 'acc')
        new = any(max(style_tags(p)[s] for s in target[:2]) >= 1 for p in look if _role(p) != 'acc')
        return 0.8 if mine and new else 0.0

    stage = []
    for base in bases:
        for o in outers:
            if o is not None and (o.get('category') == 'cardigan' and base[0].get('category') == 'cardigan'
                                  or base[0].get('category') == 'coat_dress'):
                continue
            core = base + ([o] if o else [])
            # each combination keeps its best pair of shoes
            best = None
            for sh in shoes:
                look = core + ([sh] if sh else [])
                sc, why = score_look(look, wanted, occasion, liked, shape, site)
                if best is None or sc > best[0]:
                    best = (sc, look, why)
            if best[0] > -50:
                stage.append((best[0] + bridge(best[1]), best[1], best[2]))
    stage.sort(key=lambda x: -x[0])
    scored = []
    for sc, look, why in stage[:max(30, 6 * n)]:
            # up to two accessories that raise the score (no two of the same kind)
            for _ in range(2):
                add = None
                for a in accs:
                    if a in look or any(x.get('category') == a.get('category') for x in look):
                        continue
                    if a.get('category') in HEADWEAR and any(x.get('category') in HEADWEAR for x in look):
                        continue
                    s2, w2 = score_look(look + [a], wanted, occasion, liked, shape, site)
                    s2 += bridge(look + [a])
                    if s2 > sc + 0.02 and (add is None or s2 > add[0]):
                        add = (s2, a, w2)
                if add:
                    sc, look, why = add[0], look + [add[1]], add[2]
            if anchor is not None and _role(anchor) == 'acc' and anchor not in look:
                look = [x for x in look if x.get('category') != anchor.get('category')] + [anchor]
                sc, why = score_look(look, wanted, occasion, liked, shape, site)
            if bonus:
                sc += bonus(look)
            scored.append((sc, look, why))
    scored.sort(key=lambda x: -x[0])
    # diversity: a main piece appears in at most two looks, never the same base twice
    out, used, bases_seen = [], {}, set()
    for sc, look, why in scored:
        main = [p['id'] for p in look if _role(p) in ('top', 'lower', 'one')]
        key = tuple(sorted(main))
        lim = {p['id']: (99 if anchor is not None and p['id'] == anchor.get('id') else 2 if _role(p) in ('lower', 'outer') else 1) for p in look}
        main = main + [p['id'] for p in look if _role(p) == 'outer']
        if key in bases_seen or any(used.get(i, 0) >= lim[i] for i in main):
            continue
        bases_seen.add(key)
        for i in main:
            used[i] = used.get(i, 0) + 1
        out.append(_describe(look, sc, why, gender, occasion, styles, target, mode))
        if len(out) >= n:
            break
    return out


def _describe(look, sc, why, gender, occasion, styles, target, mode):
    tags = dict.fromkeys(STYLES, 0.0)
    for p in look:
        for k, v in style_tags(p).items():
            tags[k] += v
    main_style = max(target or styles, key=lambda s: tags[s])
    reasons = list(dict.fromkeys(why))
    if mode == 'relook':
        keep = [p for p in look if max(style_tags(p)[s] for s in styles) >= 1]
        reasons.insert(0, 'Relooking : un pas vers le style ' + STYLE_NAME[main_style])
        if keep:
            reasons.insert(1, 'On garde une pièce de ton style actuel')
    else:
        reasons.insert(0, 'Dans ton style ' + STYLE_NAME[main_style])
    title = TITLES.get((occasion, int(gender == 'femme')), 'Tous les jours')
    return {
        'title': title, 'style': main_style, 'score': round(float(sc), 2), 'gender': gender,
        'items': [{'id': p['id'], 'name': p.get('name'), 'role': _role(p), 'category': p.get('category'),
                   'thumb': p.get('image') or p.get('thumb'), 'colors': p.get('colors') or [],
                   'site': p.get('site'), 'url': p.get('source_url')} for p in look],
        'try': _try_ids(look), 'reasons': reasons[:6],
    }


def _try_ids(look):
    """Ids to try the look on in the mirror: a dress alone, or top + bottom."""
    one = [p['id'] for p in look if _role(p) == 'one']
    if one:
        return {'g': one[0]}
    top = [p for p in look if _role(p) == 'top'] or [p for p in look if _role(p) == 'outer']
    low = [p['id'] for p in look if _role(p) == 'lower']
    return {'top': top[0]['id'] if top else None, 'bottom': low[0] if low else None}


# ---------------------------------------------------------------- babies
def baby_looks(items, palette=None, n=3):
    """A complete baby outfit (bodysuit / sleepsuit / dress + hat + booties)."""
    baby = [it for it in items if it.get('family') == 'baby']
    base = [b for b in baby if b.get('category') in ('baby_bodysuit', 'baby_sleepsuit', 'baby_dress')]
    hats = [b for b in baby if b.get('category') == 'baby_hat'] or [None]
    feet = [b for b in baby if b.get('category') == 'baby_booties'] or [None]
    out = []
    for b, h, f in itertools.product(base, hats, feet):
        look = [x for x in (b, h, f) if x]
        hs = {hue(c) for p in look for c in colours(p)} - {None}
        sc = 1.0 - 0.8 * max(0, len(hs) - 1)
        if palette:
            sc += 1.0 * any(c in palette or (hue(c) or '') in palette for p in look for c in colours(p))
        out.append({'title': 'Bébé assorti', 'style': 'doux', 'score': round(sc, 2), 'gender': 'bebe',
                    'items': [{'id': p['id'], 'name': p.get('name'), 'role': 'baby', 'category': p.get('category'),
                               'thumb': p.get('image') or p.get('thumb'), 'colors': p.get('colors') or []} for p in look],
                    'try': {}, 'reasons': ['Tenue complète et douce pour bébé', 'Matières naturelles pour la peau de bébé']})
    out.sort(key=lambda x: -x['score'])
    return out[:n]


# ---------------------------------------------------------------- children 2-12 years (v60)
KIDS_TOP = {'kids_tshirt', 'kids_sweatshirt', 'kids_shirt'}
KIDS_LOWER = {'kids_jeans', 'kids_leggings', 'kids_skirt', 'kids_pants', 'kids_shorts'}
KIDS_GIRL_ONLY = {'kids_skirt', 'kids_dress', 'kids_leggings'}


def kids_looks(items, palette=None, n=4, season='toutes'):
    """Day outfits for a child: a dress, or a top + a bottom (+ the puffer jacket in winter / mid-season). Girls' and
    boys' pieces are not mixed (« mixte » goes with both); pyjamas are never in a day look. No try-on link: children's
    clothes are previewed on the 3D mannequin of the Enfants page only."""
    kids = [it for it in items if it.get('family') == 'kids']
    out = []
    for g in ('fille', 'garçon'):
        mine = [k for k in kids if k.get('gender') in (g, 'mixte') and (g == 'fille' or k.get('category') not in KIDS_GIRL_ONLY)]
        tops = [k for k in mine if k.get('category') in KIDS_TOP]
        lows = [k for k in mine if k.get('category') in KIDS_LOWER]
        ones = [[d] for d in mine if d.get('category') == 'kids_dress']
        outer = [k for k in mine if k.get('category') == 'kids_puffer']
        bases = ones + [[t, b] for t, b in itertools.product(tops, lows)]
        for base in bases:
            look = base + (outer[:1] if outer and season in ('hiver', 'mi-saison', 'toutes') else [])
            if season == 'ete':
                look = [p for p in look if p.get('category') != 'kids_puffer']
            hs = {hue(c) for p in look for c in colours(p)} - {None}
            sc = 1.0 - 0.6 * max(0, len(hs) - 1)
            if palette:
                sc += 1.0 * any(c in palette or (hue(c) or '') in palette for p in look for c in colours(p))
            if season == 'ete' and any(p.get('category') in ('kids_sweatshirt', 'kids_jeans') for p in look):
                sc -= 0.5
            if season == 'hiver' and any(p.get('category') == 'kids_shorts' for p in look):
                sc -= 1.0
            out.append({'title': 'Tenue fille' if g == 'fille' else 'Tenue garçon', 'style': 'enfant', 'score': round(sc, 2),
                        'gender': g,
                        'items': [{'id': p['id'], 'name': p.get('name'), 'role': 'kid', 'category': p.get('category'),
                                   'thumb': p.get('image') or p.get('thumb'), 'colors': p.get('colors') or []} for p in look],
                        'try': {}, 'reasons': ['Tenue complète pour enfant, couleurs assorties',
                                               "Aperçu sur le mannequin 3D de la page Enfants (pas d'essayage sur photo)"]})
    out.sort(key=lambda x: -x['score'])
    # alternate girls / boys so that both are shown
    girls = [o for o in out if o['gender'] == 'fille']
    boys = [o for o in out if o['gender'] == 'garçon']
    mixed = [o for pair in itertools.zip_longest(girls, boys) for o in pair if o]
    return mixed[:n]


# ---------------------------------------------------------------- groups
PALETTES = {   # shared palettes for a couple / a family: one accent family + neutrals
    'Bleu et blanc': {'bleu', 'blanc', 'bleu marine', 'bleu clair'},
    'Noir et doré': {'noir', 'dore'},
    'Beige et naturel': {'beige', 'creme', 'ivoire', 'marron', 'camel', 'beige rose'},
    'Vert nature': {'vert', 'kaki', 'beige', 'creme'},
    'Gris et noir': {'gris', 'gris anthracite', 'noir'},
    'Rouge et neutre': {'rouge', 'bordeaux', 'noir', 'blanc'},
}


def _palette_share(look, pal):
    cs = [c for p in look if _role(p) in ('top', 'lower', 'one', 'outer') for c in colours(p)]
    if not cs:
        return 0.0
    return sum(c in pal or (hue(c) or '') in pal for c in cs) / len(cs)


def group_looks(items, members, styles, occasion='quotidien', season='toutes', n=4):
    """Matching looks for several people. members: list of {'role': 'maman', 'gender': 'femme'|'homme'|'bebe'}.
    One result per shared palette: everybody's best look in that palette."""
    out = []
    for name, pal in PALETTES.items():
        group, total, ok = [], 0.0, True
        for m in members:
            if m.get('gender') == 'bebe':
                lk = baby_looks(items, pal, n=1)
            else:
                lk = looks_for(items, m['gender'], styles, occasion, season, n=1,
                               bonus=lambda look, pal=pal: 2.5 * _palette_share(look, pal))
            if not lk:
                ok = False
                break
            lk[0]['who'] = m.get('role') or m['gender']
            group.append(lk[0])
            total += lk[0]['score']
        if not ok:
            continue
        sig = tuple(it['id'] for g in group for it in g['items'] if it['role'] in ('top', 'lower', 'one', 'baby'))
        if any(sig == o['_sig'] for o in out):
            continue
        out.append({'palette': name, 'score': round(total / len(members), 2), 'people': group, '_sig': sig,
                    'reasons': ['Palette commune : ' + name, 'Même niveau d\'élégance pour tout le monde']})
    out.sort(key=lambda x: -x['score'])
    for o in out:
        o.pop('_sig')
    return out[:n]


MEMBERS = {
    'moi_femme': [{'role': 'moi', 'gender': 'femme'}],
    'moi_homme': [{'role': 'moi', 'gender': 'homme'}],
    'couple': [{'role': 'elle', 'gender': 'femme'}, {'role': 'lui', 'gender': 'homme'}],
    'famille': [{'role': 'maman', 'gender': 'femme'}, {'role': 'papa', 'gender': 'homme'}, {'role': 'bébé', 'gender': 'bebe'}],
    'maman_bebe': [{'role': 'maman', 'gender': 'femme'}, {'role': 'bébé', 'gender': 'bebe'}],
    'papa_bebe': [{'role': 'papa', 'gender': 'homme'}, {'role': 'bébé', 'gender': 'bebe'}],
    'enfants': [{'role': 'enfant', 'gender': 'enfant'}],
}
KIDS_NOTE = ("Le catalogue ne contient pas encore de vêtements enfant 2-12 ans (script add_kids.py) : "
             "seules les tenues bébé sont proposées.")


def propose(items, who='moi_femme', styles=(), style_text='', occasion='quotidien', season='toutes',
            liked=(), mode='propositions', n=8, measures=None, shape=None, anchor_id=None):
    """Entry point of /stylist/looks. measures {bust, waist, hips} or shape A/V/X/H -> morphology rules;
    anchor_id -> every look is built around that article (e.g. the one seen on a shop's site)."""
    m = measures or {}
    shape = shape if shape in SHAPES else body_shape(m.get('bust'), m.get('waist'), m.get('hips'))
    by_id = {it['id']: it for it in items}
    anchor = by_id.get(anchor_id) if anchor_id else None
    styles = [s for s in styles if s in STYLES]
    if style_text:
        styles += [s for s in styles_from_text(style_text) if s not in styles]
    styles = styles or ['casual']
    members = MEMBERS.get(who, MEMBERS['moi_femme'])
    res = {'who': who, 'styles': styles, 'occasion': occasion, 'season': season, 'mode': mode,
           'shape': shape, 'shape_name': SHAPES.get(shape), 'anchor': anchor_id if anchor else None,
           'looks': [], 'groups': [], 'notes': []}
    if anchor_id and not anchor:
        res['notes'].append("Article introuvable dans le catalogue : importe-le d'abord avec la page Importer.")
    if anchor is not None:
        if anchor.get('family') in ('baby', 'underwear', 'kids'):
            res['notes'].append('Cet article ne se complète pas en look.')
            return res
        members = [{'role': 'moi', 'gender': anchor.get('gender') or 'femme'}]
        q, why = quality(anchor)
        if why:
            res['notes'].append(why + ' (' + str(anchor.get('name')) + ')')
        res['looks'] = looks_for(items, members[0]['gender'], styles, occasion, season, liked, n, mode,
                                 shape=shape, anchor=anchor)
        if not res['looks']:
            res['notes'].append("Cet article ne convient pas à l'occasion choisie : essaie une autre occasion.")
        return res
    if any(m['gender'] == 'bebe' for m in members) and not any(it.get('family') == 'kids' for it in items):
        res['notes'].append(KIDS_NOTE)
    if len(members) == 1 and members[0]['gender'] == 'enfant':
        res['looks'] = kids_looks(items, set(_n(c) for c in liked) or None, n=n, season=season)
        if not res['looks']:
            res['notes'].append(KIDS_NOTE)
            res['looks'] = baby_looks(items, set(_n(c) for c in liked) or None, n=n)
    elif len(members) == 1 and members[0]['gender'] != 'bebe':
        res['looks'] = looks_for(items, members[0]['gender'], styles, occasion, season, liked, n, mode, shape=shape)
    elif len(members) == 1:
        res['looks'] = baby_looks(items, set(_n(c) for c in liked) or None, n=n)
    else:
        res['groups'] = group_looks(items, members, styles, occasion, season, n=max(2, n // 2))
    if not res['looks'] and not res['groups']:
        res['notes'].append("Pas assez d'articles dans le catalogue pour ce choix : essaie une autre occasion ou une autre saison.")
    return res
