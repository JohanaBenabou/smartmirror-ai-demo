"""SmartMirror AI — SmartStylist: RAG assistant (retrieval + size recommender + LLM with citations).

Shared by notebook 04 (Colab) and the FastAPI backend. Heavy models (embedder, reranker, LLM)
are passed in, so this module stays importable without a GPU.
"""
import json
import math
import re
import time
import unicodedata
from collections import Counter

from corpus_docs import (FABRICS, SIZE_CHART, STRETCH_FR, STRETCH_TOLERANCE_CM, DEMO_NOTE, static_docs)

# ------------------------------------------------------------------ text utils
STOP = set("""le la les un une des du de d l et ou en au aux a à est sont pour par sur dans avec sans ce cette ces
mon ma mes ton ta tes son sa ses je tu il elle on nous vous ils elles qui que quoi quel quelle quels quelles
ne pas plus se s y the a an of to in on for and or is are it this that with my your be do does can i you what
which how est-ce comment""".split())


def norm(s):
    s = unicodedata.normalize('NFKD', s.lower())
    return ''.join(c for c in s if not unicodedata.combining(c))


def tokenize(s):
    return [t for t in re.findall(r"[a-z0-9_]+", norm(s)) if t not in STOP and len(t) > 1]


# ------------------------------------------------------------------ product sheets from catalog.json
ATTRS = {
    'longueur': [('maxi', 'longue (maxi)'), ('floor', 'longue (maxi)'), ('long dress', 'longue (maxi)'),
                 ('midi', 'midi'), ('knee', 'au genou'), ('mini', 'mini'), ('short dress', 'courte')],
    'manches': [('sleeveless', 'sans manches'), ('spaghetti', 'fines bretelles'), ('strap', 'bretelles'),
                ('off-the-shoulder', 'épaules dénudées'), ('one-shoulder', 'asymétrique (une épaule)'),
                ('long sleeve', 'manches longues'), ('puff', 'manches bouffantes'), ('short sleeve', 'manches courtes'),
                ('three-quarter', 'manches trois-quarts'), ('3/4', 'manches trois-quarts')],
    'coupe': [('a-line', 'trapèze'), ('fit-and-flare', 'évasée'), ('flared', 'évasée'), ('bodycon', 'moulante'),
              ('bandage', 'moulante'), ('wrap', 'portefeuille'), ('slip', 'nuisette'), ('shirt', 'robe-chemise'),
              ('pleated', 'plissée'), ('tiered', 'à volants étagés'), ('fitted', 'ajustée'), ('straight', 'droite'),
              ('shift', 'droite'), ('sheath', 'fourreau')],
    'encolure': [('v-neck', 'en V'), ('v neck', 'en V'), ('halter', 'américaine'), ('square', 'carrée'),
                 ('round', 'ronde'), ('crew', 'ronde'), ('collar', 'à col'), ('lapel', 'à revers')],
}
COLORS = {'white': 'blanc', 'black': 'noir', 'red': 'rouge', 'blue': 'bleu', 'navy': 'bleu marine',
          'green': 'vert', 'beige': 'beige', 'gray': 'gris', 'grey': 'gris', 'pink': 'rose', 'purple': 'violet',
          'yellow': 'jaune', 'brown': 'marron', 'cream': 'crème', 'ivory': 'ivoire', 'orange': 'orange',
          'gold': 'doré', 'silver': 'argenté', 'striped': 'rayé', 'floral': 'à fleurs'}
LOOSE_BOTTOM = {'trapèze', 'évasée', 'plissée', 'à volants étagés', 'robe-chemise', 'droite'}


def detect_fabric(caption):
    c = ' ' + norm(caption) + ' '
    for key, f in FABRICS.items():
        if any(k in c for k in f['keywords']):
            return key
    return None



# Fabrics that are close enough for the fabric guide to stay relevant (denim is a cotton, cashmere a wool…).
FABRIC_ALIASES = {'denim': ['coton'], 'coton bio': ['coton'], 'cachemire': ['cachemire', 'laine'],
                  'maille': ['crochet', 'maille_bandage'], 'polyester (maille)': ['polyester', 'maille_bandage'],
                  'taffetas': ['satin', 'soie'], 'polaire': ['polyester']}
FABRIC_NAMES = {  # extra names (EN / HE) used to see which fabric a question is about
    'coton': ['cotton', 'כותנה'], 'lin': ['linen', 'פשתן'], 'laine': ['wool', 'צמר'], 'cachemire': ['cashmere', 'קשמיר'],
    'soie': ['silk', 'משי'], 'satin': ['satin', 'סאטן'], 'mousseline': ['chiffon', 'mousseline', 'שיפון'],
    'velours': ['velvet', 'velours', 'קטיפה'], 'paillettes': ['sequin', 'paillette', 'פאייטים'],
    'maille_bandage': ['jersey', 'bandage', "ג'רסי"], 'crochet': ['crochet', 'knit', 'tricot', 'maille', 'סריג'],
    'dentelle': ['lace', 'dentelle', 'תחרה'], 'viscose': ['viscose', 'ויסקוזה'], 'polyester': ['polyester', 'פוליאסטר'],
}


def _name_pattern(name):
    """Whole-word match; Hebrew words may carry one or two prefix letters (ו ה ב ל מ ש כ)."""
    pre = '[והבלמשכ]{0,2}' if re.search('[\u0590-\u05ff]', name) else ''
    return r'(?<!\w)' + pre + re.escape(name) + r'(?!\w)'


def allowed_fabric_sections(fabric, question=''):
    """Titles of the fabric-guide sections that are about this garment's fabric or a fabric named in the question.
    The garment sheet already carries its own fabric facts: the other fabrics only add off-topic advice
    (velvet care for a puffer jacket…)."""
    keys = set()
    f = (fabric or '').strip().lower()
    if f in FABRICS:
        keys.add(f)
    keys.update(FABRIC_ALIASES.get(f, []))
    q = ' ' + norm(question) + ' '
    for key, fab in FABRICS.items():
        names = fab['keywords'] + FABRIC_NAMES.get(key, []) + [fab['title']]
        if any(n.strip() and re.search(_name_pattern(norm(n).strip()), q) for n in names):
            keys.add(key)
    return {FABRICS[k]['title'] for k in keys if k in FABRICS}


FABRIC_TITLES = {f['title'] for f in FABRICS.values()}


def off_topic_fabric(chunk, allowed):
    """A fabric-guide section about one fabric that is not in `allowed` (the guide's general part is kept)."""
    sec = chunk.get('section')
    return chunk.get('doc_id') == 'guide-tissus' and sec in FABRIC_TITLES and sec not in allowed

def parse_attributes(caption):
    c = norm(caption)
    out = {}
    for field, pairs in ATTRS.items():
        out[field] = next((fr for en, fr in pairs if en in c), None)
    out['couleurs'] = sorted({fr for en, fr in COLORS.items() if re.search(rf'\b{en}\b', c)})
    out['tissu'] = detect_fabric(caption)
    return out


def product_doc(item):
    a = parse_attributes(item['caption'])
    fab = FABRICS.get(a['tissu']) if a['tissu'] else None
    stretch = fab['stretch'] if fab else None
    lines = [f"# Fiche produit {item['id']} — {item['name']}", DEMO_NOTE,
             f"**Identifiant** : {item['id']}",
             f"**Description d'origine (OpenVTON, en anglais)** : {item['caption']}"]
    lines.append('## Caractéristiques visibles')
    for label, key in [('Couleur(s)', 'couleurs'), ('Longueur', 'longueur'), ('Manches / bretelles', 'manches'),
                       ('Coupe', 'coupe'), ('Encolure', 'encolure')]:
        v = a[key]
        v = ', '.join(v) if isinstance(v, list) else v
        lines.append(f"- {label} : {v if v else 'non précisé dans la description'}")
    lines.append('## Tissu')
    if fab:
        lines.append(f"Tissu indiqué dans la description : **{fab['title']}**. Élasticité typique : **{STRETCH_FR[stretch]}**. "
                     f"Propriétés détaillées : voir le guide des tissus, section « {fab['title']} ».")
        lines.append(fab['text'])
    else:
        lines.append("Le tissu n'est **pas précisé** dans la description : composition, élasticité et entretien "
                     "inconnus. Se fier à l'étiquette du vêtement.")
    lines.append('## Tailles et ajustement')
    lines.append(f"Tailles disponibles (boutique de démo) : {', '.join(s for s, *_ in SIZE_CHART)} (EU). "
                 "Voir le tableau des tailles de la boutique.")
    if a['coupe'] in LOOSE_BOTTOM:
        lines.append(f"Coupe {a['coupe']} : la jupe laisse de l'aisance aux hanches ; choisir surtout d'après le tour de poitrine et de taille.")
    elif a['coupe'] in {'moulante', 'fourreau', 'ajustée'}:
        lines.append(f"Coupe {a['coupe']} : la robe suit le corps ; poitrine, taille et hanches comptent toutes.")
    meta = {'dress_id': item['id'], 'fabric': a['tissu'] or 'inconnu', 'stretch': stretch or 'inconnue',
            'silhouette': a['coupe'] or 'inconnue', 'name': item['name']}
    return {'doc_id': f"produit-{item['id']}", 'type': 'produit', 'title': f"Fiche {item['id']} — {item['name']}",
            'text': '\n'.join(lines), 'meta': meta}


def build_corpus(catalog):
    return static_docs() + [product_doc(it) for it in catalog]


# ------------------------------------------------------------------ chunking (markdown-aware)
def chunk_doc(doc, max_chars=900, overlap=120):
    """Split on '## ' sections; long sections are cut on paragraph/line boundaries with a small overlap.
    Every chunk keeps the document title so it stays understandable on its own."""
    text = doc['text']
    title = doc['title']
    sections = re.split(r'\n(?=## )', text)
    chunks = []
    for sec in sections:
        head = sec.split('\n', 1)[0].lstrip('# ').strip()
        body = sec if sec.startswith('#') else sec
        if len(body) <= max_chars:
            pieces = [body]
        else:
            lines, pieces, cur = body.split('\n'), [], ''
            for ln in lines:
                if len(cur) + len(ln) + 1 > max_chars and cur:
                    pieces.append(cur)
                    cur = cur[-overlap:] + '\n' + ln
                else:
                    cur = (cur + '\n' + ln) if cur else ln
            if cur:
                pieces.append(cur)
        for p in pieces:
            prefix = f"[{title}]"
            chunks.append({'chunk_id': f"{doc['doc_id']}#{len(chunks)}", 'doc_id': doc['doc_id'], 'type': doc['type'],
                           'title': title, 'section': head, 'text': f"{prefix}\n{p.strip()}",
                           'dress_id': doc.get('meta', {}).get('dress_id', '')})
    return chunks


def chunk_corpus(docs, **kw):
    out = []
    for d in docs:
        out += chunk_doc(d, **kw)
    return out


# ------------------------------------------------------------------ BM25 (no external dependency)
class BM25:
    def __init__(self, texts, k1=1.5, b=0.75):
        self.toks = [tokenize(t) for t in texts]
        self.N = len(texts)
        self.avg = sum(map(len, self.toks)) / max(self.N, 1)
        self.df = Counter(t for doc in self.toks for t in set(doc))
        self.tf = [Counter(d) for d in self.toks]
        self.k1, self.b = k1, b

    def scores(self, query):
        q = tokenize(query)
        out = []
        for i, tf in enumerate(self.tf):
            s, L = 0.0, len(self.toks[i])
            for t in q:
                if t not in tf:
                    continue
                idf = math.log(1 + (self.N - self.df[t] + 0.5) / (self.df[t] + 0.5))
                s += idf * tf[t] * (self.k1 + 1) / (tf[t] + self.k1 * (1 - self.b + self.b * L / self.avg))
            out.append(s)
        return out


def rrf(rankings, k=60):
    """Reciprocal Rank Fusion of several ranked lists of indices."""
    score = Counter()
    for r in rankings:
        for rank, idx in enumerate(r):
            score[idx] += 1.0 / (k + rank + 1)
    return [i for i, _ in score.most_common()]


# ------------------------------------------------------------------ retriever
class Retriever:
    """modes: 'bm25', 'dense', 'hybrid' (RRF of both); optional cross-encoder reranking."""
    def __init__(self, chunks, embed_fn=None, collection=None, reranker=None):
        self.chunks = chunks
        self.bm25 = BM25([c['text'] for c in chunks])
        self.embed_fn, self.collection, self.reranker = embed_fn, collection, reranker
        self.idx = {c['chunk_id']: i for i, c in enumerate(chunks)}

    def _dense(self, query, n):
        res = self.collection.query(query_embeddings=[self.embed_fn([query])[0]], n_results=n)
        return [self.idx[i] for i in res['ids'][0]]

    def search(self, query, k=5, mode='hybrid', rerank=False, dress_id=None, pool=20, fabric_sections=None):
        t0 = time.perf_counter()
        if mode != 'dense':
            sc = self.bm25.scores(query)
            bm = sorted(range(len(self.chunks)), key=lambda i: -sc[i])
        else:
            bm = []
        if mode == 'bm25':
            order = bm
        else:
            dn = self._dense(query, pool)
            order = dn if mode == 'dense' else rrf([bm[:pool], dn])
        cand = order[:pool]
        if rerank and self.reranker is not None:
            sc = self.reranker.predict([(query, self.chunks[i]['text']) for i in cand])
            cand = [i for _, i in sorted(zip(sc, cand), key=lambda x: -x[0])]
        if fabric_sections is not None:   # about one garment: keep the fabric guide to its own fabric
            cand = [i for i in cand if not off_topic_fabric(self.chunks[i], fabric_sections)]
        top = cand[:k]
        if dress_id:   # the product the user is looking at is always given to the LLM (its 2 most relevant chunks)
            q_sc = self.bm25.scores(query)
            own = sorted([i for i, c in enumerate(self.chunks) if c['dress_id'] == dress_id], key=lambda i: -q_sc[i])
            top = own[:2] + [i for i in top if i not in own[:2]]
            top = top[:k + 1]
        return [self.chunks[i] for i in top], (time.perf_counter() - t0) * 1000


# ------------------------------------------------------------------ size recommender
def recommend_size(measures, stretch='none', silhouette=None, fit='normal'):
    """measures: dict with any of bust / waist / hips (cm, body).  stretch: none/low/medium/high/None.
    fit: 'ajusté' | 'normal' | 'ample'.  Returns the size, an explanation, zones and a confidence level."""
    dims = [d for d in ('bust', 'waist', 'hips') if measures.get(d)]
    if not dims:
        return {'size': None, 'confidence': 'aucune',
                'explanation': "Aucune mensuration fournie : saisir au moins le tour de poitrine, de taille ou de hanches."}
    known_stretch = stretch in STRETCH_TOLERANCE_CM
    # how many cm the body may exceed the chart: full stretch only for a fitted look, a third for a normal fit
    full = STRETCH_TOLERANCE_CM.get(stretch, 0)
    tol = full if fit == 'ajusté' else 0 if fit == 'ample' else full // 3
    loose_hips = silhouette in LOOSE_BOTTOM
    col = {'bust': 1, 'waist': 2, 'hips': 3}
    fr = {'bust': 'poitrine', 'waist': 'taille', 'hips': 'hanches'}
    choice = None
    for row in SIZE_CHART:
        ok = True
        for d in dims:
            allow = tol + (6 if (d == 'hips' and loose_hips) else 0)
            if measures[d] - row[col[d]] > allow:
                ok = False
        if ok:
            choice = row
            break
    notes = []
    if choice is None:
        choice = SIZE_CHART[-1]
        notes.append(f"Vos mensurations dépassent le tableau de la boutique (taille max {choice[0]}) : cette robe risque d'être trop petite.")
    idx = SIZE_CHART.index(choice)
    if fit == 'ample' and idx + 1 < len(SIZE_CHART):
        choice = SIZE_CHART[idx + 1]
        notes.append("Préférence « ample » : une taille au-dessus.")
    zones = []
    for d in dims:
        gap = choice[col[d]] - measures[d]          # >0 : room ; <0 : fabric must stretch
        if gap < 0:
            zones.append(f"{fr[d]} : près du corps (le tissu doit s'étirer d'environ {-gap:.0f} cm)")
        elif gap >= 6 and not (d == 'hips' and loose_hips):
            zones.append(f"{fr[d]} : ample (environ {gap:.0f} cm d'aisance)")
        else:
            zones.append(f"{fr[d]} : ajusté normalement ({gap:.0f} cm d'aisance)")
    if fit == 'ajusté' and stretch in ('medium', 'high'):
        notes.append("Préférence « ajusté » : on utilise toute l'élasticité de la maille (effet près du corps).")
    conf = 'élevée' if len(dims) == 3 and known_stretch else 'moyenne' if len(dims) >= 2 else 'faible'
    if not known_stretch:
        notes.append("Tissu non précisé : élasticité supposée nulle (choix prudent).")
    expl = (f"Taille recommandée : **{choice[0]}** (tableau de la boutique : poitrine {choice[1]}, taille {choice[2]}, "
            f"hanches {choice[3]} cm). Élasticité du tissu : {STRETCH_FR.get(stretch, 'inconnue')} "
            f"(tolérance {tol} cm)" + (" ; coupe ample aux hanches" if loose_hips else '') + ".")
    return {'size': choice[0], 'confidence': conf, 'explanation': expl, 'zones': zones, 'notes': notes,
            'used': dims}


SIZE_INTENT = re.compile(r"taille|size|mensuration|measure|serr|ample|tight|loose|fit\b|porter quelle|quelle pointure", re.I)


def size_block(reco):
    lines = [reco['explanation']] + [f"- {z}" for z in reco.get('zones', [])] + [f"- {n}" for n in reco.get('notes', [])]
    lines.append(f"Confiance : {reco['confidence']} (mensurations utilisées : {', '.join(reco.get('used', [])) or 'aucune'}).")
    return '\n'.join(lines)


# ------------------------------------------------------------------ prompt + answer
SYSTEM = """Tu es SmartStylist, l'assistant mode de la boutique SmartMirror.
Règles :
1. Réponds UNIQUEMENT à partir des SOURCES fournies. N'invente aucune information (prix, composition exacte, stock…).
2. Cite tes sources avec leur numéro entre crochets, par exemple [1] ou [2][3], juste après l'information.
3. Si les sources ne contiennent pas la réponse, dis clairement que tu ne disposes pas de cette information, sans inventer.
4. Réponds dans la langue de la question (français ou anglais), en 2 à 6 phrases claires.
5. Pour la taille, appuie-toi sur la source « Recommandation de taille » si elle est fournie et rappelle sa limite (mensurations saisies, pas mesurées par la caméra)."""


EN_WORDS = {'the', 'is', 'are', 'does', 'do', 'what', 'which', 'how', 'can', 'my', 'need', 'should', 'dress', 'size',
            'wash', 'this', 'it', 'see', 'through', 'stretch', 'wear', 'fit', 'a', 'an', 'of', 'for', 'with'}
FR_WORDS = {'le', 'la', 'les', 'est', 'robe', 'quelle', 'quel', 'comment', 'je', 'mon', 'ma', 'une', 'des', 'pour',
            'elle', 'cette', 'taille', 'puis', 'du', 'de', 'avec', 'sont', 'mes'}


def detect_lang(question):
    w = re.findall(r"[a-zà-ÿ']+", question.lower())
    en = sum(t in EN_WORDS for t in w)
    fr = sum(t in FR_WORDS for t in w) + 2 * bool(re.search(r"[éèêàùç]", question.lower()))
    return 'en' if en > fr else 'fr'


LANG_LINE = {
    'en': "RESPONSE LANGUAGE: ENGLISH ONLY. The sources are in French: translate what you use into English. Never answer in French. Garment words: robe = dress, jupe = skirt, haut = top, chemise = shirt, gilet = waistcoat/cardigan, escarpins = pumps, créoles = hoop earrings, vert d'eau = mint green.",
    'he': "שפת התשובה: עברית בלבד. המקורות בצרפתית: תרגם/י לעברית את מה שאת/ה משתמש/ת בו. אל תענה בצרפתית.",
    'fr': "LANGUE DE LA RÉPONSE : français.",
}
FR_HINT = re.compile(r"\b(le|la|les|des|est|pour|avec|une|du|pas|vous|tu|sont|dans)\b", re.I)


def wrong_language(answer, lang):
    """True when an answer asked in English / Hebrew came back in French (the sources are French)."""
    if lang == 'he':
        return (len(re.findall(r"[\u0590-\u05FF]", answer)) < 0.3 * max(1, len(re.findall(r"[A-Za-zÀ-ÿ\u0590-\u05FF]", answer)))
                or len(latin_words(answer)) >= 2)
    if lang == 'en':
        w = re.findall(r"[A-Za-zÀ-ÿ']+", answer)
        return len(FR_HINT.findall(answer)) > max(2, 0.06 * len(w))
    return False



LATIN_OK = {'cm', 'kg', 'xs', 'xl', 'xxl', 'smartmirror', 'smartstylist', 'ok'}


def latin_words(answer):
    """French / English words left in a Hebrew answer (codes such as dress_01 and sizes are allowed)."""
    text = re.sub(r"\[\d+(?:\s*,\s*\d+)*\]|\b[a-z]+_[a-z0-9_]+\b", ' ', answer)
    return [w for w in re.findall(r"[A-Za-zÀ-ÿ]{3,}", text) if w.lower() not in LATIN_OK]


_SENT = re.compile(r'(?<=[.!?:;])\s+')
_CITE = re.compile(r'\s*\[(\d+(?:\s*,\s*\d+)*)\]')
_LEAD = re.compile(r'^(\s*(?:[-*•]|\d+[.)])\s+)')


# English -> Hebrew: words the translation model gets wrong in clothing answers (« bust » became « to burst »,
# « viscose » « tyre », « linen » a transliteration). Before: a clearer English word; after: the right Hebrew word.
EN_BEFORE_HE = [(r'\bbusts?\b', 'chest'), (r'\bBusts?\b', 'Chest'), (r'\bmensurations\b', 'measurements')]
HE_AFTER = [('לפרוץ', 'לחזה'), ('צמיג', 'ויסקוזה'), ('לליין', 'לפשתן'), ('ללין', 'לפשתן'), ('הלין', 'הפשתן'),
            (' לין ', ' פשתן '), ('ואלור', 'קטיפה')]


def fix_he(text):
    for a, b in HE_AFTER:
        text = re.sub(r'(?<![\u0590-\u05FF])' + re.escape(a.strip()) + r'(?![\u0590-\u05FF])', b.strip(), text)
    return text


def translate_cited(answer, translate_fn):
    """Translate an answer sentence by sentence, keeping list markers and the [n] citations (put back at the end
    of their sentence) so the sources stay checkable. translate_fn(list of str) -> list of str."""
    pieces = []                                   # (line index, lead, text without citations, citations)
    lines = answer.split('\n')
    for li, line in enumerate(lines):
        lead = _LEAD.match(line)
        lead = lead.group(1) if lead else ''
        for sent in _SENT.split(line[len(lead):]):
            cites = ''.join(f' [{c}]' for c in _CITE.findall(sent))
            text = _CITE.sub('', sent).strip()
            if text:
                pieces.append((li, lead, text, cites))
                lead = ''
    src = [p[2] for p in pieces]
    for a, b in EN_BEFORE_HE:
        src = [re.sub(a, b, x) for x in src]
    out = [fix_he(x) for x in translate_fn(src)] if pieces else []
    new = [[] for _ in lines]
    for (li, lead, _, cites), tr in zip(pieces, out):
        tr = tr.strip()
        end = tr[-1] if tr and tr[-1] in '.!?:;' else ''
        new[li].append(lead + (tr[:-1] if end else tr) + cites + end)
    return '\n'.join(' '.join(x) for x in new).strip()


def build_messages(question, chunks, size_text=None, lang=None):
    src = []
    for i, c in enumerate(chunks, 1):
        src.append(f"[{i}] ({c['title']})\n{c['text']}")
    if size_text:
        src.append(f"[{len(chunks) + 1}] (Recommandation de taille calculée)\n{size_text}")
    lang = lang if lang in LANG_LINE else detect_lang(question)
    user = "SOURCES :\n\n" + "\n\n".join(src) + f"\n\nQUESTION : {question}\n{LANG_LINE[lang]}"
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content': user}]


def cited_numbers(answer):
    return sorted({int(n) for n in re.findall(r"\[(\d+)\]", answer)})


ABSTAIN = re.compile(r"ne dispose pas|n'ai pas|pas d'information|ne trouve pas|pas précisé|pas indiqué|pas mentionné|pas disponible|aucune information|"
                     r"ne contiennent pas|ne mentionnent pas|ne sais pas|don't have|do not have|no information|not (?:in|mentioned|specified|provided|available)", re.I)


class SmartStylist:
    def __init__(self, retriever, generate_fn, products_meta, k=4, mode='hybrid', rerank=True, translate_he=None):
        self.r, self.gen, self.meta = retriever, generate_fn, products_meta
        self.k, self.mode, self.rerank = k, mode, rerank
        # Hebrew: the small LLM mixes French words into Hebrew; with a translation model it answers in English
        # and the answer is translated sentence by sentence (citations kept).
        self.translate_he = translate_he

    def ask(self, question, dress_id=None, measures=None, fit='normal', lang=None, chunks=None):
        t0 = time.perf_counter()
        if chunks is None:
            fab = allowed_fabric_sections(self.meta.get(dress_id, {}).get('fabric'), question) if dress_id else None
            chunks, t_ret = self.r.search(question, k=self.k, mode=self.mode, rerank=self.rerank, dress_id=dress_id,
                                          fabric_sections=fab)
        else:
            t_ret = 0.0
        size_text, reco = None, None
        if measures and SIZE_INTENT.search(question):
            m = self.meta.get(dress_id, {}) if dress_id else {}
            reco = recommend_size(measures, m.get('stretch'), m.get('silhouette'), fit)
            size_text = size_block(reco)
        via_en = lang == 'he' and self.translate_he is not None
        msgs = build_messages(question, chunks, size_text, 'en' if via_en else lang)
        t1 = time.perf_counter()
        answer = self.gen(msgs)
        target = 'en' if via_en else lang
        if target in ('en', 'he') and wrong_language(answer, target):     # second chance: rewrite in the asked language
            tgt = 'English' if target == 'en' else 'Hebrew'
            answer = self.gen(msgs + [{'role': 'assistant', 'content': answer},
                                      {'role': 'user', 'content': f"Rewrite this answer entirely in {tgt}. Keep the [n] citations."}])
        if via_en:
            answer = translate_cited(answer, self.translate_he)
        t_gen = (time.perf_counter() - t1) * 1000
        n_src = len(chunks) + (1 if size_text else 0)
        cites = cited_numbers(answer)
        sources = [{'n': i + 1, 'doc_id': c['doc_id'], 'title': c['title'], 'section': c['section']}
                   for i, c in enumerate(chunks)]
        if size_text:
            sources.append({'n': n_src, 'doc_id': 'calcul-taille', 'title': 'Recommandation de taille calculée', 'section': ''})
        return {'answer': answer, 'citations': cites, 'sources': sources, 'size': reco,
                'citations_valid': all(1 <= c <= n_src for c in cites),
                'timing_ms': {'retrieval': round(t_ret, 1), 'generation': round(t_gen, 1),
                              'total': round((time.perf_counter() - t0) * 1000, 1)}}
