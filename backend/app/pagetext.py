"""
The language of a page.

English texts are the keys of the translation, as in the map (frontend/src/i18n.js).
A page asks `t("No notices on record.")`; the language is set for one request by the
addresses under /ru/. Names of companies and titles of jobs stay as the employers wrote them.
tests/test_russian_pages.py fails when a text of a page has no translation.
"""
import re
from contextvars import ContextVar

from .places import country_name

LANG = ContextVar("page language", default="en")

FORMS = {       # 1, 2-4, 5 and more
    "job": ("вакансия", "вакансии", "вакансий"), "company": ("компания", "компании", "компаний"), "city": ("город", "города", "городов"),
    "notice": ("уведомление", "уведомления", "уведомлений"), "person": ("человек", "человека", "человек"),
}
MANY = {"company": "companies", "city": "cities", "person": "people"}

TEXTS = {
    # around the page
    "Map": "Карта", "Jobs": "Вакансии", "Market": "Рынок", "Layoffs": "Сокращения", "Companies": "Компании",
    "Openings come from the companies' own job boards and the public job services of Sweden and Czechia, jobs.ge and jobsearch.az, US layoffs from official WARN notices, those in Quebec from its ministry of labour, European ones from Eurofound's European Restructuring Monitor. All are announcements of planned job losses; the final number can differ. Collected automatically, updated {when} UTC.":
        "Вакансии взяты с сайтов самих компаний, из государственных служб занятости Швеции и Чехии, с jobs.ge и jobsearch.az. Сокращения в США взяты из официальных уведомлений WARN, в Квебеке из министерства труда, в Европе из European Restructuring Monitor агентства Eurofound. Это объявления о планах, итоговое число может отличаться. Собрано автоматически, обновлено {when} UTC.",
    "no date": "без даты", "and {n} more": "и ещё {n}", "source": "источник", "not stated": "не указано", "Open job": "Вакансия",
    "Date": "Дата", "Company": "Компания", "Place": "Место", "People": "Человек", "City": "Город", "Job": "Вакансия", "Open jobs": "Вакансии", "Looking for": "Кого ищут",
    "No notices on record.": "Уведомлений нет.", "Follow by RSS": "Подписаться по RSS", "See on the map": "На карте", "See them on the map": "Показать на карте",
    # kinds of work
    "Software engineering": "Разработка", "AI and research": "ИИ и исследования", "Data": "Данные", "Cloud and infrastructure": "Облака и инфраструктура",
    "Security": "Безопасность", "Product and project": "Продукты и проекты", "Design": "Дизайн", "Testing": "Тестирование", "Hardware": "Железо и электроника",
    "Support and solutions": "Поддержка и внедрение", "Other": "Другое",
    "intern": "стажёры", "junior": "junior", "level not named": "уровень не указан", "senior": "senior", "staff": "staff", "lead": "руководители",
    # cities of a company
    "By city": "По городам", "Layoffs, two years": "Сокращения за два года", "last {day}": "последнее {day}", "Change since {day}": "Изменение с {day}",
    "A job open in several cities is counted in each.": "Вакансия, открытая в нескольких городах, учтена в каждом.",
    "Jobs advertised for more than six months are left out: {n}.": "Объявления старше полугода не показаны: {n}.",
    "More cities that are not shown: {n}.": "Ещё городов, которые не показаны: {n}.",
    "Jobs that name no city, only a country, a state or remote work: {n}.": "Вакансий без города (только страна, штат или удалённая работа): {n}.",
    # layoffs
    "Latest layoffs": "Последние сокращения", "Latest layoffs in the US and Europe": "Последние сокращения в США и Европе",
    "US WARN notices and large job cuts in the EU and Norway, updated automatically: company, place and number of people affected.":
        "Уведомления WARN в США и крупные сокращения в ЕС и Норвегии: компания, место и число людей. Обновляется автоматически.",
    "Official layoff notices in the US and large job cuts announced in the EU and Norway, newest first.":
        "Официальные уведомления о сокращениях в США и крупные сокращения в ЕС и Норвегии, сначала новые.",
    "announcements in 30 days": "объявлений за 30 дней", "people affected": "человек затронуто", "By country": "По странам", "US states": "Штаты США", "Newest": "Новые",
    "Coverage differs, so do not compare countries: a small number means few cases were collected there, not few layoffs.":
        "Охват разный, поэтому сравнивать страны нельзя: маленькое число значит, что там собрано мало случаев, а не что сокращений мало.",
    "Layoffs in {place}": "Сокращения: {place}", "Showing the newest {n} of {all}.": "Показаны новые: {n} из {all}.", "{n} on record.": "Всего записей: {n}.",
    "Follow {place} by RSS": "{place}: подписка по RSS", "All countries and states": "Все страны и штаты",
    "{n} layoffs in {place} with the company, the place, the number of people affected and the source.": "Сокращения ({place}): {n}. Компания, место, число людей и источник.",
    # companies
    "Companies hiring in tech": "Кто нанимает в IT", "Open tech jobs on each company's own job board.": "Открытые IT-вакансии на сайтах самих компаний.",
    "Open tech jobs at {n} companies, taken from their own job boards.": "Открытые IT-вакансии с сайтов самих компаний, всего компаний: {n}.",
    "{company}: hiring and layoffs": "{company}: вакансии и сокращения", "open tech jobs": "открытых IT-вакансий", "layoff notices": "уведомлений о сокращениях",
    "people in those notices": "человек в этих уведомлениях", "jobs since {day}": "вакансий с {day}", "Layoff notices": "Уведомления о сокращениях", "Open tech jobs": "Открытые IT-вакансии",
    "No open jobs are held here for this company. Its career site may not be among the sources, so this does not mean that it is not hiring.":
        "Открытых вакансий этой компании у нас нет. Её сайт может не входить в источники, поэтому это не значит, что она не нанимает.",
    "(newest {n} of {all})": "(новые: {n} из {all})", "{company}: {n} open tech jobs.": "{company}, открытых IT-вакансий: {n}.",
    "{company}: {n} open tech jobs and {notices} official layoff notices.": "{company}, открытых IT-вакансий: {n}, официальных уведомлений о сокращениях: {notices}.",
    # jobs by skill and place
    "Tech jobs by skill and place": "IT-вакансии по навыкам и городам", "Tech jobs by skill, country and city": "IT-вакансии по навыкам, странам и городам",
    "{n} open tech jobs from the employers' own job boards. Ads older than six months are left out.": "Открытых IT-вакансий с сайтов самих компаний: {n}. Объявления старше полугода не показаны.",
    "{n} open tech jobs by skill, country and city, straight from company job boards.": "Открытые IT-вакансии по навыкам, странам и городам прямо с сайтов компаний: {n}.",
    "Open the map": "Открыть карту", "The market in numbers": "Рынок в цифрах", "Skills": "Навыки", "Kinds of work": "Направления", "Remote": "Удалённо", "Countries": "Страны", "Cities": "Города",
    "Who is hiring, and for what": "Кто нанимает и кого ищут", "Work": "Направление", "Layoffs in this city": "Сокращения в этом городе",
    "Newest {n} of {all} notices of the last two years, all lines of work.": "Новые уведомления: {n} из {all} за два года, все отрасли.",
    "Notices of the last two years, all lines of work: {n}.": "Уведомлений за два года, все отрасли: {n}.",
    "open jobs": "открытых вакансий", "company": "компания", "companies": "компаний", "posted in the last 7 days": "опубликовано за 7 дней",
    "median of {n} published US salaries": "медиана {n} опубликованных зарплат в США", "people in layoff notices, two years": "человек в уведомлениях о сокращениях за два года",
    "jobs since {day}, at the {n} companies followed all that time": "вакансий с {day} у компаний, за которыми мы следим всё это время ({n})",
    "From the employers' own job boards, newest first. Ads older than six months are left out.": "С сайтов самих компаний, сначала новые. Объявления старше полугода не показаны.",
    "New ones by RSS": "Новые по RSS", "Who is hiring": "Кто нанимает", "Skills named with it": "Навыки, которые называют вместе с ним", "Skills named in these jobs": "Навыки из этих вакансий",
    "More": "Ещё", "All skills and places": "Все навыки и города", "{heading}: {n} open, {fresh} posted in the last 7 days. Hiring: {top}.": "{heading}. Открыто: {n}, за 7 дней: {fresh}. Нанимают: {top}.",
    # the market
    "The tech job market in numbers": "Рынок IT-вакансий в цифрах",
    "{n} open jobs at {companies} companies, from their own job boards and Sweden's public job service. Companies with other kinds of job sites are missing and US employers are over-represented, so compare the shares, not the totals.":
        "Открытых вакансий: {n}, компаний: {companies}. Данные с сайтов самих компаний и из службы занятости Швеции. Компаний с сайтами других видов здесь нет, а работодателей из США больше, чем на рынке, поэтому сравнивайте доли, а не количество.",
    "Skills named in the ads": "Навыки в объявлениях", "Skill": "Навык", "Share of jobs": "Доля вакансий", "Median US salary": "Медиана зарплаты в США", "Share since {day}, points": "Доля с {day}, пункты",
    "Best paid skills": "Самые высокооплачиваемые навыки", "Median": "Медиана", "Salaries": "Зарплат",
    "Median of published US yearly salaries, skills with 100 or more of them. A skill does not cause the salary: some are simply named in senior jobs.":
        "Медиана опубликованных годовых зарплат в США, навыки со 100 и более зарплатами. Навык не причина зарплаты: некоторые просто чаще называют в вакансиях для опытных.",
    "Remote: the share among jobs that state where the work is done.": "Удалённо: доля среди вакансий, где указан формат работы.", "Country": "Страна",
    "Hiring and cutting at once": "Нанимают и сокращают одновременно", "Notices": "Уведомлений", "Last notice": "Последнее",
    "Companies with open tech jobs and a layoff notice in the last six months. Matched by name.": "Компании с открытыми IT-вакансиями и уведомлением о сокращении за полгода. Сопоставлены по названию.",
    "Which skills grow will be shown once {n} weeks of numbers are collected.": "Какие навыки растут, будет видно, когда накопится недель: {n}.",
    "Shares are of the {n} jobs whose text can be read. Workday boards give only the title.": "Доли считаются по вакансиям, текст которых доступен: {n}. Доски Workday отдают только название.",
    "What has changed": "Что изменилось", "Then": "Было", "Now": "Стало", "Change": "Изменение",
    "Open jobs on {day} and now, only at the {n} companies followed for all that time: a newly added employer is not growth.":
        "Открытые вакансии на {day} и сейчас, только у компаний, за которыми мы следим всё это время ({n}): добавленный работодатель не считается ростом.",
    "What grows and what shrinks will be shown from {day}, after a week of unbroken collection.": "Что растёт и что сокращается, будет видно с {day}, когда накопится неделя непрерывного сбора.",
}

COUNTRIES = {
    "AD": "Андорра", "AE": "ОАЭ", "AF": "Афганистан", "AG": "Антигуа и Барбуда", "AI": "Ангилья", "AL": "Албания", "AM": "Армения", "AN": "Кюрасао",
    "AO": "Ангола", "AQ": "Антарктида", "AR": "Аргентина", "AS": "Американское Самоа", "AT": "Австрия", "AU": "Австралия", "AW": "Аруба",
    "AX": "Аландские о-ва", "AZ": "Азербайджан", "BA": "Босния и Герцеговина", "BB": "Барбадос", "BD": "Бангладеш", "BE": "Бельгия",
    "BF": "Буркина-Фасо", "BG": "Болгария", "BH": "Бахрейн", "BI": "Бурунди", "BJ": "Бенин", "BL": "Сен-Бартелеми", "BM": "Бермудские о-ва",
    "BN": "Бруней", "BO": "Боливия", "BQ": "Бонэйр, Синт-Эстатиус и Саба", "BR": "Бразилия", "BS": "Багамы", "BT": "Бутан", "BV": "о-в Буве",
    "BW": "Ботсвана", "BY": "Беларусь", "BZ": "Белиз", "CA": "Канада", "CC": "Кокосовые о-ва", "CD": "ДР Конго",
    "CF": "Центрально-Африканская Республика", "CG": "Конго", "CH": "Швейцария", "CI": "Кот-д’Ивуар", "CK": "о-ва Кука", "CL": "Чили",
    "CM": "Камерун", "CN": "Китай", "CO": "Колумбия", "CR": "Коста-Рика", "CS": "Сербия", "CU": "Куба", "CV": "Кабо-Верде", "CW": "Кюрасао",
    "CX": "о-в Рождества", "CY": "Кипр", "CZ": "Чехия", "DE": "Германия", "DJ": "Джибути", "DK": "Дания", "DM": "Доминика",
    "DO": "Доминиканская Республика", "DZ": "Алжир", "EC": "Эквадор", "EE": "Эстония", "EG": "Египет", "EH": "Западная Сахара", "ER": "Эритрея",
    "ES": "Испания", "ET": "Эфиопия", "FI": "Финляндия", "FJ": "Фиджи", "FK": "Фолклендские о-ва", "FM": "Федеративные Штаты Микронезии",
    "FO": "Фарерские о-ва", "FR": "Франция", "GA": "Габон", "GB": "Великобритания", "GD": "Гренада", "GE": "Грузия", "GF": "Французская Гвиана",
    "GG": "Гернси", "GH": "Гана", "GI": "Гибралтар", "GL": "Гренландия", "GM": "Гамбия", "GN": "Гвинея", "GP": "Гваделупа",
    "GQ": "Экваториальная Гвинея", "GR": "Греция", "GS": "Южная Георгия и Южные Сандвичевы о-ва", "GT": "Гватемала", "GU": "Гуам",
    "GW": "Гвинея-Бисау", "GY": "Гайана", "HK": "Гонконг", "HM": "о-ва Херд и Макдональд", "HN": "Гондурас", "HR": "Хорватия", "HT": "Гаити",
    "HU": "Венгрия", "ID": "Индонезия", "IE": "Ирландия", "IL": "Израиль", "IM": "о-в Мэн", "IN": "Индия",
    "IO": "Британская территория в Индийском океане", "IQ": "Ирак", "IR": "Иран", "IS": "Исландия", "IT": "Италия", "JE": "Джерси", "JM": "Ямайка",
    "JO": "Иордания", "JP": "Япония", "KE": "Кения", "KG": "Киргизия", "KH": "Камбоджа", "KI": "Кирибати", "KM": "Коморы", "KN": "Сент-Китс и Невис",
    "KP": "КНДР", "KR": "Республика Корея", "KW": "Кувейт", "KY": "о-ва Кайман", "KZ": "Казахстан", "LA": "Лаос", "LB": "Ливан", "LC": "Сент-Люсия",
    "LI": "Лихтенштейн", "LK": "Шри-Ланка", "LR": "Либерия", "LS": "Лесото", "LT": "Литва", "LU": "Люксембург", "LV": "Латвия", "LY": "Ливия",
    "MA": "Марокко", "MC": "Монако", "MD": "Молдова", "ME": "Черногория", "MF": "Сен-Мартен", "MG": "Мадагаскар", "MH": "Маршалловы о-ва",
    "MK": "Северная Македония", "ML": "Мали", "MM": "Мьянма", "MN": "Монголия", "MO": "Макао", "MP": "Северные Марианские о-ва", "MQ": "Мартиника",
    "MR": "Мавритания", "MS": "Монтсеррат", "MT": "Мальта", "MU": "Маврикий", "MV": "Мальдивы", "MW": "Малави", "MX": "Мексика", "MY": "Малайзия",
    "MZ": "Мозамбик", "NA": "Намибия", "NC": "Новая Каледония", "NE": "Нигер", "NF": "о-в Норфолк", "NG": "Нигерия", "NI": "Никарагуа",
    "NL": "Нидерланды", "NO": "Норвегия", "NP": "Непал", "NR": "Науру", "NU": "Ниуэ", "NZ": "Новая Зеландия", "OM": "Оман", "PA": "Панама",
    "PE": "Перу", "PF": "Французская Полинезия", "PG": "Папуа — Новая Гвинея", "PH": "Филиппины", "PK": "Пакистан", "PL": "Польша",
    "PM": "Сен-Пьер и Микелон", "PN": "о-ва Питкэрн", "PR": "Пуэрто-Рико", "PS": "Палестина", "PT": "Португалия", "PW": "Палау", "PY": "Парагвай",
    "QA": "Катар", "RE": "Реюньон", "RO": "Румыния", "RS": "Сербия", "RU": "Россия", "RW": "Руанда", "SA": "Саудовская Аравия",
    "SB": "Соломоновы о-ва", "SC": "Сейшельские о-ва", "SD": "Судан", "SE": "Швеция", "SG": "Сингапур", "SH": "о-в Св. Елены", "SI": "Словения",
    "SJ": "Шпицберген и Ян-Майен", "SK": "Словакия", "SL": "Сьерра-Леоне", "SM": "Сан-Марино", "SN": "Сенегал", "SO": "Сомали", "SR": "Суринам",
    "SS": "Южный Судан", "ST": "Сан-Томе и Принсипи", "SV": "Сальвадор", "SX": "Синт-Мартен", "SY": "Сирия", "SZ": "Эсватини", "TC": "Тёркс и Кайкос",
    "TD": "Чад", "TF": "Французские Южные территории", "TG": "Того", "TH": "Таиланд", "TJ": "Таджикистан", "TK": "Токелау", "TL": "Восточный Тимор",
    "TM": "Туркменистан", "TN": "Тунис", "TO": "Тонга", "TR": "Турция", "TT": "Тринидад и Тобаго", "TV": "Тувалу", "TW": "Тайвань", "TZ": "Танзания",
    "UA": "Украина", "UG": "Уганда", "UM": "Внешние малые о-ва (США)", "US": "США", "UY": "Уругвай", "UZ": "Узбекистан", "VA": "Ватикан",
    "VC": "Сент-Винсент и Гренадины", "VE": "Венесуэла", "VG": "Виргинские о-ва (Великобритания)", "VI": "Виргинские о-ва (США)", "VN": "Вьетнам",
    "VU": "Вануату", "WF": "Уоллис и Футуна", "WS": "Самоа", "XK": "Косово", "YE": "Йемен", "YT": "Майотта", "ZA": "Южно-Африканская Республика",
    "ZM": "Замбия", "ZW": "Зимбабве",
}
CITIES = {
    "Moscow": "Москва", "Saint Petersburg": "Санкт-Петербург", "Almaty": "Алматы", "Astana": "Астана", "Shymkent": "Шымкент", "Karaganda": "Караганда", "Tashkent": "Ташкент",
    "Samarkand": "Самарканд", "Bishkek": "Бишкек", "Baku": "Баку", "Tbilisi": "Тбилиси", "Batumi": "Батуми", "Yerevan": "Ереван", "Minsk": "Минск", "Chisinau": "Кишинёв",
    "Kyiv": "Киев", "Kiev": "Киев", "Lviv": "Львов", "Dushanbe": "Душанбе", "Novosibirsk": "Новосибирск", "Yekaterinburg": "Екатеринбург", "Kazan": "Казань", "Nizhny Novgorod": "Нижний Новгород",
    "Berlin": "Берлин", "Munich": "Мюнхен", "München": "Мюнхен", "Hamburg": "Гамбург", "Frankfurt": "Франкфурт", "Cologne": "Кёльн", "Köln": "Кёльн", "Stuttgart": "Штутгарт", "Düsseldorf": "Дюссельдорф",
    "Vienna": "Вена", "Wien": "Вена", "Zurich": "Цюрих", "Zürich": "Цюрих", "Geneva": "Женева", "Paris": "Париж", "Lyon": "Лион", "London": "Лондон", "Manchester": "Манчестер", "Cambridge": "Кембридж",
    "Edinburgh": "Эдинбург", "Dublin": "Дублин", "Amsterdam": "Амстердам", "Rotterdam": "Роттердам", "Eindhoven": "Эйндховен", "Brussels": "Брюссель", "Luxembourg": "Люксембург", "Madrid": "Мадрид",
    "Barcelona": "Барселона", "Lisbon": "Лиссабон", "Lisboa": "Лиссабон", "Porto": "Порту", "Rome": "Рим", "Milan": "Милан", "Milano": "Милан", "Warsaw": "Варшава", "Warszawa": "Варшава", "Krakow": "Краков", "Kraków": "Краков",
    "Wroclaw": "Вроцлав", "Wrocław": "Вроцлав", "Gdansk": "Гданьск", "Gdańsk": "Гданьск", "Prague": "Прага", "Praha": "Прага", "Brno": "Брно", "Budapest": "Будапешт", "Bucharest": "Бухарест", "Sofia": "София", "Belgrade": "Белград",
    "Athens": "Афины", "Limassol": "Лимасол", "Nicosia": "Никосия", "Istanbul": "Стамбул", "Ankara": "Анкара", "Tel Aviv": "Тель-Авив", "Haifa": "Хайфа", "Jerusalem": "Иерусалим", "Dubai": "Дубай", "Abu Dhabi": "Абу-Даби",
    "Riyadh": "Эр-Рияд", "Doha": "Доха", "Cairo": "Каир", "Stockholm": "Стокгольм", "Gothenburg": "Гётеборг", "Göteborg": "Гётеборг", "Copenhagen": "Копенгаген", "Oslo": "Осло", "Helsinki": "Хельсинки",
    "Tallinn": "Таллин", "Riga": "Рига", "Vilnius": "Вильнюс", "New York": "Нью-Йорк", "New York City": "Нью-Йорк", "San Francisco": "Сан-Франциско", "San Jose": "Сан-Хосе", "Los Angeles": "Лос-Анджелес", "San Diego": "Сан-Диего",
    "Seattle": "Сиэтл", "Boston": "Бостон", "Chicago": "Чикаго", "Austin": "Остин", "Dallas": "Даллас", "Houston": "Хьюстон", "Denver": "Денвер", "Atlanta": "Атланта", "Miami": "Майами", "Washington": "Вашингтон",
    "Philadelphia": "Филадельфия", "Phoenix": "Финикс", "Toronto": "Торонто", "Montreal": "Монреаль", "Montréal": "Монреаль", "Vancouver": "Ванкувер", "Ottawa": "Оттава", "Mexico City": "Мехико", "São Paulo": "Сан-Паулу", "Sao Paulo": "Сан-Паулу",
    "Buenos Aires": "Буэнос-Айрес", "Tokyo": "Токио", "Osaka": "Осака", "Seoul": "Сеул", "Beijing": "Пекин", "Shanghai": "Шанхай", "Shenzhen": "Шэньчжэнь", "Taipei": "Тайбэй", "Singapore": "Сингапур", "Hong Kong": "Гонконг",
    "Bengaluru": "Бангалор", "Bangalore": "Бангалор", "Hyderabad": "Хайдарабад", "Pune": "Пуна", "Mumbai": "Мумбаи", "Chennai": "Ченнаи", "Delhi": "Дели", "Gurugram": "Гургаон", "Noida": "Нойда", "Sydney": "Сидней", "Melbourne": "Мельбурн",
    "Bangkok": "Бангкок", "Manila": "Манила", "Jakarta": "Джакарта", "Kuala Lumpur": "Куала-Лумпур",
}
STATES = {
    "AL": "Алабама", "AK": "Аляска", "AZ": "Аризона", "AR": "Арканзас", "CA": "Калифорния", "CO": "Колорадо", "CT": "Коннектикут", "DE": "Делавэр", "DC": "Округ Колумбия", "FL": "Флорида", "GA": "Джорджия (США)",
    "HI": "Гавайи", "ID": "Айдахо", "IL": "Иллинойс", "IN": "Индиана", "IA": "Айова", "KS": "Канзас", "KY": "Кентукки", "LA": "Луизиана", "ME": "Мэн", "MD": "Мэриленд", "MA": "Массачусетс", "MI": "Мичиган", "MN": "Миннесота",
    "MS": "Миссисипи", "MO": "Миссури", "MT": "Монтана", "NE": "Небраска", "NV": "Невада", "NH": "Нью-Гэмпшир", "NJ": "Нью-Джерси", "NM": "Нью-Мексико", "NY": "Нью-Йорк (штат)", "NC": "Северная Каролина", "ND": "Северная Дакота",
    "OH": "Огайо", "OK": "Оклахома", "OR": "Орегон", "PA": "Пенсильвания", "RI": "Род-Айленд", "SC": "Южная Каролина", "SD": "Южная Дакота", "TN": "Теннесси", "TX": "Техас", "UT": "Юта", "VT": "Вермонт", "VA": "Виргиния",
    "WA": "Вашингтон (штат)", "WV": "Западная Виргиния", "WI": "Висконсин", "WY": "Вайоминг", "PR": "Пуэрто-Рико",
}
# Where Russian is the usual language of a search for work.
RUSSIAN_SPEAKING = {"RU", "KZ", "UZ", "KG", "TJ", "TM", "AZ", "AM", "GE", "BY", "MD", "UA"}
missing = set()         # texts asked for in Russian that have none, for the test


async def speak_russian():
    """A dependency of the addresses under /ru/. Async, so that the page is made in the same context."""
    LANG.set("ru")


def russian():
    return LANG.get() == "ru"


def t(text, **values):
    if russian():
        if text not in TEXTS:
            missing.add(text)
        text = TEXTS.get(text, text)
    return text.format(**values) if values else text


def num(n):
    return f"{n:,}".replace(",", "\u00a0") if russian() else f"{n:,}"


def count(n, one):
    """"3 jobs", «3 вакансии»"""
    if russian():
        form = 0 if n % 10 == 1 and n % 100 != 11 else 1 if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else 2
        return f"{num(n)} {FORMS[one][form]}"
    return f"{num(n)} {one if n == 1 else MANY.get(one, one + 's')}"


def country(code):
    return COUNTRIES.get(code) or country_name(code) if russian() else country_name(code)


def city(name):
    return CITIES.get(name, name) if russian() else name


def in_words(place, code):
    """"Berlin, Germany" as "Берлин, Германия": the names known here, the rest as written."""
    if not russian() or not place:
        return place
    english = country_name(code) if code else None
    parts = [COUNTRIES.get(code, p) if p == english else CITIES.get(p, p) for p in re.split(r"(, |; )", place)]
    return "".join(parts)
