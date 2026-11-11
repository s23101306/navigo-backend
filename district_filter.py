"""Strict Kaohsiung administrative district matching for Navigo.

IMPORTANT: A district/landmark origin used for distance ranking is NOT a
district membership filter. Filtering must be explicitly requested.
The official Chinese address is the source of membership; TGOS points are not.
"""
import re
import unicodedata

# 38 Kaohsiung administrative districts (official Chinese names).
DISTRICT_EN = {
    "鹽埕區": "Yancheng", "鼓山區": "Gushan", "左營區": "Zuoying",
    "楠梓區": "Nanzi", "三民區": "Sanmin", "新興區": "Xinxing",
    "前金區": "Qianjin", "苓雅區": "Lingya", "前鎮區": "Qianzhen",
    "旗津區": "Qijin", "小港區": "Xiaogang", "鳳山區": "Fengshan",
    "林園區": "Linyuan", "大寮區": "Daliao", "大樹區": "Dashu",
    "大社區": "Dashe", "仁武區": "Renwu", "鳥松區": "Niaosong",
    "岡山區": "Gangshan", "橋頭區": "Qiaotou", "燕巢區": "Yanchao",
    "田寮區": "Tianliao", "阿蓮區": "Alian", "路竹區": "Luzhu",
    "湖內區": "Hunei", "茄萣區": "Qieding", "永安區": "Yongan",
    "彌陀區": "Mituo", "梓官區": "Ziguan", "旗山區": "Qishan",
    "美濃區": "Meinong", "六龜區": "Liugui", "甲仙區": "Jiaxian",
    "杉林區": "Shanlin", "內門區": "Neimen", "茂林區": "Maolin",
    "桃源區": "Taoyuan", "那瑪夏區": "Namasia",
}
if len(DISTRICT_EN) != 38:
    raise ValueError("Kaohsiung district list is incomplete")


def _key(text):
    text = unicodedata.normalize("NFKC", str(text)).strip().casefold()
    text = re.sub(r"[\s_\-.,]+", "", text)
    if text.endswith("district"):
        text = text[:-8]
    return text


ALIASES = {_key(zh): zh for zh in DISTRICT_EN}
ALIASES.update({_key(en): zh for zh, en in DISTRICT_EN.items()})
ALIASES.update({
    "nanzih": "楠梓區", "tsoying": "左營區", "ciaotou": "橋頭區",
    "siaogang": "小港區", "cianjin": "前金區", "cianjhen": "前鎮區",
    "cijin": "旗津區", "sihjhou": "旗津區", "chishan": "旗山區",
    "taoyuan": "桃源區", "namasiya": "那瑪夏區",
})


def normalize_district(value):
    """Return Chinese district name, None for no filter, or raise ValueError."""
    if value is None or not str(value).strip():
        return None
    key = _key(value)
    district = ALIASES.get(key)
    if district is None:
        raise ValueError("Unrecognized Kaohsiung district. Pass e.g. 楠梓區 or Nanzi District.")
    return district


def registered_district(facility):
    """Read district from official registered address; fail closed if unknown."""
    address = unicodedata.normalize(
        "NFKC", str(facility.get("official_address_zh") or "")
    ).replace(" ", "").replace("臺", "台")
    # Addresses may include postal codes or village names after the district.
    match = re.search(r"高雄市([\u4e00-\u9fff]{2,4}區)", address)
    if match and match.group(1) in DISTRICT_EN:
        return match.group(1)
    # Some source rows omit the city prefix. Only accept district at the start.
    address = re.sub(r"^\d{3,6}", "", address)
    return next((d for d in DISTRICT_EN if address.startswith(d)), None)
