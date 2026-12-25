"""
Places in Japan as an address writes them: "千葉県松戸市高塚新田563" is Matsudo.

Only text that names a prefecture is read, because Chinese and Japanese towns
share characters. japan_places.json.gz holds the towns of 5,000 people and more
by their Japanese name. Data: GeoNames (CC BY 4.0).
"""
import gzip
import json
import os
import re
from functools import lru_cache

_PATH = os.path.join(os.path.dirname(__file__), "japan_places.json.gz")
PREFECTURES = dict(zip(*[iter(
    "北海道 Hokkaido 青森県 Aomori 岩手県 Iwate 宮城県 Miyagi 秋田県 Akita 山形県 Yamagata 福島県 Fukushima 茨城県 Ibaraki 栃木県 Tochigi 群馬県 Gunma "
    "埼玉県 Saitama 千葉県 Chiba 東京都 Tokyo 神奈川県 Kanagawa 新潟県 Niigata 富山県 Toyama 石川県 Ishikawa 福井県 Fukui 山梨県 Yamanashi 長野県 Nagano "
    "岐阜県 Gifu 静岡県 Shizuoka 愛知県 Aichi 三重県 Mie 滋賀県 Shiga 京都府 Kyoto 大阪府 Osaka 兵庫県 Hyogo 奈良県 Nara 和歌山県 Wakayama 鳥取県 Tottori "
    "島根県 Shimane 岡山県 Okayama 広島県 Hiroshima 山口県 Yamaguchi 徳島県 Tokushima 香川県 Kagawa 愛媛県 Ehime 高知県 Kochi 福岡県 Fukuoka 佐賀県 Saga "
    "長崎県 Nagasaki 熊本県 Kumamoto 大分県 Oita 宮崎県 Miyazaki 鹿児島県 Kagoshima 沖縄県 Okinawa".split())] * 2))
_PREFECTURE = re.compile("|".join(PREFECTURES))


@lru_cache(maxsize=1)
def _towns():
    with gzip.open(_PATH, "rt", encoding="utf8") as file:
        return json.load(file)


@lru_cache(maxsize=1)
def _middles():
    """Prefecture -> the mean of its towns."""
    sums = {}
    for name, (lat, lon, _) in _towns().items():
        total = sums.setdefault(_PREFECTURE.match(name)[0], [0, 0, 0])
        total[0], total[1], total[2] = total[0] + lat, total[1] + lon, total[2] + 1
    return {name: (round(lat / n, 3), round(lon / n, 3)) for name, (lat, lon, n) in sums.items()}


def locate(text):
    """(English name, lat, lon, "city" or "state"), or None where no prefecture is named."""
    found = _PREFECTURE.search(text or "")
    if not found:
        return None
    prefecture = found[0]
    # "三重県多気郡多気町": a district between the prefecture and the town.
    for rest in (text[found.end():].lstrip(), re.sub(r"^\s*.{1,4}?郡", "", text[found.end():])):
        for length in range(7, 0, -1):
            town = _towns().get(prefecture + rest[:length])
            if town and rest[length:length + 1] in ("市", "区", "町", "村"):
                name = town[2] if town[2] == PREFECTURES[prefecture] else f"{town[2]}, {PREFECTURES[prefecture]}"
                return name, town[0], town[1], "city"
    if prefecture == "東京都":      # a ward without its own entry
        return "Tokyo", 35.69, 139.692, "city"
    return PREFECTURES[prefecture], *_middles()[prefecture], "state"
