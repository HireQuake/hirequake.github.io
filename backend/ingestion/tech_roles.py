"""
Is this a tech job? One rule for every job board.

The first version looked for "it ", "ml" or "data" anywhere in the title. On
4,326 real postings that let in "Internal Aud(it )Lead", "A(ml) Program
Manager" and every "Account Executive, Platforms": about 6% of a map that
says "tech jobs" were sales, audit and legal.

Titles are matched as whole words. A business role stays out even when a
technology is named in it, unless the title also names a building role
("Sales Engineer" and "Legal Engineering Lead" are in).
"""
import re

_BUILDS = re.compile(
    r"\b(engineers?|engineering|ingenieure?|ing[ée]nieure?s?|ingenier[oa]|developers?|entwickler(in)?|d[ée]veloppeu\w+|"
    r"software-?(entwickl|utveckl|architekt|arkitekt|ingenieur|test|engineer|develop)\w*|(web|app|java|php|sql|datenbank|anwendungs|frontend|backend|fullstack|system|spiele|spel)-?(entwickl|utveckl)\w*|"
    r"utvecklare|\w*informatiker\w*|system-?administrator\w*|datenanalyst\w*|\w*ontwikkelaar\w*|programist\w*|sviluppat\w+|"
    r"desarrollador\w*|desenvolvedor\w*|programmers?|programmier\w*|software|firmware|devops|devsecops|sre|sdet|"
    r"architects?|data scien\w+|scientists?|full ?-?stack|front ?-?end|back ?-?end|machine learning|researchers?|"
    r"data analysts?|analytics engineer\w*|(product|ux|ui|ux/ui|ui/ux|game) designers?|product design|"
    r"sysadmin|penetration tester|testers?)\b", re.I)
# The same in languages of the countries added later. A bare "engenheiro" or
# "inżynier" is as often a civil one, so those need their subject.
_BUILDS_ELSEWHERE = re.compile(
    r"\b(programador\w*|(engenheir[oa]|ingenier[oa]|ing[ée]nieure?|inżynier\w*|inženýr\w*) (?:de |of |en |in )?(?:software|dados|datos|données|sistemas|"
    r"systèmes|devops|cloud|machine learning|qa|ia|oprogramowania|danych)|(analista|cientista|arquitet[oa]|arquitecto|analyste) (?:de |en |programador)?\s?"
    r"(?:dados|datos|données|sistemas|software|soluções|soluciones|infraestrutura|infraestructura|suporte|ti|bi|segurança da informação|testes|qa|programador)|"
    r"(vývojář|vyvojar|programátor|programator|tester|analytik (?:dat|it|bi)|správce (?:sítě|sítí|it|systém|aplikac|server)|datový|databázov|kybernetick)\w*|"
    r"\w*(utvikler|udvikler|kehittäjä|ohjelmoija|programmerer|programmør|forritari|arendaja|programmeerija|programmētāj|izstrādātāj|programuotoj)\w*|"
    r"(programista|deweloper)\w*|(razvijalec|programer|razvojni inženjer)\w*|(fejlesztő|programozó|szoftver|rendszergazda)\w*|\w*fejlesztő\w*|"
    r"(yazılım|geliştirici)\w*|(programator|dezvoltator)\w*|(разработчик|программист|тестировщик|розробник|програміст|програмист|тестувальник|"
    r"системный администратор|системний адміністратор|аналитик данных|аналітик даних)\w*|(προγραμματιστ|μηχανικός λογισμικού)\w*)|"
    r"エンジニア|プログラマ|データサイエンティスト|软件|软体|軟體|工程师.*(?:算法|数据)|算法|개발자|엔지니어|مطور|מפתח", re.I)
_BUILDS_IN_RUSSIAN = re.compile(
    r"\b((бэк|фронт)[еэ]нд\w*|фулл?ст[еэ]к\w*|aqa|techlead|т[иі]млид\w*|техлид\w*|системн\w+ (аналитик|администратор|архитектор|инженер|программист)\w*|"
    r"(продуктов\w+|веб|антифрод|bi)[ -]?аналитик\w*|аналитик\w* (?:\w+ )?(данных|информационной|dwh|bi|1с|sql)\b|аналитик\w* данных|"
    r"инженер\w* (?:\w+ ){0,2}?(по )?(сопровождени|тестировани|автоматизаци|автоматизированн|данных|баз\b|инфраструктур|кибер|информационн|безопасности (данн|прил)|доступности|"
    r"мониторинг|сетев|сетей|нагрузочн|эксплуатации (?:\w+ )?(?:ит|серв|систем|баз|платформ)|технической поддержки|машинн|разработ|внедрени)\w*|сетев\w+ инженер\w*|"
    r"(devops|devsecops|mlops|appsec|sre|qa|ml|ai|bi|dwh|ит|it)[- ]?инженер\w*|информационн\w+ (безопасност|технологи|систем)\w*|кибер\w*|"
    r"администратор\w* (?:\w+ )?(баз|бд|сет|систем|серверов|linux|windows|1с)\w*|архитектор\w* (?:\w+ )?(решени|систем|данных|по\b|приложени|корпоративн|безопасност|платформ|ит)\w*|"
    r"(ит|it|enterprise|solution|дата|системный|корпоративный|технический)[- ]архитектор\w*|(продуктов\w+|ux|ui|ux/ui|графическ\w+|веб|web)[ -]?дизайнер\w*|дизайнер\w* (интерфейс|продукт)\w*|"
    r"(менеджер|руководитель|лид|владелец)\w* (?:\w+ )?(?:цифрового )?продукт[аов]*\b|техническ\w+ (писатель|лидер|аналитик|менеджер|поддержк)\w*|"
    r"(лид|руководител\w*|команд\w*|отдел\w*|направлени\w*|c\+\+|java|python|go) (?:\S+ ){0,2}?(разработк|аналитике данных|тестировани)\w*|машинн\w+ обучени\w*|нейросет\w*|(?:ии|ии-агент\w*|1с|ит|веб-мастер|верстальщик\w*))\b|"
    r"\b(proqramçı|proqramist|proqramlaşdırma|şəbəkə (mühəndis|administrator)|kiber|məlumat (mühəndis|analitik)|sistem administrator)\w*", re.I)
# Japanese is written without spaces, so there are no word borders to look for.
_BUILDS_IN_JAPANESE = re.compile(
    r"エンジニア|プログラマ|テックリード|アーキテクト|データ(?:サイエンティスト|アナリスト|分析|基盤|エンジニア)|機械学習|社内SE|(?<![A-Za-z])(?:SE|SRE|PdM|QA)(?![A-Za-z])|"
    r"(?:システム|アプリ|ソフトウェア|ソフト|Web|WEB|ウェブ|業務系?|基幹|組込み?|組み込み|ゲーム|AI|サーバー?|サーバサイド|フロントエンド|バックエンド|インフラ|クラウド|プロダクト)(?:の)?(?:設計・?)?(?:開発|運用|構築|設計|保守)|"
    r"システム(?:アナリスト|管理|企画)|インフラ|ネットワーク(?:設計|構築|運用)|セキュリティ(?:アナリスト|コンサル|スペシャリスト|担当|対策)|情報システム|情シス|"
    r"プロダクト(?:マネージャ|オーナー|デザイナ)|(?:UI|UX|Web|WEB)[^、。]{0,6}デザイナ|テスター|回路設計|(?:電気|機械|電子|機構|制御|半導体)[^、。]{0,6}設計|ヘルプデスク|DX推進")
_NOT_IN_JAPANESE = re.compile(r"営業(?!支援|システム|DX)|セールス(?!エンジニア|フォース)|障がい者|販売|施工|人事|採用担当|経理|法務|広報|マーケティング|事務(?!所)|カスタマーサクセス|ドライバー|整備")
# Power stations, buildings and kitchens, whatever the word "engineer".
_JAPANESE_TRADES = re.compile(r"プラント(?:の|関連|設計|エンジニア)|水力|熱源|土木|建築(?:設計|施工)|空調|厨房|設備保全")
_TOPIC = re.compile(
    r"\b(data|databases?|ml|ai|ia|llms?|genai|it|cloud|cyber ?-?security|security|infrastructure|platforms?|qa|"
    r"quality assurance|product managers?|product owners?|product management|(product|ux|ui|ux/ui|visual|interaction|web|graphic|"
    r"game|staff|senior|lead|principal) designers?|product design|technical (program|project|product|account|support|writer|lead)\w*|"
    r"scrum master|android|ios|java|python|kubernetes|linux|sap|crm|erp|network|systems?|analytics|robotics|"
    r"tech(nology)? lead|cto|ciso|cio)\b", re.I)
_BUSINESS = re.compile(
    r"\b(account (executive|manager|director|development)|key account|sales|vertrieb\w*|recruit\w*|sourcer|talent|marketing|"
    r"marketer|counsel|legal|lawyer|attorney|accountant|accounting|accounts (payable|receivable)|payroll|partnerships?|"
    r"partner (manager|development)|customer success|business development|financ\w+|treasury|tax|audit\w*|hr|"
    r"human resources|people (partner|operations|ops|culture|& culture)|procurement|buyer|office manager|"
    r"executive assistant|copywriter|communications|public policy|policy|facilities|underwrit\w+|aml|mlro|amlco|"
    r"compliance|credit|collections|sanctions|regulatory|guard|event\w*|customer (service|support|care)|"
    r"community|content|editor|translator|warehouse|driver|courier|(strategic|infrastructure|transactions?|deals?|capital) advisory|private equity|investment bank\w*|planners?|"
    r"schedulers?|housekeep\w*|teachers?|tutors?|actors?)\b", re.I)
# "Civil Engineer" builds, but not technology.
_OTHER_ENGINEERING = re.compile(
    r"\b(civil|structural|hvac|piping|geotechnical|sales floor|building|maintenance|plumb\w+|landscape) "
    r"(engineers?|architects?|technicians?)\b", re.I)

# Paid rating of AI answers, advertised as every profession there is.
_GIG = re.compile(r"\b(AI|ИИ)[- ]?тренер\w*|\bразметк\w* данных|\bAI (trainer|training (project|contributor|expert))\b", re.I)

# With thousands of employers come guards, builders, clinics and laboratories,
# whose titles also say "security", "engineer", "systems" and "scientist".
_OTHER_TRADE = re.compile(
    r"\bsecurity (officer|patrol\w*|dispatcher|screener|host|ambassador|driver|supervisor|cooperation)s?\b|"
    r"\b(armed|unarmed|patrol|retail|hospital|event|flex|weekend|overnight) security\b|"
    r"\b(mep|geotechnical|land development|wastewater|water resources|stormwater|(roadway|bridge|traffic|transportation) (design )?engineer\w*|"
    r"fire (protection |alarm )?engineer\w*|superintendent|electrician|plumber|welder|machinist|millwright|estimator|"
    r"bas controls|hvac|quantity surveyor|land surveyor)\b|"
    r"\b(civil|structural|environmental|architectural) engineering\b|"
    r"\benvironmental (engineer|scientist|specialist)s?\b|\bindustrial hygienist\b|"
    r"\b(locum|biomedical scientist|hospitalist|physician|nurse|nursing|pharmacist|veterinar\w*|dentist|phlebotom\w*|"
    r"medical (writer|director|science liaison)|radiograph\w*|sonograph\w*|therapist)\b|"
    r"\b(biolog\w*|chemist(ry)?|bioconjugation|immunolog\w*|in vivo|in vitro|vivarium|cell (culture|therapy|line)|"
    r"assay\w*|protein|antibod\w*|toxicolog\w*|pharmacolog\w*|pharmacokinetic\w*|dmpk|formulation scientist|histolog\w*|patholog\w*|"
    r"upstream|downstream process|clinical (scientist|research|specialist|head|development)|medicinal|laborator\w*|reagents?|"
    r"pk sciences|biophysic\w*|materials science|medical (affairs|administrator|scientist)|translational|oncology|therapeutic\w*|"
    r"analytical sciences|(sales|contracts?|benefits|leave) administrator|territory manager|category manager|facilities engineer\w*|"
    r"packaging engineer\w*|architectural|landfill|solid waste|concrete|nautical|town planning|urban planner|cnc|sensory|q?hse|roofing|septic|heavy equipment|paint(ing)?|cancer|biochem\w*|construction|"
    r"qa[ /]?qc|"
    r"quality control inspector|versorgungstechnik|cost engineer\w*|legal spend|facilit(y|ies) maintenance|refrigeration|boilers?|elevators?|geolog\w*|agronom\w*|"
    r"(equipment|hvac|chillers?) sales|transmission line|quality systems)\b", re.I)
# ... unless the job is to write software or work with data for them.
_SOFTWARE = re.compile(
    r"\b(software|firmware|embedded|platform engineer\w*|applied scientist|developers?|dev\w*ops|sre|site reliability|information systems?|data (engineer\w*|scien\w+|analyst\w*|platform|architect\w*)|machine learning|ml|ai|computational|"
    r"bioinformatic\w*|informatics|full ?-?stack|front ?-?end|back ?-?end|product (manager|owner|designer)s?|cyber\w*|"
    r"information security|security engineer\w*|it|cloud|networking|network (?:engineer\w*|admin\w*|architect\w*|security|operations|support))\b", re.I)


# No technology word makes these tech: "Nurse, Front End Days", "Machine Learning
# Engineer - Research Participants" (paid to answer questions about the job).
_NEVER = re.compile(r"^\W*security\W*$|\bsecurity force officer|\bbusiness developer\b|\bcarpenter\b|\b(?:prozess|verfahrens)?techniker tga\b|\bing[ée]nieure?(?:\W?e)?s? (?:d['’ ]affaires|commercial\w*|travaux)|\bvendas\b|\bventas\b|\bvendedor\w*|\bcommerciale?\b(?= (?:terrain|s[ée]dentaire|it\b))|"
                    r"\bmedical lab\w* (?:scientist|technolog\w*)|\bbuildings? (?:electrical|mechanical|services) engineer|\bdata collection contributor|"
                    r"\bпродаж\w*|\bпродав\w*|\bэнергетик\w*|инвестиционных проектов|\bюрист\w*|\bбухгалтер\w*|"
                    r"\bresearch participants?\b|\b(registered nurse|nurse practitioner|hospitalist|phlebotom\w*)\b", re.I)


_JAPANESE = re.compile(r"[\u3040-\u30ff]")       # kana: Chinese has none


# "Student Administrator", "Contracts Administrator" and "Administrator" alone run an office.
_ADMINISTERS = re.compile(
    r"\b(systems?|sys|network|networks|networking|wireless|database|databases|db|dba|data|linux|unix|windows|server|servers|cloud|it|ict|sap|salesforce|crm|erp|security|sql|oracle|platform|"
    r"applications?|devops|software|azure|aws|m365|o365|office 365|microsoft|sharepoint|workday|jira|atlassian|servicenow|entra|active directory|vmware|kubernetes|storage|"
    r"infrastructure|identity|iam|endpoint|intune|web|website|hris|netsuite|dynamics|power platform|power bi|tableau|snowflake|veeva|citrix|telecom\w*|voip|cyber\w*|"
    r"technical|technology|tech|help ?desk|service desk|lims|epic|hadoop|middleware|backup|exchange|messaging|virtuali\w+|mainframe|plm|cad|gis|mes)\b", re.I)


# Shops, wards and guards. An engineer or a data protection job stays, whatever department it names.
_OTHER_WORK = re.compile(r"\b(?:cashier|courtesy clerk|utility clerk|bookkeeper|expeditor|front[ -]?end[ /-]+(?:entry level|clerk|associate|supervisor|office clerk|4th person|loader|collector|maintenance|manager$|service))\b|"
                    r"\b(?:RN|LPN|physical therapist|occupational therapist|radiolog\w* technologist|surgical technologist|clinical lab\w* scientist)\b|"
                    r"\b(?:fire alarm|loss prevention|concierge|physical security|security (?:rep|associate|agent|alarm|assistant)|residential security)\b|\bofficer-security\b|"
                    r"\binsurance agent\b|\b(?:mechanics?|carpenters?|furniture|fire supp?ression|youtube host)\b|\b(?:kfz|kraftfahrzeug)\w*|\b(?:urology|pulmonary|orthop\w+|otolaryngology|cardiology|neurology)\b", re.I)
_STILL_TECH = re.compile(r"engineer|devops|\bSRE\b|develop(?:er|ment)|software|computational|data loss prevention|information security|cyber", re.I)


def is_tech(title):
    title = title or ""
    if _OTHER_WORK.search(title) and not _STILL_TECH.search(title):
        return False
    if _OTHER_ENGINEERING.search(title) or _GIG.search(title):
        return False
    if _NEVER.search(title) or (_OTHER_TRADE.search(title) and not _SOFTWARE.search(title)):
        return False
    if _JAPANESE.search(title):
        # "社内SE" builds; "SE" in an advert for a salesman does not.
        if _NOT_IN_JAPANESE.search(title) and not re.search("エンジニア|社内SE|プログラマ", title):
            return False
        if _JAPANESE_TRADES.search(title) and not re.search("ソフト|システム開発|アプリ|SE(?![A-Za-z])|DX|AI|IT", title):
            return False
        if _BUILDS_IN_JAPANESE.search(title):
            return True
    if re.search(r"\badministrators?\b", title, re.I) and _ADMINISTERS.search(title) and not re.search(
            r"\b(contracts?|payroll|benefits|leave|claims|trust|loan)\b", title, re.I):
        return True
    if _BUILDS.search(title) or _BUILDS_ELSEWHERE.search(title) or _BUILDS_IN_RUSSIAN.search(title):
        return True
    if re.search(r"\bproduct (manager|owner|management)\b", title, re.I) and not re.search(
            r"\bproduct marketing\b", title, re.I):
        return True      # "Product Manager, Payroll" builds the payroll product
    return bool(_TOPIC.search(title)) and not _BUSINESS.search(title)
