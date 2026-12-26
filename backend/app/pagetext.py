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
    "jobs since {day}, at the {n} companies followed all that time: {opened} opened, {closed} taken down":
        "вакансий с {day} у компаний, за которыми мы следим всё это время ({n}): открыто {opened}, снято {closed}",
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
    # change, age of the ads and how it is counted
    "Since {day}: {opened} jobs opened, {closed} taken down.": "С {day} открыто вакансий: {opened}, снято: {closed}.",
    "In the last 7 days: {opened} opened, {closed} taken down.": "За последние 7 дней открыто: {opened}, снято: {closed}.",
    "Layoff notices in that time: {n}, people in them: {people}. They are not part of the change.":
        "Уведомлений о сокращениях за это время: {n}, людей в них: {people}. В изменение они не входят.",
    "How this is counted": "Как это считается", "How it is counted": "Как это считается", "Median age, days": "Медианный возраст, дней",
    "Age of the ads": "Возраст объявлений", "freshness": "свежесть", "days, median age": "дней, медианный возраст",
    "older than 60 days": "старше 60 дней", "older than 90 days": "старше 90 дней",
    "of {n} closed ads came back with the same text": "снятых объявлений вернулись с тем же текстом (всего снято {n})",
    "Of {n} jobs. An old ad is not proof of a fake one: some positions are hard to fill, and some are open all year.":
        "По вакансиям: {n}. Старое объявление не доказывает, что оно пустое: одни места трудно закрыть, другие открыты круглый год.",
    "Not known: its job board does not tell when each ad was published.": "Неизвестен: сайт вакансий компании не сообщает, когда опубликовано каждое объявление.",
    "How long jobs have been open": "Как давно открыты вакансии", "All jobs": "Все вакансии", "Jobs with a date": "Вакансий с датой",
    "Over 60 days": "Старше 60 дней", "Over 90 days": "Старше 90 дней",
    "Open jobs whose job board tells when they were published. An old ad is not proof of a fake one.":
        "Открытые вакансии, для которых известна дата публикации. Старое объявление не доказывает, что оно пустое.",
    "Jobs for beginners": "Вакансии для начинающих", "Intern and junior": "Стажёры и junior", "Senior and above": "Senior и выше", "Level not named": "Уровень не указан",
    "Read from the job title. Most titles name no level, so compare the kinds of work with each other. The change month by month is being collected.":
        "По названию вакансии. В большинстве названий уровня нет, поэтому сравнивайте направления между собой. Изменение по месяцам пока накапливается.",
    "Where the numbers come from, what they leave out and how sure they are.": "Откуда взяты цифры, чего в них нет и насколько они точны.",
    "Where the numbers come from": "Откуда взяты цифры", "What grew and what shrank": "Что выросло и что сократилось", "What is guessed": "Что определяется приблизительно",
    "Every job is read from the employer's own job board or a public job service, every layoff from an official notice or the European Restructuring Monitor. Each links to its source.":
        "Каждая вакансия взята с сайта самого работодателя или из государственной службы занятости, каждое сокращение — из официального уведомления или European Restructuring Monitor. У каждой записи есть ссылка на источник.",
    "Not every employer is covered. Nothing is read where a site forbids it, which is why Google, Amazon, Apple and Meta are missing. Almost half of the jobs are in the US. So compare shares and changes, not totals.":
        "Здесь есть не все работодатели. Если сайт запрещает автоматическое чтение, мы его не читаем, поэтому нет Google, Amazon, Apple и Meta. Почти половина вакансий находится в США. Поэтому сравнивайте доли и изменения, а не общие числа.",
    "Ads of one company with the same title and skills are one job, in however many cities they appear.":
        "Объявления одной компании с одинаковыми названием и навыками считаются одной вакансией, в скольких бы городах они ни появились.",
    "Net change = jobs opened minus jobs taken down, over 7 or 30 days. An employer is counted only if it was followed for the whole time with all of its job boards: a newly added source is not growth.":
        "Изменение = открытые вакансии минус снятые, за 7 или 30 дней. Работодатель учитывается, только если мы всё это время следили за всеми его сайтами вакансий: новый источник — это не рост.",
    "If a job board does not answer, its jobs are neither open nor closed until it does. Nothing is shown before a week of unbroken collection.":
        "Если сайт вакансий не отвечает, его вакансии не считаются ни открытыми, ни снятыми, пока он не ответит. До недели непрерывного сбора изменения не показываются.",
    "People in layoff notices are shown next to the change and are not subtracted. A notice covers every line of work, may name another place than the one where people worked, and is filed weeks or months ahead.":
        "Люди из уведомлений о сокращениях показаны рядом с изменением и не вычитаются из него. Уведомление охватывает все профессии, может называть не то место, где люди работали, и подаётся за недели или месяцы.",
    "A job that is taken down was filled, cancelled or moved. The source does not say which.": "Снятую вакансию закрыли, отменили или перенесли. Что именно, источник не сообщает.",
    "The age is counted from the day the employer published the ad. Workday tells no more than 30 days, SuccessFactors and HRMOS no date at all for older ads. Personio and Breezy give dates that differ from those on their own pages. Employers with more than a fifth of their jobs on these five get no number: the few dates that are known would mislead.":
        "Возраст считается со дня, когда работодатель опубликовал объявление. Workday не сообщает возраст больше 30 дней, SuccessFactors и HRMOS не дают дат для старых объявлений. Personio и Breezy дают даты, которые расходятся с датами на их же страницах. Если на этих пяти системах больше пятой части вакансий работодателя, числа у него нет: немногие известные даты ввели бы в заблуждение.",
    "The dates of 80 random old ads were compared with their pages. On the other job boards 45 pages showed a date, and 44 of them agreed with ours within a day.":
        "Даты 80 случайных старых объявлений сверены с их страницами. На остальных системах дату показали 45 страниц, и 44 из них совпали с нашими с точностью до дня.",
    "Freshness is 100 minus half of the percentage older than 60 days minus half of the percentage older than 90 days. 100 means that nothing is older than 60 days, 0 that everything is older than 90. The limits are conventions, not findings.":
        "Свежесть — это 100 минус половина процента объявлений старше 60 дней и минус половина процента старше 90. 100 значит, что нет ничего старше 60 дней, 0 — что всё старше 90. Эти границы условны, а не найдены исследованием.",
    "Once at least 10 ads of an employer were taken down, the score also counts how many came back within 90 days as a new ad with the same text in the same place. It takes off up to half of the score.":
        "Когда у работодателя снято хотя бы 10 объявлений, оценка учитывает и то, сколько из них за 90 дней вернулись как новые, с тем же текстом и в том же месте. Это снижает оценку не больше чем вдвое.",
    "This does not show that a job is fake. Hard searches take long, some jobs are open all year, and jobs that are filled fast are seen less often among the open ones. Half of all tech jobs here have been open for about two months or longer.":
        "Это не доказывает, что вакансия пустая. Редкого специалиста ищут долго, некоторые места открыты круглый год, а быстро закрытые вакансии реже попадают в число открытых. Половина всех IT-вакансий здесь открыта около двух месяцев и дольше.",
    "The kind of work and the seniority are read from the job title. In a check of 300 jobs by hand, about 5% were not tech jobs, 4% had the wrong kind of work and 3% the wrong seniority; the rules were corrected after that.":
        "Направление и уровень определяются по названию вакансии. При ручной проверке 300 вакансий около 5% оказались не из IT, у 4% было неверное направление и у 3% неверный уровень; после этого правила исправлены.",
    "Skills are the technologies that the ad names. It may name some that the job does not require.":
        "Навыки — это технологии, названные в объявлении. Среди них бывают и те, которые для работы не обязательны.",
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
