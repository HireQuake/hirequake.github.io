"""Places written in Cyrillic, in the Latin spelling places.py looks up."""
import re

# Where the usual transliteration is not the name GeoNames uses.
_NAMES = {
    "россия": "Russia", "вся россия": "Russia", "рф": "Russia", "российская федерация": "Russia", "казахстан": "Kazakhstan", "беларусь": "Belarus",
    "республика беларусь": "Belarus", "республика казахстан": "Kazakhstan", "узбекистан": "Uzbekistan", "кыргызстан": "Kyrgyzstan", "киргизия": "Kyrgyzstan",
    "таджикистан": "Tajikistan", "туркменистан": "Turkmenistan", "армения": "Armenia", "азербайджан": "Azerbaijan",
    "грузия": "Georgia, Tbilisi", "молдова": "Moldova", "украина": "Ukraine", "україна": "Ukraine", "сербия": "Serbia", "кипр": "Cyprus",
    "москва": "Moscow", "санкт петербург": "Saint Petersburg", "спб": "Saint Petersburg", "петербург": "Saint Petersburg", "екатеринбург": "Yekaterinburg",
    "нижний новгород": "Nizhny Novgorod", "великий новгород": "Velikiy Novgorod", "ростов на дону": "Rostov-na-Donu", "тольятти": "Tolyatti",
    "челябинск": "Chelyabinsk", "казань": "Kazan", "пермь": "Perm city", "тюмень": "Tyumen", "ярославль": "Yaroslavl", "астрахань": "Astrakhan",
    "минск": "Minsk", "алматы": "Almaty", "алма ата": "Almaty", "астана": "Astana", "нур султан": "Astana", "шымкент": "Shymkent", "караганда": "Karaganda",
    "ташкент": "Tashkent", "самарканд": "Samarkand", "бухара": "Bukhara", "бишкек": "Bishkek", "ош": "Osh", "душанбе": "Dushanbe", "ашхабад": "Ashgabat",
    "ереван": "Yerevan", "баку": "Baku", "тбилиси": "Tbilisi", "батуми": "Batumi", "кишинев": "Chisinau", "кишинёв": "Chisinau",
    "киев": "Kyiv", "київ": "Kyiv", "львов": "Lviv", "львів": "Lviv", "харьков": "Kharkiv", "харків": "Kharkiv", "одесса": "Odesa", "одеса": "Odesa",
    "днепр": "Dnipro", "дніпро": "Dnipro", "гомель": "Homyel", "гродно": "Hrodna", "могилев": "Mahilyow", "могилёв": "Mahilyow", "витебск": "Vitebsk",
    "брест": "Brest, Belarus", "белград": "Belgrade", "лимассол": "Limassol", "дубай": "Dubai", "удаленно": "Remote", "удалённо": "Remote",
}
_LETTERS = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяіїєґ", (
    "a b v g d e e zh z i y k l m n o p r s t u f kh ts ch sh shch  y  e yu ya i i ye g").split(" ")))
# "г. Казань", "Свердловская область", "республика Татарстан"
_KIND = re.compile(r"(?:^|\s)(?:г|гор|город|м|место|пгт|пос|поселок|посёлок)(?:\.\s*|\s+)", re.I)
# A name in Cyrillic is a place in one of these countries.
COUNTRIES = {"RU", "KZ", "BY", "UZ", "KG", "TJ", "TM", "AM", "AZ", "GE", "MD", "UA", "BG", "RS", "MK", "ME", "BA", "MN", "CY", "AE"}


def has(text):
    return bool(re.search("[а-яёіїєґ]", text or "", re.I))


def latin(text):
    """The text with every Cyrillic piece in Latin letters."""
    out = []
    for piece in re.split(r"([,;/|()]|\s[-–—]\s)", text):
        if has(piece):
            name = " ".join(re.sub(r"[-.]", " ", _KIND.sub(" ", piece)).lower().split())
            piece = _NAMES.get(name) or "".join(_LETTERS.get(c, c) for c in name).title()
        out.append(piece)
    return " ".join(out)
