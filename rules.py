import os
import re

RULES_VERSION = '2026-12-21.01'
LAW_ABBRS = {'вс', 'кс', 'вас', 'гк', 'гпк', 'жк', 'ск', 'нк', 'зк', 'тк', 'ук', 'кас', 'апк', 'коап'}
from functools import lru_cache

# --- natasha: ленивая загрузка; если пакета нет, работают только регулярки ---
_nlp = {"done": False, "segmenter": None, "morph": None, "tagger": None, "doc": None, "error": None}


def get_nlp():
    """Возвращает (segmenter, morph, tagger). Модель грузится один раз на процесс."""
    if not _nlp["done"]:
        _nlp["done"] = True
        try:
            from natasha import Segmenter, MorphVocab, NewsEmbedding, NewsNERTagger, Doc
            _nlp["segmenter"] = Segmenter()
            _nlp["morph"] = MorphVocab()
            _nlp["tagger"] = NewsNERTagger(NewsEmbedding())
            _nlp["doc"] = Doc
        except Exception as e:  # нет natasha / нет модели / нет pkg_resources
            _nlp["error"] = f"{type(e).__name__}: {e}"
    return _nlp["segmenter"], _nlp["morph"], _nlp["tagger"]


def nlp_error():
    return _nlp["error"]


CADASTRE_RE = r'(?<!\d)\d{2}:\d{2}:\d{6,7}:\d+(?!\d)'
ACCOUNT_RE = r'(?<!\d)\d{20}(?!\d)'
CAR_RE = r'(?<![А-ЯЁа-яёA-Za-z0-9])[АВЕКМНОРСТУХ]\s?\d{3}\s?[АВЕКМНОРСТУХ]{2}\s?\d{2,3}(?![А-ЯЁа-яёA-Za-z0-9])'
ORG_FORMS = (
    r'(?:ООО|ОАО|ЗАО|ПАО|АО|НАО|АНО|НКО|ТСЖ|СНТ|ДНТ|ГСК|ЖСК|КФХ'
    r'|ФГУП|ФГБУ|ФГКУ|ФКУ|ФГБОУ|ФГАОУ|ФГБУЗ'
    r'|ГУП|ГБУ|ГБУЗ|ГКУ|ГКУЗ|ГАУ|ГАУЗ|ГП|ГБОУ|ГБДОУ|ГАОУ|ГКОУ'
    r'|МБУ|МКУ|МУП|МБОУ|МБДОУ|МАДОУ|МКДОУ|МБУЗ|МУЗ'
    r'|Обществ[а-яё]+\s+с\s+ограниченной\s+ответственностью'
    r'|(?:Публичн[а-яё]+\s+|Непубличн[а-яё]+\s+|Закрыт[а-яё]+\s+|Открыт[а-яё]+\s+)?[Аа]кционерн[а-яё]+\s+обществ[а-яё]+'
    r'|Государственн[а-яё]+\s+(?:бюджетн|казенн|автономн)[а-яё]+\s+учреждени[а-яё]+(?:\s+здравоохранения)?'
    r'|Муниципальн[а-яё]+\s+(?:бюджетн|казенн|автономн)[а-яё]+\s+учреждени[а-яё]+'
    r'|[Сс]овхоз[а-яё]*|[Кк]олхоз[а-яё]*'
    r'|[Аа]дминистраци[а-яё]+\s+муниципального\s+образования'
    r')'
)
# форма + возможная аббревиатура (ООО ПКО «…») + название в кавычках
# Сбербанк и все его написания: «Сбербанк России», «Сбербанке», «Сбер Банк», «Сбер», «СБЕР», «Сбербанк Онлайн»
SBER_RE = re.compile(r'(?<![А-ЯЁа-яёA-Za-z])(?:(?:ПАО|ОАО|ЗАО|АО|ООО)\s+)?(?:Сбер(?:банк[а-яё]*|Банк[а-яё]*)?|СБЕР(?:БАНК[а-яё]*)?)(?:\s+(?:[Оо]нлайн|[Бб]анк[а-яё]*|России|РФ))?(?![А-ЯЁа-яёA-Za-z])')
SETTLEMENT_STOP = {'федеральное', 'муниципальное', 'городское', 'сельское', 'поселковое'}
SETTLEMENT_MO_RE = re.compile(r'(?<![А-ЯЁа-яё])([А-ЯЁ][а-яё-]+)(\s+(?:сельское|сельского|городское|городского)\s+поселени[ея])')
ADMIN_MO_RE = re.compile(
    r'((?:Администраци[а-яё]+|администраци[а-яё]+)\s+муниципального\s+образования)\s*[«"„]([^»"“”]+)[»"“”]')
ORG_QUOTED_RE = rf'\b{ORG_FORMS}\s+(?:[А-ЯЁA-Z]{{2,10}}\s+)?[«"„][^»"“”]{{2,120}}[»"“”]'
# форма без кавычек + название (ПАО Сбербанк России, ООО Ромашка)
ORG_BARE_RE = re.compile(
    r'(?<![А-ЯЁа-яёA-Za-z0-9])(?:ООО|ОАО|ЗАО|ПАО|АО|НАО|АНО|НКО|ТСЖ|СНТ|ГБУЗ|ГБУ|ГКУ|МБУ|МКУ|МУП|ГУП|ФГБУ|ФКУ|ФГУП)\s+'
    r'[А-ЯЁ][А-ЯЁа-яёA-Za-z0-9\-]+(?:\s+[А-ЯЁ][А-ЯЁа-яёA-Za-z0-9\-]+)?')

# Порядок важен: сначала длинные/составные шаблоны, потом короткие.
PATTERNS = {
    'EMAIL': r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b',
    'СНИЛС': r'(?<!\d)\d{3}-\d{3}-\d{3}[\s-]\d{2}(?!\d)',
    'ПАСПОРТ': r'(?<!\d)\d{2}\s?\d{2}\s\d{6}(?!\d)',
    'ОГРНИП': r'(?<!\d)\d{15}(?!\d)',
    'ОГРН': r'(?<!\d)\d{13}(?!\d)',
    'ТЕЛЕФОН': r'(?<!\d)(?:\+7|8)[\s\-]?\(?\d{3}\)?[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}(?!\d)',
    'ИНН': r'(?<!\d)\d{10,12}(?!\d)',
    # всё, что длиннее 4 цифр и не подошло под правила выше (номера постановлений, договоров и т.п.)
    'НОМЕР': r'(?<!\d)\d{5,}(?!\d)',
}

# Номер судебного дела: «дело № 2-1234/2026», «№ А32-12345/2025», «материал № 13-123/2025».
# Требуем форму «X-N/YYYY» и «№» или слово «дело/материал» рядом — обычные номера документов не трогаем.
CASE_NO_RE = re.compile(
    r'(?:(?:дело|дела|делу|делом|материал[а-яё]*)\s*(?:№\s*|N\s*)?|№\s*)'
    r'([А-ЯЁA-Z]{0,2}\d{1,3}[А-ЯЁа-яёA-Za-z]{0,2}\s*[-–]\s*\d{1,6}\s*/\s*\d{2,4})(?!\d)',
    re.IGNORECASE)

# Дата рождения: даты документа не трогаем, поэтому нужен маркер «г.р.», «дата рождения», «родился».
_MONTH_GEN = r'(?:январ[яё]|феврал[яё]|марта|апрел[яё]|ма[яй]|июн[яё]|июл[яё]|августа|сентябр[яё]|октябр[яё]|ноябр[яё]|декабр[яё])'
_DATE_PART = r'(?:(?:\d{1,2}[.\-/]\d{1,2}[.\-/](?:19|20)\d{2})|(?:\d{1,2}\s+' + _MONTH_GEN + r'\s+(?:19|20)\d{2}))'
BIRTH_AFTER_RE = re.compile(
    r'(?P<date>' + _DATE_PART + r')\s*(?:г\.?\s*р\.?|года\s+рождения|г\.?\s*рождения)(?![А-ЯЁа-яёA-Za-z])',
    re.IGNORECASE)
BIRTH_BEFORE_RE = re.compile(
    r'(?:дата\s+рождения|д\.\s?р\.|родил(?:ся|ась|ись))\s*[:\-–]?\s*(?P<date>' + _DATE_PART + r')(?!\d)'
    r'(?:\s*г(?:ода|од)?\.?(?![А-ЯЁа-яёA-Za-z]))?',
    re.IGNORECASE)
BIRTH_YEAR_RE = re.compile(
    r'(?<![\d.])(?P<year>(?:19|20)\d{2})\s*(?:года\s+рождения|г\.?\s*р\.?|г\.?\s*рождения)(?![А-ЯЁа-яёA-Za-z])',
    re.IGNORECASE)
BIRTH_YEAR_AFTER_RE = re.compile(
    r'(?:дата\s+рождения|д\.\s?р\.)\s*[:\-–]?\s*(?P<year>(?:19|20)\d{2})(?!\d)',
    re.IGNORECASE)


STREET_TYPE_RE = re.compile(
    r'(?<![А-ЯЁа-яёA-Za-z0-9\-])(?:ул\.|улица|пер\.|переулок|пр-т\.?|пр\.|проспект|ш\.|шоссе'
    r'|б-р\.?|бул\.?|бульвар|наб\.|набережная|пл\.|площадь|ал\.|аллея|проезд|пр-д\.?'
    r'|туп\.?|тупик|мкр\.?|микрорайон|кв-л\.?|квартал|тракт)', re.IGNORECASE)
STREET_NAME_STOP = {'д', 'дом', 'кв', 'квартира', 'корп', 'корпус', 'стр', 'строение',
                    'лит', 'литера', 'г', 'город', 'пос', 'посёлок', 'поселок', 'село',
                    'дер', 'деревня', 'станица', 'район', 'обл', 'область', 'край',
                    'в', 'во', 'по', 'на', 'и', 'к', 'от', 'до', 'у', 'с', 'со', 'п',
                    'пгт', 'ст', 'х', 'аул'}
_ADDR_TOKEN_RE = re.compile(r'[А-ЯЁA-Zа-яёa-z0-9][А-ЯЁA-Zа-яёa-z0-9\-\.]*')
_ADDR_HOUSE_RE = re.compile(r'(?:д\.|дом[а-яё]*)\s*№?\s*(\d+[А-Яа-яA-Za-z]?(?:\s*/\s*\d+)?)', re.IGNORECASE)
_ADDR_APT_RE = re.compile(r'(?:кв\.|квартир[а-яё]*|к\.)\s*№?\s*(\d+[А-Яа-яA-Za-z]?)', re.IGNORECASE)
# «квартиры №1 в доме №9 по ул. X» и «в доме №9 по ул. X» — хвост перед улицей
_ADDR_BACK_FULL_RE = re.compile(
    r'(?:квартир[а-яё]*|кв\.)\s*№?\s*(\d+[А-Яа-яA-Za-z]?)\s+в\s+(?:доме|дом[а-яё]*|д\.)\s*№?\s*'
    r'(\d+[А-Яа-яA-Za-z]?)\s+по\s*$', re.IGNORECASE)
_ADDR_BACK_DOM_RE = re.compile(r'(?:^|\s)(?:в\s+)?(?:доме|дом[а-яё]*|д\.)\s*№?\s*(\d+[А-Яа-яA-Za-z]?)\s+по\s*$', re.IGNORECASE)
_ADDR_STANDALONE_RE = re.compile(
    r'(?<![А-ЯЁа-яёA-Za-z0-9.])(?:дом[а-яё]*\s*№\s*(\d+[А-Яа-яA-Za-z]?)(?:\s*,?\s*(?:кв\.|квартир[а-яё]*)\s*№?\s*(\d+[А-Яа-яA-Za-z]?))?'
    r'|(?:квартир[а-яё]*|кв\.)\s*№?\s*(\d+[А-Яа-яA-Za-z]?)\s+в\s+доме\s*№?\s*(\d+[А-Яа-яA-Za-z]?))',
    re.IGNORECASE)
_ADDR_KORP_RE = re.compile(r'(?:корп\.|корпус|стр\.|строение|лит\.|литера)\s*([А-Яа-яA-Za-z0-9]+)', re.IGNORECASE)
_ADDR_BARE_RE = re.compile(r'(\d{1,3}[А-Яа-яA-Za-z]?(?:\s*/\s*\d+)?)')
STREET_TYPE_CANON = {
    'ул': 'ул', 'улица': 'ул', 'пер': 'пер', 'переулок': 'пер', 'пр': 'пр', 'пр-т': 'пр',
    'проспект': 'пр', 'ш': 'ш', 'шоссе': 'ш', 'б-р': 'бул', 'бул': 'бул', 'бульвар': 'бул',
    'наб': 'наб', 'набережная': 'наб', 'пл': 'пл', 'площадь': 'пл', 'ал': 'ал', 'аллея': 'ал',
    'проезд': 'проезд', 'пр-д': 'проезд', 'туп': 'туп', 'тупик': 'туп', 'мкр': 'мкр',
    'микрорайон': 'мкр', 'кв-л': 'кв-л', 'квартал': 'кв-л', 'тракт': 'тракт',
}
GEO_EXCEPTIONS = {'россия', 'рф', 'российская федерация', 'республика адыгея', 'майкоп', 'майкопский район'}
SETTLEMENT_BEFORE_RE = re.compile(
    r'(?:^|[\s,(])(?:г\.?|гор\.?|город|пос\.?|посёлок|поселок|пгт\.?|с\.|село|дер\.?|деревня'
    r'|ст\.?|станица|х\.?|хутор|аул|р-н\.?|район)\s*$', re.IGNORECASE)


# Фамилия русская: заглавная + фамильный суффикс + падежное окончание (Ивановым, Ивановой, Петрову)
SURNAME_LIKE_RE = re.compile(
    r'^[А-ЯЁ][а-яё\-]{2,}(?:ов|ев|ёв|ин|ын|ск|цк|их|ых|ой|ко|ук|юк|ич|ян|енко|швили|дзе)'
    r'(?:а|я|у|ю|е|ы|и|ой|ою|ым|ом|ого|ому|ыми|ых|их|ую|ий|ый|ая|ое)?$')
SURNAME_BEFORE_RE = re.compile(r'(?<![А-ЯЁа-яёA-Za-z0-9\-])([А-ЯЁ][а-яё\-]{2,})\s*$')
SURNAME_AFTER_RE = re.compile(r'\s+([А-ЯЁ][а-яё\-]{2,})(?![А-ЯЁа-яё])')

# Отчество (Иванович, Петровна, Ильинична…) — не считать его фамилией в ключе ФИО
PATRONYMIC_RE = re.compile(
    r'^[А-ЯЁа-яё][а-яё\-]*?(?:ович|евич|ёвич|ична|инична|овна|евна|ёвна|ич)'
    r'(?:а|я|у|ю|е|ы|и|ем|ом|ой|ою|ей|ею)?$', re.IGNORECASE)


def _is_patronymic(word):
    return bool(PATRONYMIC_RE.match(word.strip()))


@lru_cache(maxsize=20000)
def _grammemes(word):
    _, morph, _ = get_nlp()
    if morph is None:
        return frozenset()
    try:
        parsed = morph.parse(word.lower().replace('ё', 'е'))
    except Exception:
        return frozenset()
    if not parsed:
        return frozenset()
    return frozenset(str(parsed[0].tag).replace(' ', ',').split(','))


def _is_surnameish(word):
    """Похоже ли слово на фамилию: русский фамильный суффикс или морфология Surn."""
    w = word.strip()
    if not w:
        return False
    if SURNAME_LIKE_RE.match(w.capitalize()):
        return True
    return 'Surn' in _grammemes(w)


# Копия текста для NER: подряд идущие слова ЗАГЛАВНЫМИ (ФИО, должность+ФИО) → «Заглавная+строчные».
# Длина не меняется (смещения те же); NER на капсе путает ФИО с организациями.
# Одиночные аббревиатуры (ОГРНИП, БИК, ИП, УК, РФ) не трогаем: «Огрнип»/«Бик» NER принимает за имя.
_CAPS_RUN_RE = re.compile(
    r'(?<![А-ЯЁа-яё])[А-ЯЁ]{2,}(?:-[А-ЯЁ]+)*(?:\s+[А-ЯЁ]{2,}(?:-[А-ЯЁ]+)*)+(?![А-ЯЁа-яё])')


def _ner_case_text(text):
    def repl(m):
        return re.sub(r'[А-ЯЁ]{2,}(?:-[А-ЯЁ]+)*',
                      lambda w: '-'.join(p.capitalize() for p in w.group(0).split('-')),
                      m.group(0))
    return _CAPS_RUN_RE.sub(repl, text)


# Детерминированный fallback для ФИО ЗАГЛАВНЫМИ (когда NER молчит или видит ОРГАНИЗАЦИЮ)
_CAPS_PATRONYMIC = (r'[А-ЯЁ]{2,}(?:ОВИЧ|ЕВИЧ|ЁВИЧ|ИЧНА|ИНИЧНА|ОВНА|ЕВНА|ЁВНА)'
                    r'(?:А|Я|У|Ю|Е|Ы|И|ОМ|ЕМ|ОЙ|ОЮ|ЕЙ|ЕЮ)?')
CAPS_FIO_RE = re.compile(
    r'(?<![А-ЯЁа-яёA-Za-z0-9\-])'
    r'[А-ЯЁ][А-ЯЁ\-]{2,}\s+[А-ЯЁ][А-ЯЁ\-]{1,}\s+' + _CAPS_PATRONYMIC +
    r'(?![А-ЯЁа-яёA-Za-z0-9])')
CAPS_FIO_INITIALS_RE = re.compile(
    r'(?<![А-ЯЁа-яёA-Za-z0-9\-])[А-ЯЁ][А-ЯЁ\-]{2,}\s+[А-ЯЁ]\.\s?[А-ЯЁ]\.'
    r'(?![А-ЯЁа-яёA-Za-z0-9])')
# тот же шаблон через lookahead: перебор всех позиций, отклонённое совпадение не съедает следующее
CAPS_FIO_LOOKAHEAD_RE = re.compile(r'(?=(' + CAPS_FIO_RE.pattern + r'))')


def _parse_address(text, m):
    """Разбор «ул. X, д. N, кв. M» → (конец, ключ) или None. Ключ — улица + дом + квартира."""
    i = m.end()
    n = len(text)
    if i < n and not (text[i].isspace() or text[i] in '.' or m.group(0).endswith('.') or text[i] in ',;:'):
        return None
    while i < n and text[i].isspace():
        i += 1
    if i >= n or text[i] in ',;:()':
        return None
    words = []
    while i < n and len(words) < 6:
        k = i
        while k < n and text[k].isspace():
            k += 1
        mm = _ADDR_TOKEN_RE.match(text, k)
        if not mm:
            break
        tok = mm.group(0)
        if tok.lower().rstrip('.') in STREET_NAME_STOP:
            break
        words.append(tok.rstrip('.'))
        i = mm.end()
        k2 = i
        while k2 < n and text[k2].isspace():
            k2 += 1
        if k2 < n and text[k2] in ',;:':
            i = k2
            break
    if not words:
        return None
    parts = []
    while i < n:
        k = i
        saw_comma = False
        while k < n and text[k] in ' \t\r\n,.;':
            if text[k] == ',':
                saw_comma = True
            k += 1
        if k >= n:
            break
        m2 = _ADDR_HOUSE_RE.match(text, k)
        if m2:
            parts.append('д' + re.sub(r'\s+', '', m2.group(1)).upper())
            i = m2.end()
            continue
        m2 = _ADDR_APT_RE.match(text, k)
        if m2:
            parts.append('кв' + m2.group(1).upper())
            i = m2.end()
            continue
        m2 = _ADDR_KORP_RE.match(text, k)
        if m2:
            parts.append('корп' + m2.group(1).upper())
            i = m2.end()
            continue
        if saw_comma:
            m2 = _ADDR_BARE_RE.match(text, k)
            if m2 and (m2.end() >= n or not text[m2.end()].isdigit()):
                parts.append('д' + re.sub(r'\s+', '', m2.group(1)).upper())
                i = m2.end()
                continue
        break
    stype = STREET_TYPE_CANON.get(m.group(0).lower().rstrip('.'), m.group(0).lower().rstrip('.'))
    key = stype + ' ' + lemmatize_phrase(' '.join(words)) + (' ' + ' '.join(parts) if parts else '')
    return i, key


@lru_cache(maxsize=100000)
def lemmatize_phrase(text):
    _, morph, _ = get_nlp()
    words = re.findall(r'[а-яёa-z0-9]+', text.lower().replace('ё', 'е'))
    if morph is None:
        return " ".join(words)
    res = []
    for w in words:
        try:
            parsed = morph.parse(w)
        except Exception:
            parsed = None
        res.append(parsed[0].normal.replace('ё', 'е') if parsed else w)
    return " ".join(res)


def load_exceptions(filepath="exceptions.txt"):
    if not os.path.exists(filepath):
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write("# Слова-исключения (по одному на строку)\n")
        return []
    res = []
    seen = set()
    with open(filepath, 'r', encoding='utf-8') as f:
        for line in f:
            s = line.strip()
            if not s or s.startswith('#'):
                continue
            low = s.lower().replace('ё', 'е')
            if low in seen:
                continue
            seen.add(low)
            res.append((low, lemmatize_phrase(s)))
    return res


ORG_STOPWORDS = {'с', 'со', 'по', 'в', 'во', 'на', 'для', 'от', 'и', 'им', 'имени'}


def _org_split(raw):
    """Делит название организации на (префикс-форма, основное имя)."""
    q = re.search(r'[«"„]([^»"“]+)[»"“]', raw)
    if q:
        return raw[:q.start()], q.group(1)
    m = re.match(rf'\s*{ORG_FORMS}\b', raw, flags=re.IGNORECASE)
    if m:
        return m.group(0), raw[m.end():]
    return '', raw


def _org_sig(text):
    """Подпись из первых букв слов; аббревиатуры (ООО, ГБУЗ) берутся целиком."""
    out = []
    for w in re.findall(r'[А-ЯЁа-яёA-Za-z0-9]+', text):
        lw = w.lower().replace('ё', 'е')
        if lw in ORG_STOPWORDS:
            continue
        if len(w) >= 2 and w.isupper():
            out.append(lw)
        else:
            out.append(lw[0])
    return ''.join(out)


class DocumentAnonymizer:
    def __init__(self, exceptions=None):
        self.exceptions = exceptions or []
        self.mapping = {}
        self.known_surnames = {}
        self.org_aliases = {}
        self._org_raw = {}
        self.counters = {k: 0 for k in ('ФИО', 'АДРЕС', 'ОРГАНИЗАЦИЯ', 'АВТО', 'EMAIL', 'ТЕЛЕФОН', 'СНИЛС', 'ИНН', 'ПАСПОРТ', 'КАДАСТР', 'НОМЕР', 'ОГРНИП', 'ОГРН', 'ДЕЛО', 'РОЖДЕНИЕ')}
        self.stats = {}
        # Короткие исключения (<=3 символов: РФ, РА, ФЗ, ООО, ПАО, МФЦ ...) ищем ТОЛЬКО целым словом,
        # иначе "РА" срабатывает на любое слово с "ра" (Абрамович, Саратов, Радуга).
        self._short_exc = []
        self._long_exc = []
        for raw, lem in self.exceptions:
            if len(raw) <= 3:
                rx = re.compile(r'(?<![а-яёa-z0-9])' + re.escape(raw) + r'(?![а-яёa-z0-9])')
                self._short_exc.append((raw, rx))
            else:
                self._long_exc.append((raw, lem))

    def _count(self, cat):
        self.stats[cat] = self.stats.get(cat, 0) + 1

    def _same_org(self, raw_a, raw_b):
        """Одно ли это юрлицо, записанное полно и сокращённо."""
        pa, ca = _org_split(raw_a)
        pb, cb = _org_split(raw_b)
        na = re.sub(r'\s+', ' ', ca.strip().lower().replace('ё', 'е'))
        nb = re.sub(r'\s+', ' ', cb.strip().lower().replace('ё', 'е'))
        if not na or not nb:
            return False
        if _org_sig(pa) != _org_sig(pb):
            return False
        if na == nb:
            return True
        # «Майкопская ЦРБ» == «МЦРБ», «Город Майкоп» == «ГМ» — только если есть аббревиатура
        words = re.findall(r'[А-ЯЁа-яёA-Za-z0-9]+', ca + ' ' + cb)
        has_abbr = any(len(w) >= 2 and w.isupper() for w in words)
        return has_abbr and _org_sig(ca) == _org_sig(cb) and len(na) != len(nb)

    def is_excluded(self, raw_text, norm_text="", geo_ok=True):
        r_low = raw_text.strip().lower().replace('ё', 'е')
        n_low = norm_text.strip().lower().replace('ё', 'е') if norm_text else ""
        for _raw, rx in self._short_exc:
            if rx.search(r_low) or (n_low and rx.search(n_low)):
                if not geo_ok and _raw in GEO_EXCEPTIONS:
                    continue
                return True
        r_lem = lemmatize_phrase(raw_text)
        n_lem = lemmatize_phrase(norm_text) if norm_text else ""
        for exc_raw, exc_lem in self._long_exc:
            hit = exc_raw in r_low or (n_low and exc_raw in n_low)
            if not hit and exc_lem and (f" {exc_lem} " in f" {r_lem} " or (n_lem and f" {exc_lem} " in f" {n_lem} ")):
                hit = True
            if hit:
                if not geo_ok and exc_raw in GEO_EXCEPTIONS:
                    continue
                return True
        return False

    def stem_surname(self, word):
        w = word.lower().replace('ё', 'е')
        parsed = lemmatize_phrase(w)
        if parsed:
            w = parsed.split()[0] if parsed.split() else w
        for end in ('ского', 'скому', 'ским', 'ском', 'ская', 'ской', 'скую', 'ский', 'овым', 'овом', 'овой', 'овую', 'ова', 'ову', 'ове', 'ов', 'евым', 'евом', 'евой', 'евую', 'ева', 'еву', 'еве', 'ев', 'иным', 'ином', 'иной', 'иную', 'ина', 'ину', 'ине', 'ин', 'ых', 'их'):
            if w.endswith(end) and len(w) - len(end) >= 3:
                return w[:-len(end)]
        return w

    def normalize_person_key(self, raw_text, norm_text):
        src = norm_text if norm_text else raw_text
        tokens = [t.replace('ё', 'е') for t in re.sub(r'[.,]+', ' ', src.lower()).split() if t]
        if not tokens:
            return src.strip().lower()
        initials = [t for t in tokens if len(t) == 1]
        words = [t for t in tokens if len(t) > 1]
        if initials and words:
            return f"{self.stem_surname(words[0])}_{'_'.join(initials[:2])}"
        if len(words) >= 2 and not initials:
            # фамилия обычно первая; «Иваном Сергеевичем Ивановым» — фамилия последняя
            # отчество (-ович/-евна/...) фамилией не считать
            first_sur = SURNAME_LIKE_RE.match(words[0].capitalize())
            last_sur = SURNAME_LIKE_RE.match(words[-1].capitalize()) and not _is_patronymic(words[-1])
            if not first_sur and last_sur:
                return f"{self.stem_surname(words[-1])}_{'_'.join(w[0] for w in words[:-1][:2])}"
            return f"{self.stem_surname(words[0])}_{'_'.join(w[0] for w in words[1:3])}"
        return self.stem_surname(words[0]) if words else "_".join(tokens)

    def normalize_org_key(self, raw_val, norm_val):
        q = re.search(r'[«"„]([^»"“]+)[»"“]', raw_val)
        if q:
            return re.sub(r'\s+', ' ', q.group(1).strip().lower().replace('ё', 'е'))
        base = (norm_val if norm_val else raw_val).strip().lower().replace('ё', 'е')
        base = re.sub(r'[«»"„“]', '', base)
        return re.sub(r'\s+', ' ', base)

    def get_tag(self, cat, raw_val, norm_val):
        if cat == 'ФИО':
            n_key = self.normalize_person_key(raw_val, norm_val)
            for (c, ex_key), tag in list(self.mapping.items()):
                if c == 'ФИО' and ex_key != n_key and (ex_key.startswith(n_key + "_") or n_key.startswith(ex_key + "_")):
                    self.mapping[('ФИО', n_key)] = tag
                    stem = n_key.split('_')[0]
                    if len(stem) >= 4 and not _is_patronymic(stem):
                        self.known_surnames[stem] = tag
                    self._count(cat)
                    return tag
        elif cat == 'ОРГАНИЗАЦИЯ':
            n_key = self.normalize_org_key(raw_val, norm_val)
            if ('ОРГАНИЗАЦИЯ', n_key) not in self.mapping:
                # полное и сокращённое название одной организации (ООО «Ромашка» == Общество с
                # ограниченной ответственностью «Ромашка»; ГБУЗ «МЦРБ» == ... «Майкопская ЦРБ»)
                for (c, ex_key), tag in list(self.mapping.items()):
                    if c != 'ОРГАНИЗАЦИЯ':
                        continue
                    ex_raw = self._org_raw.get(ex_key)
                    if ex_raw and self._same_org(raw_val, ex_raw):
                        self.mapping[('ОРГАНИЗАЦИЯ', n_key)] = tag
                        self._org_raw[n_key] = ex_raw
                        self._count(cat)
                        return tag
        elif cat == 'АВТО':
            n_key = re.sub(r'\s+', '', raw_val.upper())
        else:
            n_key = (norm_val if norm_val else raw_val).strip().lower()
        key = (cat, n_key)
        if key not in self.mapping:
            self.counters[cat] += 1
            self.mapping[key] = "[" + cat + "_" + str(self.counters[cat]) + "]"
        tag = self.mapping[key]
        self._count(cat)
        if cat == 'ОРГАНИЗАЦИЯ':
            self._org_raw.setdefault(n_key, raw_val)
        if cat == 'ФИО':
            stem = n_key.split('_')[0]
            if len(stem) >= 4 and not _is_patronymic(stem):
                self.known_surnames[stem] = tag
        elif cat == 'ОРГАНИЗАЦИЯ':
            q = re.search(r'[«"„][^»"“]{3,}[»"“]', raw_val)
            if q and not self.is_excluded(q.group(0)):
                self.org_aliases[q.group(0)] = tag
        return tag

    def replace_case_no(self, match):
        val = match.group(1)
        if self.is_excluded(val):
            return match.group(0)
        prefix = match.group(0)[:match.start(1) - match.start(0)]
        key = re.sub(r'\s+', '', val).replace('–', '-').upper()
        return prefix + self.get_tag('ДЕЛО', val, key)

    def replace_birth(self, match):
        s = match.group(0)
        if self.is_excluded(s):
            return s
        m = re.search(r'(?:19|20)\d{2}', s)
        if not m:
            return s
        self._count('РОЖДЕНИЕ')
        return '[РОЖДЕНИЕ_***' + m.group(0)[-2:] + ']'

    def replace_birth_dates(self, text):
        for rx in (BIRTH_AFTER_RE, BIRTH_BEFORE_RE, BIRTH_YEAR_RE, BIRTH_YEAR_AFTER_RE):
            text = rx.sub(self.replace_birth, text)
        return text

    def replace_cadastre(self, match):
        val = match.group(0)
        if self.is_excluded(val):
            return val
        digits = re.sub(r'\D', '', val)
        self._count('КАДАСТР')
        return "[КАДАСТР_***" + digits[-3:] + "]"

    def replace_account(self, match):
        val = match.group(0)
        if self.is_excluded(val):
            return val
        # суммы в рублях/валюте не номер (аудит: «100000 рублей» → было [НОМЕР_***000])
        tail = match.string[match.end():match.end() + 14]
        if re.match(r'\s*(?:руб|коп|₽|долл|евро|тыс|млн|млрд|р\.)', tail, flags=re.IGNORECASE):
            return val
        digits = re.sub(r'\D', '', val)
        self._count('НОМЕР')
        # 20 цифр — это может быть и расчётный счёт, и номер постановления: метка нейтральная
        return "[НОМЕР_***" + digits[-3:] + "]"

    def replace_ogrnip(self, match):
        val = match.group(0)
        if self.is_excluded(val):
            return val
        self._count('ОГРНИП')
        return "[ОГРНИП_***" + val[-3:] + "]"

    def replace_ogrn(self, match):
        val = match.group(0)
        if self.is_excluded(val):
            return val
        self._count('ОГРН')
        return "[ОГРН_***" + val[-3:] + "]"

    def _replace_aliases(self, text):
        for alias, tag in sorted(self.org_aliases.items(), key=lambda x: len(x[0]), reverse=True):
            text = re.sub(r'(?<![А-ЯЁа-яёA-Za-z0-9])' + re.escape(alias) + r'(?![А-ЯЁа-яёA-Za-z0-9])', tag, text, flags=re.IGNORECASE)
        return text

    def _bare_org_excluded(self, raw_val):
        """«ПАО Сбербанк России» / «ООО Ромашка»: форму (ПАО, ООО) отбрасываем,
        остаток сверяем со словарём только целиком."""
        m = re.match(r'^\s*(?:ООО|ОАО|ЗАО|ПАО|АО|НАО|АНО|НКО|ТСЖ|СНТ|ГБУЗ|ГБУ|ГКУ|МБУ|МКУ|МУП|ГУП|ФГБУ|ФКУ|ФГУП)\s+', raw_val)
        name = raw_val[m.end():] if m else raw_val
        return self._name_excluded_exact(name)

    def _name_excluded_exact(self, name):
        """Имя организации в кавычках: исключение только при полном совпадении записи словаря.
        Иначе город из словаря (Майкоп) выключает «Майкопское пиво», а «Кужорское сельское
        поселение» остаётся открытым."""
        low = name.strip().lower().replace('ё', 'е')
        lem = lemmatize_phrase(name)
        for _raw, rx in self._short_exc:
            if rx.fullmatch(low):
                return True
        for exc_raw, exc_lem in self._long_exc:
            if exc_raw == low or (exc_lem and exc_lem == lem):
                return True
        return False

    def org_is_excluded(self, raw_val):
        """Для организации имя в кавычках сверяем целиком; без кавычек — обычная проверка.
        Органы власти (Министерство, Правительство, Администрация) не обезличиваются."""
        if re.match(r'\s*(?:Министерств|Правительств|Администраци|Президиум|Пленум|Конституционн|Судебн|Верховн|Прокуратур)',
                    raw_val, flags=re.IGNORECASE):
            return True
        # аббревиатуры кодексов и высших судов: «ГК РФ», «ВС РФ», «КоАП РФ» — не организация
        if raw_val.strip().rstrip('.').lower() in LAW_ABBRS:
            return True
        q = re.search(r'[«"„]([^»"“”]+)[»"“”]', raw_val)
        if q:
            return self._name_excluded_exact(q.group(1))
        return self.is_excluded(raw_val, geo_ok=False)

    def extract_org_aliases(self, text):
        pat = r'(\[ОРГАНИЗАЦИЯ_\d+\])\s*[,(]?\s*(?:далее(?:\s+по\s+тексту)?|именуем[а-яё]+(?:\s+в\s+дальнейшем|\s+далее)?)\s*[-–—:]?\s*([^()\n.;]{2,80})'
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            tag = m.group(1)
            alias = m.group(2).strip(' )»"\'')
            if '«' in alias and not alias.endswith('»'):
                alias += '»'
            if len(alias) >= 3 and not alias.startswith('[') and not self.is_excluded(alias):
                self.org_aliases[alias] = tag
                q = re.search(r'[«"]([^»"]{3,})[»"]', alias)
                if q and not self.is_excluded(q.group(1)):
                    self.org_aliases[q.group(0)] = tag

    def replace_addresses(self, text):
        """«ул. X, д. N, кв. M» → один тег [АДРЕС_N]; тот же адрес — тот же тег."""
        out, pos = [], 0
        for m in STREET_TYPE_RE.finditer(text):
            if m.start() < pos:
                continue
            parsed = _parse_address(text, m)
            if not parsed:
                continue
            end, key = parsed
            start = m.start()
            pre_house = pre_apt = None
            prefix = text[max(0, start - 90):start]
            mb = _ADDR_BACK_FULL_RE.search(prefix)
            if mb:
                pre_apt, pre_house = mb.group(1).upper(), mb.group(2).upper()
                start -= len(prefix) - mb.start()
            else:
                mb = _ADDR_BACK_DOM_RE.search(prefix)
                if mb:
                    pre_house = mb.group(1).upper()
                    start -= len(prefix) - mb.start()
            if pre_house and ('д' + pre_house) not in key:
                key += ' д' + pre_house
            if pre_apt and ('кв' + pre_apt) not in key:
                key += ' кв' + pre_apt
            raw = text[start:end]
            if self.is_excluded(raw):
                continue
            tag = self.get_tag('АДРЕС', raw, key)
            out.append(text[pos:start])
            out.append(tag)
            pos = end
        out.append(text[pos:])
        text = "".join(out)

        def _standalone(m):
            s = m.group(0)
            if self.is_excluded(s):
                return s
            g = m.groups()
            if g[0]:
                parts = ['д' + g[0].upper()] + (['кв' + g[1].upper()] if g[1] else [])
            else:
                parts = ['д' + g[3].upper(), 'кв' + g[2].upper()]
            return self.get_tag('АДРЕС', s, ' '.join(parts))

        return _ADDR_STANDALONE_RE.sub(_standalone, text)

    def clean_text(self, text):
        if not text or not text.strip():
            return text
        text = re.sub(r'(?<![А-ЯЁа-яёA-Za-z0-9])([-\u2013\u2014])([А-ЯЁA-Z])', r'\1 \2', text)
        text = self.replace_birth_dates(text)
        text = CASE_NO_RE.sub(self.replace_case_no, text)
        text = self.replace_addresses(text)
        text = re.sub(CADASTRE_RE, self.replace_cadastre, text)
        text = re.sub(ACCOUNT_RE, self.replace_account, text)
        text = re.sub(CAR_RE, lambda m: m.group(0) if self.is_excluded(m.group(0)) else self.get_tag('АВТО', m.group(0), m.group(0)), text)
        # орган власти: «Администрация муниципального образования «X»» → префикс остаётся,
        # название поселения закрывается тегом
        def _admin_mo(m):
            name = m.group(2)
            if self._name_excluded_exact(name):
                return m.group(0)
            ms = re.match(r'^(.*?)(\s+(?:сельское|сельского|городское|городского)\s+поселени[ея])$', name)
            if ms:
                core, kind = ms.group(1), ms.group(2)
                key = 'сп:' + lemmatize_phrase(core)
                return m.group(1) + ' ' + self.get_tag('ОРГАНИЗАЦИЯ', core, key) + kind
            return m.group(1) + ' ' + self.get_tag('ОРГАНИЗАЦИЯ', name, name)
        text = ADMIN_MO_RE.sub(_admin_mo, text)
        # «Кужорское сельское поселение» без «Администрация …»: название закрываем, «сельское поселение» оставляем
        def _settle_mo(m):
            core, kind = m.group(1), m.group(2)
            if core.lower() in SETTLEMENT_STOP:
                return m.group(0)
            if self._name_excluded_exact(m.group(0)):
                return m.group(0)
            return self.get_tag('ОРГАНИЗАЦИЯ', core, 'сп:' + lemmatize_phrase(core)) + kind
        text = SETTLEMENT_MO_RE.sub(_settle_mo, text)
        text = re.sub(ORG_QUOTED_RE, lambda m: m.group(0) if self.org_is_excluded(m.group(0)) else self.get_tag('ОРГАНИЗАЦИЯ', m.group(0), m.group(0)), text)
        def _sber(m):
            s = m.group(0)
            core = next((t for t in s.split() if t.lower().startswith('сбер')), s)
            if self.is_excluded(core):
                return s
            return self.get_tag('ОРГАНИЗАЦИЯ', s, 'сбербанк')
        text = SBER_RE.sub(_sber, text)
        text = re.sub(ORG_BARE_RE, lambda m: m.group(0) if self._bare_org_excluded(m.group(0)) else self.get_tag('ОРГАНИЗАЦИЯ', m.group(0), m.group(0)), text)
        text = self._replace_aliases(text)
        # fallback без NER: ФИО, набранное ЗАГЛАВНЫМИ (ФАМИЛИЯ ИМЯ ОТЧЕСТВО / ФАМИЛИЯ И.И.)
        # смотрим совпадения через lookahead: отклонённое «ОБВИНЯЕМЫЙ ...» не съедает
        # валидную тройку, начинающуюся со следующего слова
        spans = []
        for m in CAPS_FIO_LOOKAHEAD_RE.finditer(text):
            raw = m.group(1)
            if self.is_excluded(raw) or not _is_surnameish(raw.split()[0]):
                continue
            if spans and m.start(1) < spans[-1][1]:
                continue
            spans.append((m.start(1), m.end(1), raw))
        for st, en, raw in reversed(spans):
            text = text[:st] + self.get_tag('ФИО', raw, raw) + text[en:]

        def _caps_initials(m):
            raw = m.group(0)
            if self.is_excluded(raw):
                return raw
            # первое слово — фамилия (а не должность/слово вроде «ОБВИНЯЕМЫЙ А.П.»)
            if not _is_surnameish(raw.split()[0]):
                return raw
            return self.get_tag('ФИО', raw, raw)
        text = CAPS_FIO_INITIALS_RE.sub(_caps_initials, text)
        segmenter, morph_vocab, ner_tagger = get_nlp()
        if ner_tagger is not None:
            # NER читает копию, где КАПС → «Заглавная+строчные» (длина та же, смещения те же)
            ner_text = _ner_case_text(text)
            doc = _nlp["doc"](ner_text)
            doc.segment(segmenter)
            doc.tag_ner(ner_tagger)
            for s in doc.spans:
                s.normalize(morph_vocab)
            spans = sorted(doc.spans, key=lambda x: x.start)
            merged = [spans[0]] if spans else []
            for cur in spans[1:]:
                prev = merged[-1]
                prev_w = ner_text[prev.start:prev.stop].strip()
                cur_w = ner_text[cur.start:cur.stop].strip()
                if prev.type == 'PER' and cur.type == 'PER' and re.fullmatch(r'[\s.]+', ner_text[prev.stop:cur.start]):
                    prev.stop = cur.stop
                    prev.normal = f"{prev.normal or prev.text} {cur.normal or cur.text}"
                elif (cur.type == 'PER' and prev.type in ('LOC', 'ORG') and ' ' not in prev_w
                      and SURNAME_LIKE_RE.match(prev_w.capitalize()) and ' ' in cur_w
                      and re.fullmatch(r'\s+', ner_text[prev.stop:cur.start])):
                    # фамилия в косвенном падеже после тега адреса NER метит как LOC («[АДРЕС_1], завещала Иванову Роману Сергеевичу»)
                    prev.type = 'PER'
                    prev.stop = cur.stop
                    prev.normal = f"{prev.normal or prev.text} {cur.normal or cur.text}"
                else:
                    merged.append(cur)
            # NER иногда не метит фамилию в косвенном падеже («за Ивановым Иваном Сергеевичем»):
            # приклеиваем фамилию-соседа к PER-метке (по нормализованной копии — виден КАПС).
            for idx, s in enumerate(merged):
                if s.type != 'PER':
                    continue
                prev_stop = merged[idx - 1].stop if idx > 0 else 0
                next_start = merged[idx + 1].start if idx + 1 < len(merged) else len(ner_text)
                mb = SURNAME_BEFORE_RE.search(ner_text[prev_stop:s.start])
                if mb and SURNAME_LIKE_RE.match(mb.group(1)) and not _is_patronymic(mb.group(1)) and not self.is_excluded(mb.group(1)):
                    s.start = prev_stop + mb.start(1)
                    s.normal = ner_text[s.start:s.stop]
                    continue
                ma = SURNAME_AFTER_RE.match(ner_text, s.stop)
                if ma and ma.end(1) <= next_start and SURNAME_LIKE_RE.match(ma.group(1)) and not _is_patronymic(ma.group(1)) and not self.is_excluded(ma.group(1)):
                    s.stop = ma.end(1)
                    s.normal = ner_text[s.start:s.stop]
                # «Иванов И.И.»: NER иногда берёт только первую инициал — дотягиваем вторую
                mi = re.match(r'\.\s?[А-ЯЁ]\.', text[s.stop:]) if s.stop < len(text) else None
                if mi and (s.stop == 0 or text[s.stop - 1].isalpha()):
                    s.stop += mi.end()
            for s in sorted(merged, key=lambda x: x.start, reverse=True):
                seg = text[s.start:s.stop]
                # не трогать уже подставленные теги вида [ОРГАНИЗАЦИЯ_1]:
                # спан задевает скобку тега или примыкает к ней
                if ('[' in seg or ']' in seg
                        or (s.start > 0 and text[s.start - 1] == '[')
                        or (s.stop < len(text) and text[s.stop] == ']')):
                    continue
                cat = {'PER': 'ФИО', 'LOC': 'АДРЕС', 'ORG': 'ОРГАНИЗАЦИЯ'}.get(s.type)
                if cat == 'АДРЕС' and SETTLEMENT_BEFORE_RE.search(text[max(0, s.start - 20):s.start]):
                    # посёлок, село, город, станица, хутор — не обезличиваем
                    continue
                if cat:
                    raw = text[s.start:s.stop]
                    # одинокое отчество («ИВАНОВИЧ отказался») — не идентификатор: не тегируем
                    if cat == 'ФИО' and ' ' not in raw.strip() and _is_patronymic(raw):
                        continue
                    norm = s.normal or ner_text[s.start:s.stop]
                    excluded = self.org_is_excluded(raw) if cat == 'ОРГАНИЗАЦИЯ' else self.is_excluded(raw, norm)
                    if not excluded:
                        text = text[:s.start] + self.get_tag(cat, raw, norm) + text[s.stop:]
        self.extract_org_aliases(text)
        text = self._replace_aliases(text)
        for stem, tag in sorted(self.known_surnames.items(), key=lambda x: len(x[0]), reverse=True):
            def sub_surname(m):
                w = m.group(0)
                if self.is_excluded(w):
                    return w
                return tag if self.stem_surname(w) == stem else w
            text = re.sub(r'\b[А-ЯЁ][А-ЯЁа-яё]{3,}\b', sub_surname, text)
        for cat, pat in PATTERNS.items():
            if cat == 'ОГРНИП':
                text = re.sub(pat, self.replace_ogrnip, text)
            elif cat == 'ОГРН':
                text = re.sub(pat, self.replace_ogrn, text)
            elif cat == 'НОМЕР':
                text = re.sub(pat, self.replace_account, text)
            else:
                text = re.sub(pat, lambda m: m.group(0) if self.is_excluded(m.group(0)) else self.get_tag(cat, m.group(0), m.group(0)), text)
        text = re.sub(r'(?<=[А-ЯЁа-яёA-Za-z])([-\u2013\u2014])\s+(\[(?:ФИО|АДРЕС|ОРГАНИЗАЦИЯ)_)', r'\1\2', text)
        return text
