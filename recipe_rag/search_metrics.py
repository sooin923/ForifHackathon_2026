"""Calculate and compare Precision@5 from reviewed search results."""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from .config import DATA, write_json


def precision_at_k(review, k=5):
    if type(k) is not int or k < 1:
        raise ValueError('k must be a positive integer')
    totals = defaultdict(lambda: {'queries': 0, 'relevant': 0, 'unreviewed': 0})
    for case in review:
        for mode, hits in case['results'].items():
            total = totals[mode]
            total['queries'] += 1
            for hit in hits[:k]:
                label = hit.get('relevant')
                if type(label) is not bool:
                    total['unreviewed'] += 1
                else:
                    total['relevant'] += label
    return {mode: {**total, 'precision': None if total['unreviewed'] else
                   round(total['relevant'] / (k * total['queries']), 6)}
            for mode, total in totals.items()}


def compare(baseline, optimized, k=5):
    def cases(review):
        return [(row['query'], sorted(row['have']), row['max_minutes'], sorted(row['results'])) for row in review]
    if cases(baseline) != cases(optimized):
        raise ValueError('The baseline and optimized review cases/modes must match')
    before, after = precision_at_k(baseline, k), precision_at_k(optimized, k)
    return {mode: {'before': before[mode], 'after': after[mode],
                   'delta': None if before[mode]['precision'] is None or after[mode]['precision'] is None
                   else round(after[mode]['precision'] - before[mode]['precision'], 6)} for mode in before}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline', type=Path, default=DATA / 'review' / 'search_review_baseline.json')
    parser.add_argument('--optimized', type=Path, default=DATA / 'review' / 'search_review.json')
    args = parser.parse_args()
    baseline = json.loads(args.baseline.read_text(encoding='utf-8'))
    optimized = json.loads(args.optimized.read_text(encoding='utf-8'))
    result = compare(baseline, optimized)
    write_json(DATA / 'review' / 'search_comparison.json', result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
