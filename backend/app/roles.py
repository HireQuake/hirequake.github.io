"""
What kind of job a title describes, and how senior it is.

Worked out when the data is served and not stored, so a better rule applies to
every posting at once. The first matching role wins; the order puts the
specific ones first ("Security Engineer" is security, not software).
"""
import re
from functools import lru_cache

ROLES = (
    # Hiring for a field is not working in it.
    ("other", r"recruit\w*|talent (acquisition|partner|sourc\w*)|sourcer|people (partner|systems|operations)"),
    ("product", r"product (manager|owner|management|lead|director)|(program|project|delivery) (manager|management|lead)|"
                r"scrum master|produktägare|projektledare|head of product|\btpm\b|продакт\w*|(менеджер|руководитель|владелец)\w* (\w+ )?(продукт|проект)\w*|координатор проект\w*"),
    ("design", r"designers?\b|product design|design (systems?|director|lead|manager)|head of design|\bux\b|user research\w*|дизайн\w*"),
    # What is built decides, not what it is for: "Data Engineer & Cloud" is data, "Mechanical Engineer - Data Centers" hardware.
    ("data", r"\bdata (engineer\w*|scien\w+|analysts?|architects?|modell?ers?)\b|\bdatabase admin\w*|\bdba\b"),
    ("hardware", r"^(?!.*\b(test|testing|quality|security|software|machine learning|reliability|data engineer\w*)\b).*\b(mechanical|electrical|electronics|electronic (?:design|hardware)|embedded|hardware|thermal|"
                 r"manufacturing|spacecraft|satellite|radar|sigint|propulsion|avionics?|physical design|ip design|asic|fpga|rf|emc|equipment)\b[\w /&-]{0,25}\bengineer"),
    ("security", r"security|säkerhet|\bs[ée]curit[ée]\b|seguran[çc]a|seguridad|sicherheit\w*|sicurezza|penetration|appsec|infosec|soc analyst|threat|cryptograph\w*|ciso|fraud engineer|безопасност\w*|кибер\w*|антифрод\w*|уязвимост\w*|\bиб\b"),
    ("ai", r"machine learning|deep learning|\bml\b|\bai\b|\bia\b|\bllms?\b|\bnlp\b|computer vision|genai|generative|"
           r"research(er)?\b|applied scientist|reinforcement learning|member of technical staff|машинн\w+ обучени\w*|нейросет\w*|\bии\b|\w*gigachat\w*"),
    ("infra", r"devops|devsecops|\bsre\b|site reliability|infrastructure|platform engineer|cloud|kubernetes|nätverk\w*|"
              r"network(ing)? (engineer|admin\w*|architect|develop\w*)|network engineering|systems? (administrator|engineer)|"
              r"sysadmin|administrators?\b|\bhigh performance computing|ing[ée]nieure? syst[èe]mes?|drifttekniker|systemadministrat\w*|reliability|data ?cent(er|re)|сопровожден\w*|инфраструктур\w*|сетев\w*|системн\w+ (администратор|инженер)\w*|доступност\w*|администратор\w*|эксплуатац\w*|мониторинг\w*"),
    ("data", r"\bdata\b|\banalytics?\b|\bbi\b|business intelligence|databas\w*|\bdados\b|\bdatos\b|\bdonnées\b|datový\w*|statistic\w*|dataanaly\w*|dataingenj\w*|данных\b|аналитик\w*"),
    ("qa", r"\bqa\b|quality (assurance|engineer\w*|analyst)|\btest(er|are|ing)?\b|sdet|testledare|тестиров\w*"),
    ("hardware", r"hardware|firmware|embedded|inbyggda|asic|fpga|silicon|electrical|mechanical|robotics?|avionics|\brf\b|"
                 r"electronics|electronic (?:design|hardware|engineer\w*)|semiconductor\w*|physical design|circuits?|mixed[- ]signal|wafer|lithograph\w*|\bemc\b|\bdsp\b|spacecraft|"
                 r"(process|equipment|controls?|industrial) (engineer\w*|development|integration)|manufacturing|propulsion|mechatronic\w*|optical|analog|\bdft\b|vlsi|aerospace|structures|radio frequency"),
    ("software", r"\w*utvecklare\b|\w*entwickler(in)?\b"),       # "fullstackutvecklare - konsult"
    ("support", r"support|helpdesk|service ?desk|it[- ]?tekniker|technician|solutions? (engineer\w*|architect\w*|consultant)|"
                r"(pre-?)?sales engineer\w*|customer engineer|implementation|consultant|konsult|field engineer|technical account|поддержк\w*|внедрен\w*|консультант\w*"),
    ("software", r"engineer\w*|develop\w*|software|full[- ]?stack|front[- ]?end|back[- ]?end|programmer|utvecklare|"
                 r"entwickl\w*|utveckl\w*|ontwikkel\w*|informatiker|programist\w*|sviluppat\w*|d[ée]velopp\w*|desarroll\w*|desenvolv\w*|programad\w*|vývojář\w*|program[aá]tor\w*|\w*utvikler\w*|\w*udvikler\w*|\w*kehittäjä\w*|\w*fejlesztő\w*|\w*yazılım\w*|разработ\w*|архитектор\w*|бэкенд\w*|фронт[еэ]нд\w*|фулл?стек\w*|тимлид\w*|\b1с\b|proqram\w*|программист\w*|розробник\w*|програміст\w*|エンジニア|개발자|软件|軟體|ingenjör|ing[ée]nieure?|ingenieur\w*|ingenier[oa]|engenheir[oa]|arkitekt|architect|android|ios\b|java\b|python|\.net|c\+\+|web"),
)
# Read first for titles in Japanese, which has no spaces for the word borders above to find.
_JAPANESE = [(name, re.compile(pattern)) for name, pattern in (
    ("software", r"(?:バックエンド|フロントエンド|サーバーサイド|フルスタック)エンジニア"),       # "【サポートDiv.】バックエンドエンジニア"
    ("security", r"セキュリティ"),
    ("design", r"デザイナ|(?<![A-Za-z])UX(?![A-Za-z])"),
    ("product", r"プロダクト(?:マネージャ|オーナー)|プロジェクト(?:マネージャ|マネジメント|リーダー)|PdM|(?<![A-Za-z])(?:PM|PL|PMO)(?![A-Za-z])|ディレクター"),
    ("infra", r"インフラ|クラウド|ネットワーク|サーバー?エンジニア|(?<![A-Za-z])SRE(?![A-Za-z])|運用保守|情報システム|情シス|社内SE"),
    ("qa", r"(?<![A-Za-z])QA(?![A-Za-z])|テスト|テスター|品質"),
    ("hardware", r"回路|組込|組み込み|機械設計|電気|電子|機構|制御|半導体|生産技術|メカ"),
    ("support", r"サポート|ヘルプデスク|サービスエンジニア|コンサル|導入|フィールドエンジニア|セールスエンジニア"),
    ("data", r"データ(?!センター)"),
    ("ai", r"機械学習|(?<![A-Za-z])(?:AI|LLM)(?![A-Za-z])|生成AI|研究"),
    ("software", r"プログラマ|開発|テックリード|アーキテクト"),
)]
_JAPANESE_LEVELS = [(name, re.compile(pattern)) for name, pattern in (
    ("intern", r"インターン"), ("junior", r"ジュニア|新卒|未経験|第二新卒"), ("lead", r"(?<!プロダクト)(?<!プロジェクト)マネージャー(?!職?なし)|責任者|部長|課長|室長|CTO|管理職"),
    ("staff", r"プリンシパル"), ("senior", r"シニア|リード|リーダー|スペシャリスト"))]
_KANA = re.compile(r"[\u3040-\u30ff]")
_COMPILED = [(name, re.compile(pattern, re.I)) for name, pattern in ROLES]
ROLE_NAMES = [name for name, _ in ROLES] + ["other"]

_LEVELS = (
    ("intern", r"\bintern(ship)?s?\b|praktik\w*|werkstudent\w*|working student|apprentice\w*|trainee|stagiaire|student\b|exjobb|стаж[её]р\w*|стажировк\w*|практикант\w*"),
    ("junior", r"\bjunior\b|\bjr\b|entry[- ]level|new grad\w*|graduate|early career|(?<!senior )(?<!sr )(?<!sr\. )\bassociate\b(?! (director|vice|vp|partner|principal|manager))|младш\w+|джун\w*"),
    ("lead", r"\bhead\b|director|\bvp\b|vice president|chief|\bcto\b|\bciso\b|engineering manager|(?<!product )(?<!program )(?<!programme )(?<!project )(?<!account )\bmanager,|"
             r"(?<!product )(?<!program )(?<!programme )(?<!project )(?<!account )\bmanager\b(?=.*\bengineering\b)|team ?lead(er)?\b|teamleit\w*|\b(senior|sr\.?) manager\b|\bmanager (it|of)\b|\b(it|data science|analytics|design|qa|security|infrastructure|development|research) manager\b|\bchef\b|руководител\w*|директор\w*|начальник\w*|тимлид\w*|\bлид\w*"),
    ("staff", r"\bstaff\b|principal|distinguished|\bfellow\b"),
    ("senior", r"\bs[eê]nior\b|\bsr\b\.?|\blead\b|erfaren|старш\w+|ведущ\w+|главн\w+"),
)
_LEVEL_RULES = [(name, re.compile(pattern, re.I)) for name, pattern in _LEVELS]
LEVEL_NAMES = [name for name, _ in _LEVELS] + ["mid"]


@lru_cache(maxsize=400000)
def classify(title):
    """(role, level). "mid" only means that the title names no level."""
    title = title or ""
    japanese = bool(_KANA.search(title))
    role = next((name for name, rule in (_JAPANESE if japanese else []) + _COMPILED if rule.search(title)), "other")
    level = next((name for name, rule in (_JAPANESE_LEVELS if japanese else []) + _LEVEL_RULES if rule.search(title)), "mid")
    return role, level
