"""SmartMirror AI — explanations of the size endpoints in the user's language (fr / en / he).

The sizing code (garments.py, the RAG module's recommend_size, shoes.py, baby.py, lingerie.py, inclusive.py,
body_stats.py, product_import.py) writes its explanations in French, which stays the reference language. This module
turns those French sentences into English or Hebrew at the edge of the API, with templates: a sentence is matched
as a whole (exact phrase, or a pattern whose numbers / sizes are captured and put back), so a sentence is either fully
translated or left in French — never half translated. Numbers are written the way the language writes them
(decimal comma in French, decimal point in English and Hebrew) and units are translated (cm -> ס״מ).

Language of an answer: the `lang` field / query parameter (fr | en | he), else the request's Accept-Language
header, else French (unchanged behaviour for old clients).

    from . import i18n_server as L
    lang = L.pick(request, req.lang)
    return L.localize(result, lang)          # translates the display fields only (codes like 'fit', 'status' stay)
"""
import re
from typing import Optional

LANGS = ('fr', 'en', 'he')

# ------------------------------------------------------------------ language of the request
def from_accept_language(header: Optional[str]) -> Optional[str]:
    """Best supported language of an Accept-Language header ('he-IL,he;q=0.9,en;q=0.8' -> 'he'), or None."""
    best, best_q = None, -1.0
    for i, part in enumerate((header or '').split(',')):
        bits = part.strip().split(';')
        tag = bits[0].strip().lower()
        if not tag:
            continue
        q = 1.0
        for b in bits[1:]:
            b = b.strip()
            if b.startswith('q='):
                try:
                    q = float(b[2:])
                except ValueError:
                    q = 0.0
        base = tag.split('-')[0]
        base = 'he' if base == 'iw' else base
        if base in LANGS and q > best_q:      # equal q: the first one listed wins
            best, best_q = base, q
    return best


def pick(request=None, explicit: Optional[str] = None) -> str:
    if explicit in LANGS:
        return explicit
    if request is not None:
        q = request.query_params.get('lang') if hasattr(request, 'query_params') else None
        if q in LANGS:
            return q
        a = from_accept_language(request.headers.get('accept-language'))
        if a:
            return a
    return 'fr'


# ------------------------------------------------------------------ numbers and units
def num(s, lang):
    s = str(s)
    if lang == 'fr':
        return re.sub(r'(?<=\d)\.(?=\d)', ',', s)
    return re.sub(r'(?<=\d),(?=\d)', '.', s)


CM = {'en': 'cm', 'he': 'ס״מ'}
KG = {'en': 'kg', 'he': 'ק״ג'}

# ------------------------------------------------------------------ exact phrases: French -> (English, Hebrew)
PHRASES = {
    # zones, labels, verdicts, confidence, stretch
    'poitrine': ('bust', 'חזה'), 'taille': ('waist', 'מותניים'), 'hanches': ('hips', 'ירכיים'),
    'tour de poitrine': ('bust', 'היקף חזה'), 'tour de taille': ('waist', 'היקף מותניים'),
    'tour de hanches': ('hips', 'היקף ירכיים'), 'tour de dessous de poitrine': ('underbust', 'היקף מתחת לחזה'),
    'tour de taille (taille naturelle)': ('waist (natural waist)', 'היקף מותניים (מותן טבעית)'),
    'bust': ('bust', 'חזה'), 'waist': ('waist', 'מותניים'), 'hips': ('hips', 'ירכיים'),
    'trop serré': ('too tight', 'צר מדי'), 'près du corps': ('close-fitting', 'צמוד לגוף'), 'juste': ('right fit', 'מתאים'),
    'ample': ('loose', 'רפוי'),
    'à éviter : trop petit': ('avoid: too small', 'לא מומלץ: קטן מדי'), 'porté près du corps': ('close-fitting', 'צמוד לגוף'),
    'bonne taille': ('right size', 'מידה נכונה'), 'confortable / ample': ('comfortable / loose', 'נוח / רפוי'),
    'mensurations manquantes': ('measurements missing', 'חסרות מידות'),
    'élevée': ('high', 'גבוהה'), 'moyenne': ('medium', 'בינונית'), 'faible': ('low', 'נמוכה'), 'aucune': ('none', 'אין'),
    'bonne': ('good', 'טובה'), 'nulle': ('none', 'ללא'), 'forte': ('high', 'גבוהה'), 'inconnue': ('unknown', 'לא ידועה'),
    # size advice (recommend_size, garments.recommend)
    'Aucune mensuration fournie : saisir au moins le tour de poitrine, de taille ou de hanches.':
        ('No measurement given: enter at least the bust, waist or hip measurement.',
         'לא הוזנה אף מידה: הזיני לפחות היקף חזה, מותניים או ירכיים.'),
    'Préférence « ample » : une taille au-dessus.': ('“Loose” preference: one size up.', 'העדפה „רפוי”: מידה אחת מעל.'),
    "Préférence « ajusté » : on utilise toute l'élasticité de la maille (effet près du corps).":
        ("“Fitted” preference: the knit's full stretch is used (close-fitting look).",
         'העדפה „צמוד”: משתמשים בכל הגמישות של הבד (מראה צמוד לגוף).'),
    'Tissu non précisé : élasticité supposée nulle (choix prudent).':
        ('Fabric not stated: no stretch assumed (cautious choice).', 'הבד לא צוין: מניחים שאין לו גמישות (בחירה זהירה).'),
    'Taille calculée avec le tableau des tailles de cet article (fiche du vendeur).':
        ("Size calculated with this item's own size chart (seller's page).",
         'המידה חושבה לפי טבלת המידות של הפריט הזה (דף המוכר).'),
    # shoes / feet
    'pied mesuré': ('measured foot', 'כף רגל שנמדדה'), 'pointure habituelle': ('usual shoe size', 'מידת הנעליים הרגילה'),
    'estimée depuis la taille (ANSUR II)': ('estimated from height (ANSUR II)', 'הערכה לפי הגובה (ANSUR II)'),
    'mesure ton pied (talon contre un mur, sur une feuille) pour une pointure fiable':
        ('measure your foot (heel against a wall, on a sheet of paper) for a reliable size',
         'מדדי את כף הרגל (עקב צמוד לקיר, על דף נייר) כדי לקבל מידה אמינה'),
    'les pointures varient un peu selon les marques': ('shoe sizes vary a little between brands', 'מידות הנעליים משתנות מעט בין מותגים'),
    'longueur du pied hors limites : 8-35 cm': ('foot length out of range: 8-35 cm', 'אורך כף הרגל מחוץ לטווח: 8-35 ס״מ'),
    'pointure hors limites : 16-50': ('shoe size out of range: 16-50', 'מידת נעליים מחוץ לטווח: 16-50'),
    'donne la longueur du pied, ta pointure habituelle, ou ta taille':
        ('give the foot length, your usual shoe size, or your height', 'הזיני את אורך כף הרגל, את מידת הנעליים הרגילה או את הגובה'),
    'feuille non trouvée : pose une feuille blanche entière au sol, bien éclairée':
        ('sheet not found: put a whole white sheet of paper on the floor, well lit', 'הדף לא נמצא: הניחי דף לבן שלם על הרצפה, במקום מואר'),
    'pied non trouvé sur la feuille': ('foot not found on the sheet', 'כף הרגל לא נמצאה על הדף'),
    'pied non trouvé sur la feuille (objet trop petit)': ('foot not found on the sheet (object too small)', 'כף הרגל לא נמצאה על הדף (העצם קטן מדי)'),
    'le pied touche le bord de la feuille : la longueur peut être sous-estimée (mets tout le pied sur la feuille, dans le sens de la longueur)':
        ('the foot touches the edge of the sheet: the length may be underestimated (put the whole foot on the sheet, lengthwise)',
         'כף הרגל נוגעת בקצה הדף: ייתכן שהאורך נמדד קצר מדי (שימי את כל כף הרגל על הדף, לאורכו)'),
    'le pied semble posé en travers : mets-le dans le sens de la longueur de la feuille':
        ('the foot seems to be across the sheet: place it lengthwise', 'נראה שכף הרגל מונחת לרוחב: הניחי אותה לאורך הדף'),
    # baby
    'taille mesurée': ('measured length', 'אורך שנמדד'),
    "estimée depuis l'âge (courbes OMS)": ('estimated from age (WHO growth curves)', 'הערכה לפי הגיל (עקומות WHO)'),
    "estimé depuis l'âge (courbes OMS)": ('estimated from age (WHO growth curves)', 'הערכה לפי הגיל (עקומות WHO)'),
    'tour de tête mesuré': ('measured head circumference', 'היקף ראש שנמדד'),
    "mesure ton bébé allongé (de la tête au talon) : la taille conseillée sera bien plus sûre que l'âge écrit sur l'étiquette":
        ('measure your baby lying down (head to heel): the recommended size will be much safer than the age on the label',
         'מדדי את התינוק בשכיבה (מהראש עד העקב): המידה המומלצת תהיה בטוחה הרבה יותר מהגיל שעל התווית'),
    'tableaux types : les tailles varient selon les marques': ('typical charts: sizes vary between brands', 'טבלאות טיפוסיות: המידות משתנות בין מותגים'),
    "mesure le pied (debout sur une feuille, ou trace son contour) : une pointure ne se devine pas d'après l'âge":
        ('measure the foot (standing on a sheet of paper, or trace its outline): a shoe size cannot be guessed from age',
         'מדדי את כף הרגל (בעמידה על דף, או סמני את קו המתאר): אי אפשר לנחש מידת נעליים לפי הגיל'),
    'remesure le pied tous les 2 à 3 mois : un pied de bébé grandit vite':
        ("measure the foot again every 2 to 3 months: a baby's foot grows fast", 'מדדי שוב את כף הרגל כל 2 עד 3 חודשים: כף רגל של תינוק גדלה מהר'),
    'naissance': ('newborn', 'לידה'), '1 mois': ('1 month', 'חודש אחד'),
    "donne l'âge (mois) ou, mieux, la taille mesurée du bébé (cm)":
        ("give the age (months) or, better, the baby's measured length (cm)", 'הזיני את הגיל (בחודשים) או, עדיף, את האורך שנמדד (ס״מ)'),
    'taille du bébé hors limites : 40-100 cm': ("baby's length out of range: 40-100 cm", 'אורך התינוק מחוץ לטווח: 40-100 ס״מ'),
    'âge hors limites : 0 à 24 mois (au-delà, indique la taille mesurée)':
        ('age out of range: 0 to 24 months (beyond that, give the measured length)', 'גיל מחוץ לטווח: 0 עד 24 חודשים (מעבר לזה, הזיני את האורך שנמדד)'),
    'pied du bébé hors limites : 7-20 cm': ("baby's foot out of range: 7-20 cm", 'כף רגל התינוק מחוץ לטווח: 7-20 ס״מ'),
    "donne l'âge ou le tour de tête": ('give the age or the head circumference', 'הזיני את הגיל או את היקף הראש'),
    "sexe : 'F' (fille) ou 'M' (garçon)": ("sex: 'F' (girl) or 'M' (boy)", "מין: 'F' (בת) או 'M' (בן)"),
    # lingerie
    "aucune photo : l'aperçu se fait sur un mannequin construit avec tes mesures":
        ('no photo: the preview uses a mannequin built from your measurements', 'בלי תמונה: התצוגה נעשית על בובה שנבנתה לפי המידות שלך'),
    "le tour de poitrine doit dépasser le dessous de poitrine d'au moins 8 cm : vérifie les deux mesures":
        ('the bust must be at least 8 cm more than the underbust: check both measurements',
         'היקף החזה צריך להיות גדול לפחות ב-8 ס״מ מההיקף שמתחת לחזה: בדקי את שתי המידות'),
    'bonnet au-delà du J : une mesure en boutique spécialisée est conseillée':
        ('cup beyond J: a fitting in a specialist shop is advised', 'קאפ מעבר ל-J: מומלץ למדוד בחנות מתמחה'),
    'au-delà du 54 : vérifie le tableau de la marque': ("beyond 54: check the brand's chart", 'מעבר ל-54: בדקי את טבלת המותג'),
    'au-delà du 5XL : vérifie le tableau de la marque': ("beyond 5XL: check the brand's chart", 'מעבר ל-5XL: בדקו את טבלת המותג'),
    'donne au moins dessous de poitrine + poitrine, ou hanches (femme) / taille (homme)':
        ('give at least underbust + bust, or hips (women) / waist (men)', 'הזינו לפחות היקף מתחת לחזה + חזה, או ירכיים (נשים) / מותניים (גברים)'),
    # maternity
    "taille maternité = taille d'avant la grossesse (c'est ainsi que les marques maternité taillent)":
        ('maternity size = pre-pregnancy size (that is how maternity brands size their clothes)',
         'מידת הריון = המידה שלפני ההריון (כך מותגי ההריון קובעים מידות)'),
    'ta taille habituelle convient encore souvent ; préfère les tailles élastiques':
        ('your usual size often still fits; prefer elastic waistbands', 'המידה הרגילה שלך עדיין מתאימה לרוב; העדיפי מותניים גמישים'),
    'poitrine : prévois un peu plus de place (soutien-gorge souvent +1 bonnet)':
        ('bust: allow a little more room (bra often +1 cup)', 'חזה: השאירי קצת יותר מקום (חזייה לרוב +1 קאפ)'),
    "vêtements maternité de ta taille d'avant (bandeau ou ceinture réglable)":
        ('maternity clothes in your pre-pregnancy size (belly band or adjustable waist)',
         'בגדי הריון במידה שלפני ההריון (רצועת בטן או מותן מתכווננת)'),
    "le tour de ventre n'est pas une taille : c'est la place que le vêtement prévoit":
        ('the bump is not a size: it is the room the garment provides', 'היקף הבטן אינו מידה: זה המקום שהבגד מספק'),
    "vêtements maternité de ta taille d'avant ; robes et hauts avec de l'aisance au ventre":
        ('maternity clothes in your pre-pregnancy size; dresses and tops with room at the bump',
         'בגדי הריון במידה שלפני ההריון; שמלות וחולצות עם מרווח בבטן'),
    "poitrine : jusqu'à environ +2 bonnets ; préfère les matières extensibles":
        ('bust: up to about +2 cups; prefer stretchy fabrics', 'חזה: עד כ-2+ קאפים; העדיפי בדים נמתחים'),
    "donne ta taille habituelle d'avant la grossesse, ou ta taille et ton poids d'avant":
        ('give your usual pre-pregnancy size, or your height and pre-pregnancy weight',
         'הזיני את המידה הרגילה שלפני ההריון, או את הגובה והמשקל שלפני ההריון'),
    'semaines de grossesse : 0 à 42': ('weeks of pregnancy: 0 to 42', 'שבועות הריון: 0 עד 42'),
    'trop de segments indiqués': ('too many segments given', 'צוינו יותר מדי מקטעים'),
    # missing limbs (inclusive.py) and seated photo
    'main': ('hand', 'יד'), 'avant-bras et main': ('forearm and hand', 'אמה ויד'), 'bras entier': ('whole arm', 'זרוע שלמה'),
    'pied': ('foot', 'כף רגל'), 'sous le genou': ('below the knee', 'מתחת לברך'), 'jambe entière': ('whole leg', 'רגל שלמה'),
    'pantalon : fourche plus haute dans le dos, longueur mesurée assis':
        ('trousers: higher back rise, length measured seated', 'מכנסיים: מפשעה גבוהה יותר מאחור, אורך שנמדד בישיבה'),
    'hauts : un peu plus courts devant, sans boutons dans le dos':
        ('tops: a little shorter at the front, no buttons at the back', 'חולצות: מעט קצרות יותר מלפנים, בלי כפתורים בגב'),
    'tissus souples ; pas de poches arrière ni de coutures épaisses aux fesses':
        ('soft fabrics; no back pockets or thick seams at the seat', 'בדים רכים; בלי כיסים אחוריים או תפרים עבים בישבן'),
    "contour du corps non fiable sur ces photos : seule l'estimation par le squelette est utilisée":
        ('body outline not reliable on these photos: only the skeleton estimate is used', 'קו המתאר של הגוף לא אמין בתמונות האלה: משתמשים רק בהערכה לפי השלד'),
    'sans le poids, la marge est grande : indique ton poids (facultatif) pour une estimation bien plus précise':
        ('without the weight the margin is wide: give your weight (optional) for a much more precise estimate',
         'בלי המשקל טווח הטעות גדול: הזיני את המשקל (רשות) להערכה מדויקת הרבה יותר'),
    "taille estimée par l'IA (± 6 cm) : l'indiquer (facultatif) réduit la marge":
        ('height estimated by the AI (± 6 cm): entering it (optional) reduces the margin', 'הגובה הוערך על ידי ה-AI (± 6 ס״מ): הזנתו (רשות) מקטינה את טווח הטעות'),
    # body estimate
    'taille de soutien-gorge : conversion standard EU, précision supposée (± 8 cm à 95 %), non vérifiée sur ANSUR':
        ('bra size: standard EU conversion, assumed precision (± 8 cm at 95 %), not checked on ANSUR',
         'מידת חזייה: המרה אירופית סטנדרטית, דיוק משוער (± 8 ס״מ ב-95%), לא נבדק על ANSUR'),
    'taille hors limites : 120-220 cm': ('height out of range: 120-220 cm', 'גובה מחוץ לטווח: 120-220 ס״מ'),
    'poids hors limites : 30-250 kg': ('weight out of range: 30-250 kg', 'משקל מחוץ לטווח: 30-250 ק״ג'),
    'silhouette inconnue : A, H, V ou X': ('unknown silhouette: A, H, V or X', 'צללית לא מוכרת: A,‏ H,‏ V או X'),
    # product import (draft) warnings
    'Composition non trouvée : ajoute-la si elle est sur la fiche (ex. « 95 % polyester, 5 % élasthanne »).':
        ('Composition not found: add it if it is on the product page (e.g. “95 % polyester, 5 % elastane”).',
         'ההרכב לא נמצא: הוסיפי אותו אם הוא מופיע בדף המוצר (למשל „95% פוליאסטר, 5% אלסטן”).'),
    'Tableau des tailles non trouvé : colle-le ou ajoute une capture du guide des tailles. Sans lui, la taille est conseillée avec le tableau standard de la boutique de démo.':
        ("Size chart not found: paste it or add a screenshot of the size guide. Without it, the size is advised with the demo shop's standard chart.",
         'טבלת המידות לא נמצאה: הדביקי אותה או הוסיפי צילום מסך של מדריך המידות. בלעדיה, המידה מומלצת לפי הטבלה הרגילה של חנות ההדגמה.'),
    "Le tableau des tailles n'a ni poitrine, ni taille, ni hanches : il ne peut pas servir à conseiller la taille.":
        ('The size chart has no bust, waist or hips: it cannot be used to advise the size.',
         'בטבלת המידות אין חזה, מותניים או ירכיים: אי אפשר להשתמש בה כדי להמליץ על מידה.'),
    "Le tableau ne dit pas s'il donne les mesures du corps ou du vêtement : vérifie le choix ci-dessous.":
        ("The chart doesn't say whether it gives body or garment measurements: check the choice below.",
         'הטבלה לא מציינת אם המידות הן של הגוף או של הבגד: בדקי את הבחירה למטה.'),
    'Lecture des captures indisponible sur ce serveur (EasyOCR non installé) : colle le texte.':
        ('Reading screenshots is not available on this server (EasyOCR not installed): paste the text.',
         'קריאת צילומי מסך לא זמינה בשרת הזה (EasyOCR לא מותקן): הדביקי את הטקסט.'),
    "cette adresse ouvre une page de promotion ou d'accueil, pas la fiche de l'article":
        ("this address opens a promotion or home page, not the item's page", 'הכתובת הזו פותחת דף מבצע או דף בית, לא את דף הפריט'),
    "Shein bloque la lecture par un serveur : sur la page de l'article, clique sur l'extension « Essayer avec SmartMirror » (elle lit la page dans ton navigateur), ou ajoute des captures.":
        ('Shein blocks reading by a server: on the item\'s page, click the “Try with SmartMirror” extension (it reads the page in your browser), or add screenshots.',
         'Shein חוסמת קריאה על ידי שרת: בדף הפריט, לחצי על התוסף „Try with SmartMirror” (הוא קורא את הדף בדפדפן שלך), או הוסיפי צילומי מסך.'),
    "Utilise l'extension Chrome, ajoute des captures d'écran de la fiche ou colle son texte.":
        ("Use the Chrome extension, add screenshots of the product page or paste its text.",
         'השתמשי בתוסף ל-Chrome, הוסיפי צילומי מסך של דף המוצר או הדביקי את הטקסט שלו.'),
    "Donne un lien, des captures d'écran de la fiche ou colle son texte.":
        ('Give a link, screenshots of the product page, or paste its text.', 'הזיני קישור, צילומי מסך של דף המוצר או הדביקי את הטקסט שלו.'),
    "Fiche expirée ou inconnue : relance l'analyse depuis l'extension.":
        ('Product sheet expired or unknown: run the analysis again from the extension.', 'דף המוצר פג תוקף או לא מוכר: הפעילי שוב את הניתוח מהתוסף.'),
    # children 2-12 years (kids.py, v60)
    'stature mesurée': ('measured height', 'גובה שנמדד'),
    "vêtement enfant : la taille se calcule selon la stature de l'enfant (page Enfants, /kids/sizes)":
        ("children's garment: the size is worked out from the child's height (Kids page, /kids/sizes)",
         'בגד ילדים: המידה מחושבת לפי הגובה של הילד (עמוד ילדים, /kids/sizes)'),
    "aucune photo d'enfant : la taille vient seulement des chiffres saisis, rien n'est enregistré":
        ('no photo of the child: the size comes only from the numbers entered, nothing is stored',
         'אין שום תמונה של הילד: המידה מחושבת רק מהמספרים שהוזנו, ושום דבר לא נשמר'),
    "tableau type européen (désignation par la stature, norme EN 13402) : les tailles varient selon les marques, compare avec le tableau de la marque si tu l'as":
        ("typical European chart (sizes by body height, EN 13402 standard): sizes vary between brands, compare with the brand's chart if you have it",
         'טבלה אירופית טיפוסית (מידות לפי גובה, תקן EN 13402): המידות משתנות בין מותגים, השווי לטבלת המותג אם יש לך אותה'),
    "mesure ton enfant debout, sans chaussures, dos au mur : la taille conseillée sera bien plus sûre que l'âge écrit sur l'étiquette":
        ("measure your child standing, without shoes, back against a wall: the recommended size will be much safer than the age on the label",
         'מדדי את הילד בעמידה, בלי נעליים, עם הגב לקיר: המידה המומלצת תהיה בטוחה הרבה יותר מהגיל שעל התווית'),
    "plus grand que le 12 ans du tableau : passer aux tailles adolescent (14 ans) ou adulte XS":
        ('taller than the chart\'s 12 years: move to teen sizes (14 years) or adult XS', 'גבוה יותר ממידת 12 שנים בטבלה: לעבור למידות נוער (14 שנים) או XS למבוגרים'),
    "plus petit que le 2-3 ans du tableau : voir les tailles bébé (page Bébé)":
        ("smaller than the chart's 2-3 years: see the baby sizes (Baby page)", 'קטן יותר ממידת 2-3 שנים בטבלה: ראי את מידות התינוקות (עמוד תינוקות)'),
    "tour de poitrine au-delà du tableau enfant : regarde les tailles adolescent":
        ("chest beyond the children's chart: look at teen sizes", 'היקף החזה מעבר לטבלת הילדים: כדאי לבדוק מידות נוער'),
    "donne la taille de l'enfant (cm) ou, à défaut, son âge (ans)":
        ("give the child's height (cm) or, failing that, their age (years)", 'הזיני את הגובה של הילד (ס״מ) או, אם אין, את הגיל (בשנים)'),
    "taille de l'enfant hors limites : 80-175 cm": ("child's height out of range: 80-175 cm", 'גובה הילד מחוץ לטווח: 80-175 ס״מ'),
    "âge hors limites : 2 à 12 ans (avant 2 ans, voir la page Bébé)":
        ('age out of range: 2 to 12 years (under 2, see the Baby page)', 'גיל מחוץ לטווח: 2 עד 12 שנים (מתחת לגיל 2, ראי את עמוד התינוקות)'),
    'tour de poitrine hors limites : 40-100 cm': ('chest out of range: 40-100 cm', 'היקף החזה מחוץ לטווח: 40-100 ס״מ'),
    'tour de taille hors limites : 40-100 cm': ('waist out of range: 40-100 cm', 'היקף המותניים מחוץ לטווח: 40-100 ס״מ'),
    'robe enfant': ("kids' dress", 'שמלת ילדים'), 't-shirt enfant': ("kids' t-shirt", 'טישרט ילדים'),
    'sweat enfant': ("kids' sweatshirt", 'סווטשירט ילדים'), 'jean enfant': ("kids' jeans", 'ג׳ינס ילדים'),
    'legging enfant': ("kids' leggings", 'טייץ ילדים'), 'jupe enfant': ("kids' skirt", 'חצאית ילדים'),
    'chemise enfant': ("kids' shirt", 'חולצה מכופתרת לילדים'), 'pantalon enfant': ("kids' trousers", 'מכנסי ילדים'),
    'short enfant': ("kids' shorts", 'מכנסיים קצרים לילדים'), 'pyjama enfant': ("kids' pyjamas", 'פיג׳מת ילדים'),
    'doudoune enfant': ("kids' puffer jacket", 'מעיל פוך לילדים'),
}

# ------------------------------------------------------------------ sentence patterns
# Group names: n* = number (re-formatted), p* = phrase (translated with PHRASES / patterns), l* = comma list of phrases,
# s* = ' ; ' list of phrases, anything else = copied as it is (sizes such as 38, 75B, EU …).
_N = r'-?\d+(?:[.,]\d+)?'
PATTERNS = [
    (r"Taille recommandée : \*\*(?P<s>[^*]+)\*\* \(tableau de la boutique : poitrine (?P<a>[^,]+), taille (?P<b>[^,]+), "
     r"hanches (?P<c>.+?) cm\)\. Élasticité du tissu : (?P<p1>[^(]+?) \(tolérance (?P<n1>" + _N + r") cm\)(?P<loose> ; coupe ample aux hanches)?\.",
     "Recommended size: **{s}** (shop chart: bust {a}, waist {b}, hips {c} cm). Fabric stretch: {p1} (tolerance {n1} cm){loose}.",
     "מידה מומלצת: **{s}** (טבלת החנות: חזה {a}, מותניים {b}, ירכיים {c} ס״מ). גמישות הבד: {p1} (סבילות {n1} ס״מ){loose}.",
     {'loose': ('loose', '; loose cut at the hips', '; גזרה רחבה בירכיים')}),
    (r"(?P<p>poitrine|taille|hanches) : près du corps \(le tissu doit s'étirer d'environ (?P<n>" + _N + r") cm\)",
     '{p}: close-fitting (the fabric must stretch about {n} cm)', '{p}: צמוד לגוף (הבד צריך להימתח בכ-{n} ס״מ)'),
    (r"(?P<p>poitrine|taille|hanches) : ample \(environ (?P<n>" + _N + r") cm d'aisance\)",
     '{p}: loose (about {n} cm of ease)', '{p}: רפוי (מרווח של כ-{n} ס״מ)'),
    (r"(?P<p>poitrine|taille|hanches) : ajusté normalement \((?P<n>" + _N + r") cm d'aisance\)",
     '{p}: normal fit ({n} cm of ease)', '{p}: התאמה רגילה (מרווח של {n} ס״מ)'),
    (r"Vos mensurations dépassent le tableau de la boutique \(taille max (?P<s>[^)]+)\) : cette robe risque d'être trop petite\.",
     "Your measurements are beyond the shop's chart (largest size {s}): this garment may be too small.",
     'המידות שלך חורגות מטבלת החנות (המידה הגדולה ביותר {s}): הבגד עלול להיות קטן מדי.'),
    (r"(?P<p1>poitrine|tour de taille|hanches|tour de poitrine|tour de hanches) : (?P<p2>trop serré|près du corps|juste|ample) "
     r"\((?P<sg>[+−-])(?P<n>" + _N + r") cm(?:, tissu stretch ±(?P<n2>" + _N + r") cm)?\)",
     '{p1}: {p2} ({sg}{n} cm{stretch})', '{p1}: {p2} ({sg}{n} ס״מ{stretch})',
     {'stretch': ('n2', ', stretch fabric ±{n2} cm', ', בד נמתח ±{n2} ס״מ')}),
    (r'Indiquer au moins une mensuration utile pour ce vêtement \((?P<l>[^)]*)\)\.',
     'Enter at least one measurement that matters for this garment ({l}).', 'הזיני לפחות מידה אחת שרלוונטית לבגד הזה ({l}).'),
    (r'taille inconnue : (?P<s>.+)', 'unknown size: {s}', 'מידה לא מוכרת: {s}'),
    # baby labels
    (r'(?P<n>\d+) mois', '{n} months', '{n} חודשים'),
    (r'(?P<a>\d+)-(?P<b>\d+) mois', '{a}-{b} months', '{a}-{b} חודשים'),
    (r'(?P<a>\d+)-(?P<b>\d+) ans', '{a}-{b} years', '{a}-{b} שנים'),
    (r'(?P<p>.+?) \((?P<a>\d+)-(?P<b>\d+) cm\)', '{p} ({a}-{b} cm)', '{p} ({a}-{b} ס״מ)'),
    # children (kids.py, v60)
    (r"(?P<p>.+?) : pas d'essayage sur photo pour les vêtements enfant \(protection des enfants\), l'aperçu se fait sur le mannequin 3D de la page Enfants",
     "{p}: no photo try-on for children's clothes (child protection), the preview is on the 3D mannequin of the Kids page",
     '{p}: אין מדידה על תמונה לבגדי ילדים (הגנה על ילדים), התצוגה המקדימה נעשית על הבובה התלת־ממדית בעמוד ילדים'),
    (r"tour de poitrine (?P<n>\d+) cm : taille plus grande \((?P<pa>\d+-\d+ ans)\) pour être à l'aise, manches et jambes un peu longues \(à retrousser\)",
     'chest {n} cm: a larger size ({pa}) to be comfortable, sleeves and legs a little long (roll them up)',
     'היקף חזה {n} ס״מ: מידה גדולה יותר ({pa}) לנוחות, השרוולים והרגליים קצת ארוכים (לקפל)'),
    (r"tour de taille (?P<n>\d+) cm : pour les bas, prends (?P<pa>\d+-\d+ ans) ou une taille élastique / réglable",
     'waist {n} cm: for bottoms, take {pa} or an elastic / adjustable waist', 'היקף מותניים {n} ס״מ: לתחתונים, קחי {pa} או מותן גמיש / מתכוונן'),
    (r"tour de taille (?P<n>\d+) cm, plus fin que le tableau : choisis un bas à taille réglable \(boutonnière élastique\)",
     'waist {n} cm, slimmer than the chart: choose bottoms with an adjustable waist (elastic buttonhole)',
     'היקף מותניים {n} ס״מ, צר יותר מהטבלה: בחרי תחתון עם מותן מתכוונן (גומי פנימי עם כפתור)'),
    # lingerie
    (r"dessous de poitrine entre deux tours \((?P<n>" + _N + r") cm\) : essaie aussi (?P<s>\S+) \(même volume de bonnet\)",
     'underbust between two band sizes ({n} cm): also try {s} (same cup volume)',
     'היקף מתחת לחזה בין שתי מידות ({n} ס״מ): נסי גם {s} (אותו נפח קאפ)'),
    (r'bonnet proche du (?P<c>\S+) : si le haut du bonnet marque, prends le bonnet au-dessus',
     'cup close to {c}: if the top of the cup digs in, take the next cup up', 'קאפ קרוב ל-{c}: אם החלק העליון של הקאפ לוחץ, קחי קאפ אחד מעל'),
    (r'bonnet proche du (?P<c>\S+) : si le bonnet baille, prends le bonnet en dessous',
     'cup close to {c}: if the cup gapes, take the next cup down', 'קאפ קרוב ל-{c}: אם הקאפ לא צמוד, קחי קאפ אחד מתחת'),
    (r'tu es à (?P<n>' + _N + r') cm de la taille au-dessus : les modèles sans élasthanne peuvent serrer',
     'you are {n} cm from the next size up: models without elastane may feel tight',
     'נשארו {n} ס״מ עד המידה הבאה: דגמים בלי אלסטן עלולים ללחוץ'),
    (r'tu es à (?P<n>' + _N + r') cm de la taille au-dessus', 'you are {n} cm from the next size up', 'נשארו {n} ס״מ עד המידה הבאה'),
    (r'(?P<p>[^:]+) : valeur attendue entre (?P<a>' + _N + r') et (?P<b>' + _N + r') cm',
     '{p}: expected value between {a} and {b} cm', '{p}: ערך צפוי בין {a} ל-{b} ס״מ'),
    # inclusive / body
    (r'poids corrigé pour (?P<l>.+) : (?P<a>' + _N + r') → (?P<b>' + _N + r') kg',
     'weight corrected for {l}: {a} → {b} kg', 'משקל מתוקן עבור {l}: מ-{a} ל-{b} ק״ג'),
    (r'photo assise : seul le contour de la poitrine est utilisé ; (?P<s>.+)',
     'seated photo: only the bust outline is used; {s}', 'תמונה בישיבה: משתמשים רק בקו המתאר של החזה; {s}'),
    (r"segment inconnu : (?P<a>.+?) \(au choix : (?P<l>.+)\)", 'unknown segment: {a} (choose from: {l})', 'מקטע לא מוכר: {a} (לבחירה: {l})'),
    (r"IMC (?P<n>" + _N + r") en dehors des données d'apprentissage \((?P<a>" + _N + r")-(?P<b>" + _N + r")\) : marge élargie",
     'BMI {n} outside the training data ({a}-{b}): wider margin', 'BMI {n} מחוץ לנתוני האימון ({a}-{b}): טווח טעות רחב יותר'),
    (r'modèle indisponible pour : (?P<s>.+)', 'model unavailable for: {s}', 'המודל לא זמין עבור: {s}'),
    # product import
    (r"(?P<n>\d+) libellé\(s\) de taille mal lu\(s\) sur la capture \(S, M, L…\) : déduit\(s\) de l'ordre des tailles, vérifie le tableau\.",
     '{n} size label(s) misread on the screenshot (S, M, L…): deduced from the order of sizes, check the chart.',
     '{n} תוויות מידה נקראו לא נכון בצילום המסך (S,‏ M,‏ L…): הוסקו מסדר המידות, בדקי את הטבלה.'),
    (r'Lien : (?P<p>.+?)\. (?P<p2>(?:Shein|Utilise) .+)', 'Link: {p}. {p2}', 'קישור: {p}. {p2}'),
    (r'page injoignable \((?P<s>\w+)\)', 'page unreachable ({s})', 'הדף לא נגיש ({s})'),
    (r'le site refuse la lecture automatique \(code (?P<s>\d+)\)', 'the site refuses automatic reading (code {s})', 'האתר מסרב לקריאה אוטומטית (קוד {s})'),
    (r'erreur (?P<s>\d+)', 'error {s}', 'שגיאה {s}'),
]
PATTERNS = [(re.compile(p[0]), p[1], p[2], p[3] if len(p) > 3 else {}) for p in PATTERNS]


def _units(text, lang):
    """French units left inside a copied value (e.g. '75B (12.5 cm)') -> the language's units."""
    if lang == 'he':
        text = re.sub(r'(?<=\d) ?cm\b', ' ס״מ', text)
        text = re.sub(r'(?<=\d) ?kg\b', ' ק״ג', text)
    return text


def _render(m, tpl_en, tpl_he, optional, lang):
    i = 0 if lang == 'en' else 1
    vals = {}
    for k, v in m.groupdict().items():
        if v is None:
            vals[k] = None
        elif k.startswith('n'):
            vals[k] = num(v, lang)
        elif k.startswith('p'):
            vals[k] = translate(v.strip(), lang)
        elif k.startswith('l'):
            vals[k] = ', '.join(translate(x.strip(), lang) for x in v.split(',') if x.strip())
        elif k.startswith('s') and k != 'sg' and ' ; ' in v:
            vals[k] = '; '.join(translate(x.strip(), lang) for x in v.split(' ; '))
        elif k.startswith('s') and k != 'sg' and v in PHRASES:
            vals[k] = translate(v, lang)
        else:
            vals[k] = _units(v, lang)
    for k, (group, en, he) in optional.items():   # optional part of the sentence: shown when its group matched
        vals[k] = (en, he)[i].format(**{g: (x or '') for g, x in vals.items()}) if vals.get(group) else ''
    return (tpl_en if lang == 'en' else tpl_he).format(**{g: (x if x is not None else '') for g, x in vals.items()})


def translate(text, lang):
    """One French sentence -> lang. Unknown sentences are returned unchanged (French)."""
    if lang not in ('en', 'he') or not isinstance(text, str) or not text.strip():
        return text
    s = text.strip()
    hit = PHRASES.get(s)
    if hit:
        return hit[0 if lang == 'en' else 1]
    for rx, en, he, opt in PATTERNS:
        m = rx.fullmatch(s)
        if m:
            return _render(m, en, he, opt, lang)
    if ' ; ' in s:                              # several clauses joined by « ; »
        parts = [translate(p, lang) for p in s.split(' ; ')]
        if any(p != q for p, q in zip(parts, s.split(' ; '))):
            return '; '.join(parts)
    return text


# fields that hold text for people (codes such as 'fit', 'status', 'zone', 'family' are never touched)
TEXT_KEYS = {'explanation', 'chosen_verdict', 'zones', 'notes', 'verdict', 'label', 'text', 'zone_fr', 'advice', 'method', 'note', 'rule',
             'privacy', 'warnings', 'label_by_age', 'confidence', 'size', 'by_height', 'age_label'}


def localize(obj, lang, keys=TEXT_KEYS, _key=None):
    """Copy of a JSON-like result with its display texts in `lang` (French: returned as it is)."""
    if lang not in ('en', 'he'):
        return obj
    if isinstance(obj, dict):
        return {k: localize(v, lang, keys, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [localize(v, lang, keys, _key) for v in obj]
    if isinstance(obj, str) and _key in keys:
        return translate(obj, lang)
    return obj


def error(msg, lang):
    """Message of a 422 raised from a ValueError of the sizing code."""
    return translate(str(msg), lang)
