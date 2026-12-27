"""Print top-five results from 12 test queries and save a manual review sheet."""
import argparse

from .config import DATA, write_json
from .search import get_searcher

QUERIES = [
    ("두부로 만들 수 있는 국물 요리", ["두부", "대파", "된장"], 20),
    ("계란으로 간단한 반찬", ["계란", "소금", "양파"], 15),
    ("냉장고에 남은 애호박 요리", ["애호박", "마늘", "양파"], None),
    ("닭가슴살 채소 볶음", ["닭가슴살", "양파", "파프리카"], 30),
    ("매콤한 김치찌개", ["배추김치", "돼지고기 삼겹살", "대파"], None),
    ("고기 없이 만들 수 있는 두부 요리", ["두부", "오이", "간장"], None),
    ("오븐 없이 만드는 고구마 간식", ["고구마", "우유"], 30),
    ("고등어를 활용한 요리", ["고등어", "무", "고춧가루"], None),
    ("달걀 양파 밥으로 한 끼", ["계란", "양파", "밥"], 20),
    ("스파게티면과 토마토를 활용한 요리", ["스파게티면", "토마토", "마늘"], None),
    ("", ["감자", "양파", "계란"], None),
    ("채소가 많이 들어가는 비빔밥", ["밥", "콩나물", "시금치", "당근"], None),
]

EXTRA_QUERIES = [
    ("돼지고기 없이 김치찌개", ["김치", "두부", "대파"], None),
    ("전자레인지 없이 계란 요리", ["계란", "양파"], None),
    ("양파 빼고 두부조림", ["두부", "간장"], None),
    ("토마토와 스파게티면 30분 이내", ["토마토", "스파게티면"], None),
    ("고기 없는 비빔밥", ["밥", "당근", "콩나물"], None),
]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--extra', action='store_true', help='Run independent constraint queries')
    parser.add_argument('--bm25-only', action='store_true', help='Evaluate without embedding API requests')
    parser.add_argument('--baseline', action='store_true', help='Disable intent optimization')
    args = parser.parse_args(argv)
    filename = 'search_review' + ('_extra' if args.extra else '') + ('_baseline' if args.baseline else '') + ('_bm25' if args.bm25_only else '') + '.json'
    searcher = get_searcher()
    evaluations = []
    for query, names, minutes in (EXTRA_QUERIES if args.extra else QUERIES):
        have = [searcher.foods.resolve(name) for name in names]
        if None in have:
            raise ValueError(f"Evaluation ingredient absent from food dictionary: {names}")
        print(f"\nQUERY: {query or '(ingredients only)'} | have={', '.join(names)} | max={minutes}")
        modes = (("bm25",) if args.bm25_only else ("bm25", "vector", "hybrid")) if query else ("hybrid",)
        results = {}
        for mode in modes:
            hits = searcher.search(query, have, minutes, 5, mode=mode, optimize=not args.baseline)
            rows = []
            for hit in hits:
                meta = searcher.metadata[hit["id"]]
                row = {**hit, "title": meta["title"], "cooking_time": meta["cooking_time"] if meta["cooking_time"] >= 0 else None,
                       "relevant": None}
                rows.append(row)
            results[mode] = rows
            print(f"  {mode}: " + " | ".join(f"{r['id']} {r['title']} ({r['score']:.3f})" for r in rows))
        evaluations.append({"query": query, "have": have, "have_names": names, "max_minutes": minutes, "results": results})
    write_json(DATA / "review" / filename, evaluations)
    print(f"\nMark relevant true/false in data/review/{filename} before calculating Precision@5.")


if __name__ == "__main__":
    main()
