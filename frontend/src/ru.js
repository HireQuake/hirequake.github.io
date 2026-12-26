// Russian. The keys are the English texts in the code; test/i18n.test.mjs
// checks that none is missing.

/** 1, 2-4, 5 and more */
export const FORMS = {
  job: ["вакансия", "вакансии", "вакансий"],
  "open job": ["открытая вакансия", "открытые вакансии", "открытых вакансий"],
  "new job": ["новая вакансия", "новые вакансии", "новых вакансий"],
  layoff: ["сокращение", "сокращения", "сокращений"],
  "new layoff": ["новое сокращение", "новых сокращения", "новых сокращений"],
  day: ["день", "дня", "дней"],
  country: ["страна", "страны", "стран"],
  source: ["источник", "источника", "источников"],
  place: ["место рядом", "места рядом", "мест рядом"],
};

export const TEXTS = {
  // App
  "Hire Quake: live map of tech jobs and layoffs": "Hire Quake: живая карта IT-вакансий и сокращений",
  "{n} on screen": "На экране: {n}",
  "Could not load the data: {error}": "Не удалось загрузить данные: {error}", ". Is the server running?": ". Сервер запущен?",
  "Sample data. Real jobs appear after the first collection.": "Это пример. Настоящие вакансии появятся после первого сбора.",
  "{n} since your last visit": "С прошлого визита: {n}", Dismiss: "Скрыть", "Only jobs since your last visit": "Только новые с прошлого визита",
  "Only {country}": "Только {country}", "Layoffs hidden": "Сокращения скрыты", "New ones in Telegram": "Новые в Telegram",
  "New jobs and layoffs in Telegram": "Новые вакансии и сокращения в Telegram",
  "All of these jobs on one page, with an RSS feed of new ones": "Все эти вакансии на одной странице и RSS с новыми",
  "List & RSS": "Списком и RSS", Tools: "Инструменты", List: "Список", Filters: "Фильтры", Replay: "Повтор", Stats: "Цифры",
  Layoffs: "Сокращения", About: "О карте", "3D": "3D",
  "Every current event, whatever the filters": "Все текущие записи, без учёта фильтров",
  "Everything within the date and confidence filters": "Всё, что проходит по дате и достоверности",
  "По-русски": "In English",
  // Search
  Search: "Поиск", "Try: remote python germany": "Например: удалённо python германия", "Nothing found for “{query}”.": "По запросу «{query}» ничего не найдено.",
  Filter: "Фильтр", Skill: "Навык", Company: "Компания", Country: "Страна", City: "Город", Job: "Вакансия",
  // List
  Lists: "Списки", Latest: "Новые", Top: "Топ", Saved: "Моё", Companies: "Компании", Cities: "Города", Countries: "Страны",
  "Loading the jobs…": "Загружаю вакансии…",
  "Nothing here with these filters. Zoom out or clear them.": "С такими фильтрами здесь пусто. Отдалите карту или сбросьте их.",
  Jobs: "Вакансии", "no longer listed": "снята с публикации", Remove: "Убрать", "Mark changes as seen": "Отметить просмотренным",
  "Press Save on a job to keep it here, or Watch on a company to see what changed since your last visit. The list is kept in this browser only.":
    "Нажмите «Сохранить» у вакансии, и она останется здесь, или «Следить» у компании, чтобы видеть, что изменилось с прошлого визита. Список хранится только в этом браузере.",
  // Filters
  "Clear all": "Сбросить", Close: "Закрыть", "Open jobs": "Вакансии", "Salary published": "Указана зарплата", Role: "Направление",
  "Skills named in the ad": "Навыки из объявления", "Find a skill": "Найти навык", "No such skill in these jobs.": "В этих вакансиях такого навыка нет.",
  Level: "Уровень", Workplace: "Формат", Posted: "Опубликовано", All: "Все", Confidence: "Достоверность", Any: "Любая",
  "Medium and high": "Средняя и высокая", "High only": "Только высокая", "Last 24 hours": "За сутки", "Last 7 days": "За 7 дней",
  "Last 30 days": "За 30 дней", "Last 90 days": "За 90 дней", "Last 6 months": "За полгода", "Last year": "За год", "Any time": "За всё время",
  "Last {n} days": "За {n} дн.",
  "Role and level are read from the job title, skills from its text: an ad may name one it does not require. Workplace and salary appear only where the employer states them. These filters do not hide layoffs.":
    "Направление и уровень определены по названию вакансии, навыки — по тексту: в нём может быть и необязательный. Формат и зарплата видны, только если их указал работодатель. Сокращения этими фильтрами не скрываются.",
  // Names of roles, levels and workplaces
  Software: "Разработка", "AI & research": "ИИ и наука", Data: "Данные", "Cloud & infra": "Облака и инфраструктура", Security: "Безопасность",
  "Product & projects": "Продукты и проекты", Design: "Дизайн", Testing: "Тестирование", Hardware: "Железо", "Support & solutions": "Поддержка и внедрение",
  Other: "Другое", Intern: "Стажёр", Junior: "Junior", "No level stated": "Не указан", Senior: "Senior", "Staff+": "Staff+", "Lead & manager": "Руководитель",
  Remote: "Удалённо", Hybrid: "Гибрид", "On site": "В офисе",
  // Cards
  "posted today": "опубликована сегодня", "open for more than {days}": "открыта дольше 90 дней", "open for {days}": "открыта {days}",
  Back: "Назад", "Copy this link:": "Скопируйте ссылку:", "Link copied": "Скопировано", "Copy link": "Ссылка", "Open job": "Вакансия", Layoff: "Сокращение",
  "and {n} more": "и ещё {n}", "is hiring": "ищет сотрудника", "announced a layoff": "объявлено сокращение",
  "Show only jobs that name {skill}": "Показать только вакансии с {skill}", People: "Человек", Place: "Место",
  "Shown at the centre of the country; the exact town is not known.": "Показано в центре страны: город неизвестен.",
  "Shown at the centre of the state; the exact town is not known.": "Показано в центре штата: город неизвестен.",
  "Shown at the centre of the district; the exact town is not known.": "Показано в центре округа: город неизвестен.",
  "Also in": "Ещё в", Date: "Дата", Source: "Источник", high: "высокая", medium: "средняя", low: "низкая",
  "Finding the ad…": "Ищу объявление…", "Open the job ad": "Открыть вакансию", "Open the source": "Открыть источник", Save: "Сохранить", "In saved": "Сохранено",
  "All {n} at {company}": "Все в {company}: {n}", "All {n} here": "Все в этом месте: {n}", Watching: "Слежу", Watch: "Следить", Page: "Страница",
  "Nothing on the map for this company right now.": "Сейчас у этой компании на карте ничего нет.", "Zoom in to the jobs": "Приблизить к вакансиям",
  "Open postings": "Открытые объявления",
  // Statistics
  Statistics: "Статистика", "Jobs on the screen, by role": "Вакансии на экране по направлениям",
  "The dollar figure is the median of published US yearly salaries, given only for 20 ads or more. {some} of {all} jobs state a salary.":
    "Сумма в долларах — медиана опубликованных годовых зарплат в США, если их не меньше 20. Зарплата указана у {some} из {all} вакансий.",
  "Skills named most": "Самые частые навыки", "Workplace, where stated": "Формат, где он указан", "Time since posting": "Возраст объявлений",
  "{n} d": "{n} дн.", median: "медиана", "last 7 days": "за 7 дней", "over 90 days": "старше 90 дней",
  "An old ad is not proof of a fake one: some positions stay open all year.": "Старое объявление не обязательно пустое: бывают места, открытые круглый год.",
  "New per week, whole world": "Новых за неделю, весь мир", hiring: "вакансий", layoff: "сокращений",
  "Loading…": "Загружаю…", "Not enough history yet.": "Истории пока мало.",
  // Growth
  Growth: "Рост", "Where hiring grows": "Где растёт найм", "{n} days": "{n} дн.",
  "{opened} opened, {closed} taken down": "открыто {opened}, снято {closed}",
  "Not known yet. A change is counted only after a week of unbroken collection, so it will be here from {day}.":
    "Пока неизвестно. Изменение считается только после недели непрерывного сбора, поэтому появится с {day}.",
  "Jobs since {day}, only at the {n} employers followed all that time. The filters do not apply here.":
    "Вакансии с {day}, только у работодателей, за которыми мы следим всё это время ({n}). Фильтры здесь не действуют.",
  shrinking: "сокращается", "little change": "почти без изменений", growing: "растёт",
  "Layoff notices in that time: {n}, people in them: {people}. They are not part of the change.":
    "Уведомлений о сокращениях за это время: {n}, людей в них: {people}. В изменение они не входят.",
  "Kinds of work": "Направления", "Cities that grow most": "Города с наибольшим ростом", "Cities that shrink most": "Города с наибольшим спадом",
  "Employers that grow most": "Работодатели с наибольшим ростом", "Employers that shrink most": "Работодатели с наибольшим спадом",
  "How it is counted": "Как это считается", "{net} jobs: {opened} opened, {closed} taken down": "{net} вакансий: открыто {opened}, снято {closed}",
  "People in layoff notices: {n}": "Людей в уведомлениях о сокращениях: {n}",
  "Hide zombie jobs": "Скрыть «зомби»-вакансии",
  "Hides jobs advertised for more than 90 days. An old ad is not proof of a fake one.":
    "Скрывает вакансии, открытые больше 90 дней. Старое объявление не доказывает, что оно пустое.",
  // Replay
  "Pause replay": "Остановить", "Play replay": "Запустить", "Time position": "Момент времени", "Back to live": "Вернуться к текущему", Live: "Сейчас",
  "{days}, by posting date · open jobs only": "{days}, по дате публикации · только открытые",
  // Freshness
  "date unknown": "дата неизвестна", "just now": "только что", "{n}s ago": "{n} с назад", "{n}m ago": "{n} мин назад", "{n}h ago": "{n} ч назад", "{n}d ago": "{n} дн. назад",
  "{n}s": "{n} с", "{n}m": "{n} мин", "{n}h": "{n} ч", "{n}d": "{n} дн.",
  "{n} down": "не отвечает: {n}", "{n} lagging": "отстаёт: {n}", "updated {age}": "обновлено {age}",
  // Places and money
  Unknown: "Неизвестно", "{place}, city not stated": "{place}, город не указан", "{place}, town not placed": "{place}, город не определён", Here: "Здесь",
  hour: "час", day: "день", week: "неделя", month: "месяц", year: "год",
  // Sources
  "{name} job board": "Вакансии на {name}", "Platsbanken, Sweden's public job service": "Platsbanken, служба занятости Швеции", "US WARN notice": "Уведомление WARN (США)",
  "US WARN notice (CanaryWhistle)": "Уведомление WARN, США (CanaryWhistle)",
  "Czech Labour Office": "Бюро труда Чехии", "Quebec collective dismissal notice": "Уведомление о коллективном увольнении (Квебек)",
  "Eurofound restructuring monitor": "Мониторинг Eurofound", "News headline (GDELT)": "Заголовок новости (GDELT)", "Adzuna job aggregator": "Агрегатор Adzuna",
  "Company career page": "Сайт компании",
  // Map
  "open job": "вакансия", "Only the area is known; the circle is at its centre.": "Известна только область, круг стоит в её центре.",
  "{places} close together. Click to zoom in.": "{places}. Нажмите, чтобы приблизить.", "around {place}": "{place} и рядом",
  // About
  "About Hire Quake": "О карте Hire Quake",
  "Taken from the employer or the state: the company's own job board (Greenhouse, Ashby, Workday and others), the public job services of Sweden and Czechia, and the notices that employers in the US (WARN) and Quebec must file before a mass layoff.":
    "Взято у работодателя или государства: сайт вакансий самой компании (Greenhouse, Ashby, Workday и другие), государственные службы занятости Швеции и Чехии и уведомления, которые работодатели США (WARN) и Квебека обязаны подавать перед массовым сокращением.",
  "Read by someone in between: large job cuts in the EU and Norway collected from the press by Eurofound, an EU agency, and jobs from company career pages or the Adzuna aggregator.":
    "Прошло через посредника: крупные сокращения в ЕС и Норвегии, которые собирает из прессы агентство ЕС Eurofound, а также вакансии с сайтов компаний и агрегатора Adzuna.",
  "News headlines (GDELT) matched by keyword. A hint, not a confirmed fact. Drawn faded.":
    "Заголовки новостей (GDELT), найденные по словам. Это намёк, а не подтверждённый факт. Нарисованы бледнее.",
  "A live map of the tech labour market. Every green icon is a job that is open now, every red one a layoff of the past year. From afar, places are bubbles sized by their number of jobs; a red edge means there were layoffs too. Zoom in and each job gets an icon for its role. Recent ones are brighter. 3D turns the bubbles into columns.":
    "Живая карта IT-рынка труда. Зелёный значок — открытая сейчас вакансия, красный — сокращение за последний год. Издалека места видны кругами: чем больше вакансий, тем больше круг, а красная кайма означает, что были и сокращения. Приблизьте карту, и у каждой вакансии появится значок направления. Свежие ярче. Кнопка 3D превращает круги в столбики.",
  "The shadow on the map is the night, where it is now. Jobs that flash are new since your last visit or since you opened the page. The numbers at the top count what is on the screen, without the far side of the globe; the globe button switches to a flat map.":
    "Тень на карте — это ночь там, где она сейчас. Вспыхивают вакансии, появившиеся с прошлого визита или пока страница открыта. Цифры наверху считают то, что на экране, без обратной стороны глобуса. Кнопка с глобусом включает плоскую карту.",
  "Search understands several words at once: “remote python germany”, “junior data berlin”. “List & RSS” next to the filters opens the same jobs as a page that any feed reader can follow. Ads older than six months are hidden until “Posted” in the filters says otherwise. Saved jobs, watched companies and the time of your last visit stay in this browser and are sent nowhere.":
    "Поиск понимает несколько слов сразу: «удалённо python германия», «junior data berlin». «Списком и RSS» рядом с фильтрами открывает те же вакансии страницей, на которую можно подписаться. Объявления старше полугода скрыты, пока в фильтре «Опубликовано» не выбрано другое. Сохранённые вакансии, компании и время прошлого визита хранятся в этом браузере и никуда не отправляются.",
  "Positions. Most sources name a city, not an address. Its jobs are spread around the city centre so that each can be seen: an icon is not an office. Hollow circles are jobs and layoffs known only to a country, state or district.":
    "Точки. Большинство источников называют город, а не адрес. Вакансии разложены вокруг центра города, чтобы была видна каждая: значок — это не офис. Пустые круги — вакансии и сокращения, о которых известна только страна, штат или округ.",
  "One job, several cities. A company often publishes a job once per city. Such ads are an icon in each city but one job in the lists and totals. They are matched by company, title and skills, so two openings that read the same count as one.":
    "Одна вакансия, несколько городов. Компании часто публикуют вакансию отдельно для каждого города. На карте это значок в каждом городе, а в списках и итогах одна вакансия. Они сопоставляются по компании, названию и навыкам, поэтому два одинаковых с виду места считаются одним.",
  "Skills, roles, salaries, workplace. Skills are found in the text of the ad, which can name some that the job does not require; Workday boards give only the title. The role and level are guessed from the job title and can be wrong. Salary and workplace are shown only when the employer published them.":
    "Навыки, направления, зарплаты, формат. Навыки найдены в тексте объявления, а в нём бывают и необязательные; у Workday доступно только название. Направление и уровень угаданы по названию и могут быть неверны. Зарплата и формат показаны, только если их указал работодатель.",
  "What is missing. This is not every job in the world: it covers companies whose job board can be read, and the public job services only of Sweden and Czechia. An ad that lists several cities itself is shown in the first. “Remote” without a country is left out. Layoffs cover the EU, Norway, Quebec and a few US states, so an empty country means no data, not no layoffs.":
    "Чего здесь нет. Это не все вакансии мира, а компании, чей сайт вакансий можно прочитать; государственные базы вакансий подключены только по Швеции и Чехии. Если в объявлении несколько городов, оно стоит в первом. «Удалённо» без страны не показывается. Сокращения охватывают ЕС, Норвегию, Квебек и несколько штатов США: пустая страна означает, что нет данных, а не что нет сокращений.",
  "When a job disappears. It leaves the map once the company takes it down. If a company’s board does not answer, its jobs stay as they were rather than count as closed. Replay shows today’s open jobs by posting date; jobs closed since are not in it.":
    "Когда вакансия исчезает. Она уходит с карты, когда компания снимает её. Если сайт компании не ответил, её вакансии остаются как были, а не считаются закрытыми. Повтор показывает открытые сегодня вакансии по дате публикации, закрытых в нём нет.",
  "Sources: Arbetsförmedlingen/JobTech (CC0), the Czech Labour Office (MPSV), Eurofound ERM, US state WARN lists, CanaryWhistle (US WARN notices, CC BY 4.0), the ministry of labour of Quebec, jobs.ge, jobsearch.az, company job boards. Place names: GeoNames, CC BY 4.0.":
    "Источники: Arbetsförmedlingen/JobTech (CC0), Бюро труда Чехии (MPSV), Eurofound ERM, списки WARN штатов США, CanaryWhistle (уведомления WARN, CC BY 4.0), министерство труда Квебека, jobs.ge, jobsearch.az, сайты вакансий компаний. Названия мест: GeoNames, CC BY 4.0.",
  "Jobs by skill and place": "Вакансии по навыкам и местам", "The market in numbers": "Рынок в цифрах",
  "By city": "По городам", "All cities: {n}": "Все города: {n}", "All events": "Все вместе", "laid off: {n}": "сокращено: {n}",
};
