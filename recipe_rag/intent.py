"""Conservative Korean query constraints, separate from fridge food-ID matching."""
import json
import re
import unicodedata
from dataclasses import dataclass, field

from .prepare import normalize_name


NEGATION = r'(?:\s*(?:은|는|을|를|이|가))?\s*(?:없이|없는|빼고|제외(?:하고|한)?|빼서)'
MEAT = re.compile(r'(?:돼지고기|돼기고기|쇠고기|소고기|닭고기|닭가슴살|닭다리|닭날개|닭봉|닭살|통닭|오리고기|훈제오리|양고기|베이컨|소시지|소세지|햄(?!프)|사골|닭육수|양지육수|육류|삼겹살|목살|안심살|돈육|우육|육회|차돌박이|갈빗살)')
TOOL = re.compile(r'(오븐|전자레인지|에어프라이어|인덕션|가스레인지)' + NEGATION)
PARTICLES = r'(?:으로|에서|에게|이랑|하고|부터|까지|로|을|를|은|는|과|와|이|가|의|만|도)'
DISH_SUFFIX = r'(?:찌개|전골|국|탕|볶음|구이|조림|샐러드|찜|무침|튀김|덮밥|비빔밥|전|간식)'

# Search relevance groups only. They do not merge inventory IDs or synonyms.
FAMILIES = {
    '두부': ('두부', '연두부', '순두부', '부침두부', '찌개두부', '포두부'),
    '토마토': ('토마토', '방울토마토', '홀토마토'),
    '고구마': ('고구마', '자색고구마', '찐 고구마'),
    '밥': ('밥', '현미밥', '귀리밥', '찬밥', '쌀', '현미', '찹쌀'),
    '김치': ('김치', '배추김치', '신김치', '김치찌개용 김치', '총각김치', '열무김치', '파김치', '백김치'),
}


@dataclass
class Intent:
    required: list = field(default_factory=list)  # canonical food IDs
    excluded: list = field(default_factory=list)
    excluded_tools: set = field(default_factory=set)
    no_meat: bool = False
    dish: str = ''
    max_minutes: int | None = None
    more_vegetables: bool = False

    @property
    def active(self):
        return bool(self.required or self.excluded or self.excluded_tools or self.no_meat or self.dish or self.more_vegetables)


class IntentMatcher:
    def __init__(self, foods, pantry_ids):
        self.foods = foods
        self.pantry_ids = pantry_ids
        names = sorted((k for k in foods.lookup if k), key=lambda k: (-len(k), k))
        alternatives = '|'.join(re.escape(k) for k in names)
        self.food_pattern = re.compile(r'(?<![가-힣a-z0-9])(' + alternatives + r')(?=$|[^가-힣a-z0-9]|' + PARTICLES + r'(?=$|[^가-힣a-z0-9])|' + DISH_SUFFIX + r')')
        self.exclusion_pattern = re.compile(r'(?<![가-힣a-z0-9])(' + alternatives + r')' + NEGATION)
        self.groups = {}
        for base, names in FAMILIES.items():
            id_ = foods.resolve(base)
            if id_ is not None:
                self.groups[id_] = {v for name in names if (v := foods.resolve(name)) is not None}
        for base, terms in {'돼지고기': ('돼지고기',), '쇠고기': ('쇠고기', '소고기'),
                            '닭고기': ('닭고기', '닭가슴살', '닭다리', '닭날개', '닭봉', '통닭'),
                            '오리고기': ('오리고기', '훈제오리')}.items():
            id_ = foods.resolve(base)
            if id_ is not None:
                self.groups[id_] = {i for i, name in foods.names.items() if any(t in name for t in terms)}
        self.aliases = {}
        for name, id_ in foods.lookup.items():
            self.aliases.setdefault(id_, set()).add(name)

    def parse(self, query):
        q = unicodedata.normalize('NFKC', query).casefold()
        intent = Intent()
        # Specific meat exclusions are not equivalent to excluding all meat.
        intent.no_meat = bool(re.search(r'(?<![가-힣])(?:고기|육류)' + NEGATION, q))
        intent.excluded_tools = {m.group(1) for m in TOOL.finditer(q)}
        for match in self.exclusion_pattern.finditer(q):
            id_ = self.foods.lookup[match.group(1)]
            if id_ not in intent.excluded:
                intent.excluded.append(id_)
        positive = TOOL.sub(' ', q)
        positive = re.sub(r'(?<![가-힣])(?:고기|육류)' + NEGATION, ' ', positive)
        positive = self.exclusion_pattern.sub(' ', positive)
        for match in self.food_pattern.finditer(positive):
            id_ = self.foods.lookup[match.group(1)]
            if id_ not in self.pantry_ids and id_ not in intent.excluded and id_ not in intent.required:
                intent.required.append(id_)
        if '비빔밥' in positive:
            intent.dish = 'bibimbap'
        elif '찌개' in positive:
            intent.dish = 'stew'
        elif '국물' in positive or re.search(r'국\s*요리|국\s*만들|국$|탕$|전골', positive):
            intent.dish = 'soup'
        elif '볶음' in positive or '볶아' in positive:
            intent.dish = 'stirfry'
        elif '조림' in positive:
            intent.dish = 'braise'
        elif '간식' in positive or '후식' in positive:
            intent.dish = 'snack'
        elif '반찬' in positive:
            intent.dish = 'side'
        elif '한 끼' in positive or '한끼' in positive:
            intent.dish = 'meal'
        intent.more_vegetables = bool(re.search(r'채소(?:가|를)?\s*많이|야채(?:가|를)?\s*많이', q))
        time = re.search(r'(\d+)\s*분\s*(이내|이하|미만|안에|내로|안으로)', q)
        if time:
            intent.max_minutes = max(0, int(time.group(1)) - (time.group(2) == '미만'))
        return intent

    def profile(self, metadata, document):
        lines = {}
        for line in (document or '').splitlines():
            key, sep, value = line.partition(':')
            if sep:
                lines[key.strip()] = value.strip()
        food_ids = set(json.loads(metadata['food_ids']))
        ingredients = [self.foods.names[i] for i in food_ids if i in self.foods.names]
        ingredients.extend(lines.get('주요 재료', '').split(','))
        names = [normalize_name(part) for n in ingredients if n.strip() for part in (n, n.rsplit(':', 1)[-1])]
        title = normalize_name(metadata['title'])
        category = lines.get('음식 유형', '')
        method = lines.get('조리법', '')
        text = normalize_name(document or '')
        tools = {tool for tool in ('오븐', '전자레인지', '에어프라이어', '인덕션', '가스레인지') if tool in text}
        if '전자렌지' in text or '전자랜지' in text:
            tools.add('전자레인지')
        # A baking instruction can omit the literal word oven (e.g., proof, pan and bake).
        if ('팬닝' in text or ('예열' in text and any(w in category for w in ('빵', '과자')))) and re.search(r'\d{2,3}(?:℃|°c|도)[^\n]{0,60}굽', text):
            tools.add('오븐')
        return {'ids': food_ids, 'names': names, 'title': title, 'category': category,
                'method': method, 'document': text, 'tools': tools,
                'has_meat': bool(MEAT.search(text)) or any(n in ('닭', '오리', '고기', '육류') or MEAT.search(n) for n in names)}

    def _group(self, id_):
        return self.groups.get(id_, {id_})

    def has_food(self, profile, id_):
        group = self._group(id_)
        if profile['ids'].intersection(group):
            return True
        # Exact canonical/alias ingredient names only, not title substring guesses.
        return any(n in self.aliases.get(i, set()) for i in group for n in profile['names'])

    def contains_excluded_food(self, profile, id_):
        if self.has_food(profile, id_):
            return True
        # Exclusions also inspect unmapped raw ingredients and cooking instructions.
        # Do not substring-match single-character aliases (e.g. 파 in 파스타).
        return any(alias in profile['document'] for i in self._group(id_)
                   for alias in self.aliases.get(i, ()) if len(alias) >= 2)

    def dish_match(self, profile, dish):
        t, c, m = profile['title'], profile['category'], profile['method']
        if dish == 'bibimbap':
            return '비빔밥' in t
        if dish == 'stew':
            return '찌개' in t or c.strip() == '찌개'
        if dish == 'soup':
            return any(w in c for w in ('국', '찌개', '전골', '스튜')) or t.endswith(('국', '탕', '찌개', '전골', '스프', '수프', '스튜'))
        if dish == 'stirfry':
            if any(w in t for w in ('샐러드', '채소쌈', '샌드위치', '롤')) and '볶음' not in t:
                return False
            return '볶음' in c or '볶음' in t or '볶기' in m
        if dish == 'braise':
            return '조림' in t or '조림' in c or '조리기' in m
        if dish == 'snack':
            return any(w in c for w in ('후식', '빵/과자', '떡/한과')) or any(w in t for w in ('맛탕', '빠스', '경단', '고구마란', '쿠키', '푸딩', '과자', '칩', '빵', '케이크', '간식', '떡'))
        if dish == 'side':
            return any(w in c for w in ('반찬', '볶음', '조림', '구이', '나물', '튀김', '찜'))
        if dish == 'meal':
            return '밥' in c or '일품' in c or '밥' in t or '죽' in t
        return True

    def allows(self, profile, intent):
        if intent.no_meat and profile['has_meat']:
            return False
        if any(self.contains_excluded_food(profile, i) for i in intent.excluded):
            return False
        if profile['tools'].intersection(intent.excluded_tools):
            return False
        if any(not self.has_food(profile, i) for i in intent.required):
            return False
        # These are explicit dish types, not broad preference words such as "simple".
        if intent.dish in {'bibimbap', 'stew', 'soup', 'stirfry', 'braise', 'snack'} and not self.dish_match(profile, intent.dish):
            return False
        return True

    def score(self, profile, intent):
        parts = []
        for id_ in intent.required:
            # Prioritize the specified ingredient as a dish focus rather than mere presence.
            title_match = any(alias in profile['title'] for i in self._group(id_) for alias in self.aliases.get(i, ()) if len(alias) >= 2)
            parts.append(1.0 if title_match else 0.5)
        if intent.dish:
            parts.append(1.0 if self.dish_match(profile, intent.dish) else 0.0)
        if intent.more_vegetables:
            veg = re.compile(r'채소|상추|오이|당근|양파|호박|새싹|무순|쑥갓|고사리|도라지|콩나물|시금치|버섯|피망|파프리카|깻잎|부추|양배추|배추|브로콜리|무나물')
            parts.append(min(1.0, len({n for n in profile['names'] if veg.search(n)}) / 5))
        return sum(parts) / len(parts) if parts else 0.5
