"""SmartMirror AI — knowledge base for SmartStylist (RAG).

Static documents written for the demo shop (general textile knowledge, demo size chart,
care and fit guides, shop FAQ). Product sheets are generated at run time from catalog.json
(real OpenVTON captions) + the fabric guide below. Everything that is not a real
manufacturer fact is labelled as demo data in the documents themselves.
"""

DEMO_NOTE = ("> Données de démonstration SmartMirror AI : valeurs typiques, à remplacer par les "
             "fiches fabricant pour un usage réel.")

# ------------------------------------------------------------------ fabric guide
# stretch: none / low / medium / high  (used by the size recommender)
FABRICS = {
    'coton': {
        'keywords': ['cotton', 'coton', 'poplin', 'popeline'],
        'stretch': 'none', 'title': 'Coton',
        'text': """Fibre naturelle végétale. **Élasticité : nulle** (sauf coton mélangé à de l'élasthanne, indiqué « coton stretch »). Poids : léger (popeline) à moyen. Tombé : structuré, garde la forme de la coupe. Transparence : faible à moyenne pour le blanc et les tissus fins. Très respirant et agréable en été. Se froisse facilement.
**Conseil taille** : un coton sans élasthanne ne donne pas ; prendre la taille qui correspond au tour de poitrine et de taille, sans compter sur l'aisance du tissu.
**Entretien** : lavage 30–40 °C, repassage à température moyenne à haute ; peut rétrécir légèrement au premier lavage chaud.""",
    },
    'lin': {
        'keywords': ['linen', 'lin '],
        'stretch': 'none', 'title': 'Lin et mélanges de lin',
        'text': """Fibre naturelle très respirante, idéale par forte chaleur. **Élasticité : nulle.** Poids : moyen. Tombé : souple mais froissé, aspect naturel « vivant ». Transparence faible à moyenne selon le tissage. Un « mélange de lin » (lin + viscose ou coton) se froisse moins.
**Conseil taille** : coupe souvent ample ; en cas d'hésitation entre deux tailles, la plus grande est plus confortable.
**Entretien** : lavage 30–40 °C, repassage humide à haute température ; le froissé est normal.""",
    },
    'laine': {
        'keywords': ['wool', 'laine', 'tweed'],
        'stretch': 'low', 'title': 'Laine et mélanges de laine',
        'text': """Fibre animale chaude et respirante, régule la température. **Élasticité : faible** (la laine tissée donne un peu ; la maille de laine davantage). Poids : moyen à lourd. Tombé : structuré, idéal pour les robes-manteaux et coupes tailleur. Saison : automne–hiver.
**Conseil taille** : coupe structurée, peu d'aisance ; vérifier surtout la carrure (épaules) et le tour de poitrine.
**Entretien** : lavage à la main ou programme laine à froid, ou nettoyage à sec ; ne pas sécher en machine (feutrage).""",
    },
    'cachemire': {
        'keywords': ['cashmere', 'cachemire'],
        'stretch': 'medium', 'title': 'Cachemire',
        'text': """Fibre animale très douce, légère et chaude. Le plus souvent tricotée : **élasticité moyenne** (maille). Poids : léger à moyen. Tombé : souple, épouse le corps. Saison : automne–hiver, mi-saison.
**Conseil taille** : la maille s'adapte au corps ; pour un effet près du corps, prendre sa taille habituelle, pour un effet plus fluide la taille au-dessus.
**Entretien** : lavage à la main à froid avec lessive laine, séchage à plat ; risque de bouloches aux frottements.""",
    },
    'soie': {
        'keywords': ['silk', 'soie'],
        'stretch': 'none', 'title': 'Soie',
        'text': """Fibre animale naturelle, brillante et légère. **Élasticité : nulle** (sauf soie stretch). Tombé : très fluide. Transparence possible pour les soies fines. Thermorégulatrice.
**Conseil taille** : ne donne pas ; choisir selon le tour de poitrine et de hanches.
**Entretien** : nettoyage à sec ou lavage à la main à froid ; craint la transpiration et le soleil prolongé.""",
    },
    'satin': {
        'keywords': ['satin'],
        'stretch': 'low', 'title': 'Satin',
        'text': """Le satin est un **tissage** (pas une fibre) qui donne une face brillante ; souvent en polyester, parfois en soie. **Élasticité : faible** (nulle sans élasthanne). Tombé : fluide, glissant ; marque les formes et les plis. Pour les robes du soir et robes nuisette.
**Conseil taille** : un satin près du corps marque les zones serrées ; en cas de doute, prendre la taille au-dessus.
**Entretien** : lavage délicat à froid ou nettoyage à sec, repassage doux sur l'envers.""",
    },
    'mousseline': {
        'keywords': ['chiffon', 'mousseline', 'georgette', 'tulle'],
        'stretch': 'none', 'title': 'Mousseline (chiffon)',
        'text': """Tissu très léger et **transparent**, souvent en polyester ou en soie, porté avec une doublure. **Élasticité : nulle.** Tombé : très fluide et aérien, idéal pour les robes longues et les manches vaporeuses.
**Conseil taille** : les coupes en mousseline sont généralement amples ; la taille se choisit surtout d'après le tour de poitrine et la doublure.
**Entretien** : lavage à la main à froid, ne pas essorer ; repassage très doux.""",
    },
    'velours': {
        'keywords': ['velvet', 'velours'],
        'stretch': 'low', 'title': 'Velours',
        'text': """Tissu à poils courts, doux et profond, effet luxueux. **Élasticité : faible** (velours stretch avec élasthanne : moyenne). Poids : moyen à lourd. Tombé : souple, riche. Saison : automne–hiver, soirées.
**Conseil taille** : prendre sa taille habituelle ; le velours stretch permet d'être près du corps sans gêne.
**Entretien** : nettoyage à sec recommandé ; ne pas repasser à plat (écrase le poil), utiliser la vapeur.""",
    },
    'paillettes': {
        'keywords': ['sequin', 'sequined', 'sequinned', 'paillette', 'glitter'],
        'stretch': 'low', 'title': 'Paillettes (sequins)',
        'text': """Paillettes cousues sur une base en tulle ou en maille. **Élasticité : faible** (sauf base en maille stretch). Poids : moyen à lourd. Tombé : lourd et brillant. Peut gratter à l'intérieur des bras.
**Conseil taille** : ne donne presque pas ; ne pas choisir trop juste, surtout au tour de taille et de hanches.
**Entretien** : nettoyage à sec ou lavage à la main à l'envers ; ne pas repasser.""",
    },
    'maille_bandage': {
        'keywords': ['bandage', 'bodycon', 'stretch', 'elastane', 'spandex', 'jersey', 'ribbed', 'côtelé'],
        'stretch': 'high', 'title': 'Maille bandage et jersey stretch',
        'text': """Maille contenant de l'**élasthanne** (spandex). **Élasticité : forte** : le tissu épouse et maintient le corps. Poids : moyen. Tombé : moulant (bandage) ou fluide (jersey).
**Conseil taille** : se porte près du corps ; prendre sa taille habituelle, ou la taille en dessous pour un effet très gainant si les mensurations sont entre deux tailles.
**Entretien** : lavage 30 °C en programme délicat ; pas de sèche-linge (abîme l'élasthanne).""",
    },
    'crochet': {
        'keywords': ['crochet', 'crocheted', 'knit', 'knitted', 'tricot', 'maille'],
        'stretch': 'medium', 'title': 'Crochet et maille tricotée',
        'text': """Maille ajourée faite à l'aiguille ou au crochet, souvent en coton ou en viscose. **Élasticité : moyenne.** Transparence : ajourée, souvent portée avec une doublure ou un fond de robe. Tombé : souple, un peu lourd.
**Conseil taille** : la maille se détend à l'usage ; prendre sa taille habituelle.
**Entretien** : lavage à la main à froid, séchage à plat pour ne pas déformer.""",
    },
    'dentelle': {
        'keywords': ['lace', 'dentelle'],
        'stretch': 'low', 'title': 'Dentelle',
        'text': """Tissu ajouré décoratif (coton, polyester ou nylon). **Élasticité : faible** (dentelle stretch : moyenne). Transparence : élevée, souvent doublée.
**Conseil taille** : choisir selon le tour de poitrine ; les finitions dentelle (bordures) ne donnent pas.
**Entretien** : lavage à la main à froid, dans un filet ; ne pas essorer.""",
    },
    'viscose': {
        'keywords': ['viscose', 'rayon', 'modal'],
        'stretch': 'none', 'title': 'Viscose',
        'text': """Fibre artificielle issue de la cellulose, douce et fluide, respirante. **Élasticité : nulle.** Tombé : très fluide. Se froisse et peut rétrécir au lavage chaud.
**Conseil taille** : coupes souvent fluides ; prendre sa taille habituelle.
**Entretien** : lavage 30 °C délicat, repassage doux.""",
    },
    'polyester': {
        'keywords': ['polyester'],
        'stretch': 'none', 'title': 'Polyester',
        'text': """Fibre synthétique résistante, se froisse peu, sèche vite, peu respirante. **Élasticité : nulle** sans élasthanne.
**Conseil taille** : prendre sa taille habituelle.
**Entretien** : lavage 30–40 °C, repassage doux.""",
    },
}
STRETCH_FR = {'none': 'nulle', 'low': 'faible', 'medium': 'moyenne', 'high': 'forte'}
STRETCH_TOLERANCE_CM = {'none': 0, 'low': 2, 'medium': 4, 'high': 6}   # how much bigger than the chart a body may be


def fabric_guide_doc():
    parts = ["# Guide des tissus — propriétés typiques", DEMO_NOTE,
             "Ce guide décrit les propriétés **typiques** de chaque tissu. Une photo ne permet pas de mesurer "
             "l'élasticité ou le poids réels : la composition exacte figure sur l'étiquette ou la fiche fabricant."]
    for key, f in FABRICS.items():
        parts.append(f"## {f['title']}\n{f['text']}")
    return {'doc_id': 'guide-tissus', 'type': 'guide', 'title': 'Guide des tissus', 'text': '\n\n'.join(parts)}


# ------------------------------------------------------------------ size chart (demo brand, EU women)
SIZE_CHART = [  # size, bust, waist, hips (cm, body measurements)
    ('34', 80, 62, 88), ('36', 84, 66, 92), ('38', 88, 70, 96), ('40', 92, 74, 100),
    ('42', 96, 78, 104), ('44', 100, 82, 108), ('46', 104, 86, 112),
]


def size_chart_doc():
    rows = '\n'.join(f"| {s} | {b} | {w} | {h} |" for s, b, w, h in SIZE_CHART)
    text = f"""# Tableau des tailles — Boutique SmartMirror (robes femme, tailles EU)
{DEMO_NOTE}

Les valeurs sont des **mensurations du corps** (pas des dimensions du vêtement), en centimètres.

| Taille EU | Tour de poitrine | Tour de taille | Tour de hanches |
|---|---|---|---|
{rows}

## Comment prendre ses mensurations
- **Tour de poitrine** : mètre ruban à l'horizontale sur la partie la plus forte de la poitrine, sans serrer.
- **Tour de taille** : au creux de la taille, la partie la plus fine du buste, environ 2 cm au-dessus du nombril.
- **Tour de hanches** : sur la partie la plus forte des hanches et des fesses, pieds joints.
Se mesurer en sous-vêtements, debout, détendue. Une webcam ne permet pas de mesurer ces tours avec précision sans calibration : il vaut mieux les saisir à la main.

## Entre deux tailles
Si les mensurations tombent entre deux tailles : pour un tissu **sans élasticité** (coton, lin, soie, mousseline), prendre la plus grande ; pour une **maille stretch** (bandage, jersey), la plus petite convient souvent. Pour une jupe évasée (trapèze, plissée), le tour de hanches compte moins que le tour de taille et de poitrine.

## Correspondances indicatives
EU 34 ≈ FR 34 ≈ UK 6 ≈ US 2 ; EU 36 ≈ UK 8 ≈ US 4 ; EU 38 ≈ UK 10 ≈ US 6 ; EU 40 ≈ UK 12 ≈ US 8 ; EU 42 ≈ UK 14 ≈ US 10 ; EU 44 ≈ UK 16 ≈ US 12 ; EU 46 ≈ UK 18 ≈ US 14.
"""
    return {'doc_id': 'tableau-tailles', 'type': 'tailles', 'title': 'Tableau des tailles', 'text': text}


# ------------------------------------------------------------------ fit / morphology guide
FIT_GUIDE = """# Guide des coupes et de la morphologie
> Conseils de style généraux SmartMirror AI. Chaque morphologie est belle : ces conseils aident seulement à choisir une coupe selon l'effet recherché.

## Les coupes de robe
- **Trapèze (A-line)** : ajustée en haut, s'évase vers le bas. Flatteuse sur presque toutes les silhouettes, laisse de l'aisance aux hanches.
- **Évasée / patineuse** : taille marquée et jupe ample. Met en valeur la taille.
- **Fourreau / moulante (bodycon)** : suit le corps de la poitrine aux genoux ; demande une maille stretch ou une taille très juste.
- **Droite** : tombe sans marquer la taille ; confortable, effet décontracté.
- **Portefeuille (cache-cœur)** : croisée sur le devant, nouée à la taille ; s'ajuste facilement et marque la taille.
- **Nuisette (slip dress)** : fines bretelles, tissu fluide (satin, soie) ; se porte seule ou sur un t-shirt.
- **Robe-chemise / robe-manteau** : boutonnée devant, col et souvent manches ; structurée.

## Longueurs
- **Mini** : au-dessus du genou. **Genou**. **Midi** : entre le genou et la cheville, la plus polyvalente. **Maxi / longue** : jusqu'à la cheville.
Pour allonger la silhouette des personnes petites, une longueur au genou ou une midi avec talons fonctionne bien ; une maxi fluide convient aussi si elle n'est pas trop ample.

## Selon l'effet recherché
- **Marquer la taille** : coupes évasées, portefeuille, ceinture.
- **Équilibrer des épaules larges** : encolure en V, bretelles larges, jupe évasée.
- **Équilibrer des hanches plus larges** : haut structuré ou détaillé, jupe trapèze fluide.
- **Silhouette droite** : robes ceinturées ou portefeuille pour créer une taille.
- **Confort** : maille, coupes droites ou trapèze, tissus fluides.

## Occasions
- **Travail** : midi, coupes droites ou chemise, tissus structurés (laine, coton), couleurs sobres.
- **Soirée** : satin, velours, paillettes, mousseline longue.
- **Été / vacances** : coton, lin, viscose, imprimés.
- **Mariage (invitée)** : midi ou longue fluide, éviter le blanc.
"""

CARE_GUIDE = """# Guide d'entretien des robes
> Conseils généraux. L'étiquette du vêtement prévaut toujours.

## Règles générales
- Lire l'étiquette d'entretien avant le premier lavage.
- Laver les couleurs foncées à l'envers et à froid pour garder la couleur.
- Fermer les zips et boutons, utiliser un filet pour les tissus délicats (dentelle, mousseline, paillettes).
- Pas de sèche-linge pour la laine, le cachemire, l'élasthanne, la soie et la viscose.

## Symboles d'entretien courants
- **Bassine avec un chiffre** : température maximale de lavage. **Main dans la bassine** : lavage à la main.
- **Triangle barré** : pas d'eau de Javel. **Fer à repasser avec 1, 2 ou 3 points** : basse, moyenne ou haute température.
- **Cercle (P ou F)** : nettoyage à sec possible. **Carré avec un cercle barré** : pas de sèche-linge.

## Ranger
- Robes structurées (laine, robe-manteau) : sur cintre.
- Mailles (cachemire, crochet, bandage) : pliées, pour ne pas les déformer.
- Paillettes et velours : sur cintre, sans écraser.
"""

SHOP_FAQ = """# FAQ — Boutique SmartMirror et application
> Politique de la boutique de démonstration SmartMirror AI.

## Retours et échanges
Les robes peuvent être échangées ou retournées sous **30 jours**, non portées, avec leurs étiquettes. L'échange de taille est gratuit.

## Livraison
Livraison standard en 3 à 5 jours ouvrés, express en 24–48 h.

## Essayage virtuel : à quoi s'attendre
- Le mode **Live Preview** pose une image de la robe sur votre corps en temps réel : il donne une idée de la couleur, de la longueur et de la coupe, mais pas du drapé exact.
- Le mode **AI Realistic Render** produit en quelques secondes une image photoréaliste avec un modèle d'IA entraîné sur des robes.
- Aucun de ces modes ne mesure votre corps : pour la taille, saisissez vos mensurations (tour de poitrine, de taille, de hanches).

## Vie privée et caméra
- La caméra n'est activée qu'avec votre **accord explicite**.
- En Live Preview, les images sont traitées **sur votre appareil** et ne sont pas envoyées ni enregistrées.
- Pour le rendu réaliste, une photo est envoyée au serveur, utilisée pour le calcul puis **supprimée** ; elle n'est pas conservée par défaut.
- Vos mensurations ne sont utilisées que pour la recommandation de taille et peuvent être effacées à tout moment.

## Limites de l'assistant SmartStylist
SmartStylist répond à partir des fiches produits, du guide des tissus, du tableau des tailles et des guides de la boutique, en citant ses sources. S'il ne trouve pas l'information, il le dit. Les propriétés des tissus sont typiques : la fiche fabricant fait foi.
"""


def static_docs():
    return [fabric_guide_doc(), size_chart_doc(),
            {'doc_id': 'guide-coupes', 'type': 'guide', 'title': 'Guide des coupes et de la morphologie', 'text': FIT_GUIDE},
            {'doc_id': 'guide-entretien', 'type': 'guide', 'title': "Guide d'entretien", 'text': CARE_GUIDE},
            {'doc_id': 'faq-boutique', 'type': 'faq', 'title': 'FAQ boutique et application', 'text': SHOP_FAQ}]
