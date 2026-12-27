"""Convert remaining public recipes to schedule_steps using OpenAI; resumable, no embeddings."""
import argparse
import json
import os
import random
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed

from .config import DATA, load_env, read_jsonl, write_json, write_jsonl
from .schedule import steps_hash, validate_schedule
from .schedule_service import (
    RULES, DEFAULT_MODEL, RESPONSE_SCHEMA, FatalApiError, build_prompt,
    convert_one, digest, recipe_input, request_json, validate_update,
)

DEMO_FILE = DATA / 'schedule_steps_demo.jsonl'
OUTPUT = DATA / 'schedule_steps_all.jsonl'
CHECKPOINT = DATA / 'review' / 'schedule_checkpoint'
REPORT = DATA / 'review' / 'schedule_conversion_report.json'


def load_inputs():
    recipes = read_jsonl(DATA / 'recipes.jsonl')
    demo = read_jsonl(DEMO_FILE)
    ids = {r['id'] for r in recipes}
    demo_ids = {r['id'] for r in demo}
    if len(ids) != len(recipes) or len(demo) != 5 or len(demo_ids) != 5 or not demo_ids <= ids:
        raise ValueError('Unexpected duplicate IDs or missing approved demo recipes')
    by_id = {r['id']: r for r in recipes}
    for d in demo:
        validate_update(by_id[d['id']], d)
        if by_id[d['id']]['schedule_steps'] not in ([], d['schedule_steps']):
            raise ValueError(f"Approved demo {d['id']} differs; refusing to overwrite")
    return recipes, demo


def load_saved(recipes, demo, rules_hash):
    by_id = {r['id']: r for r in recipes}
    demo_ids = {d['id'] for d in demo}
    results = {}
    # Exported, human-editable records have priority over local checkpoints.
    records = read_jsonl(OUTPUT) if OUTPUT.exists() else []
    for record in records:
        if record['id'] in results:
            raise ValueError(f"Duplicate exported ID {record['id']}")
        if record['id'] in demo_ids or record['id'] not in by_id:
            raise ValueError(f"Unexpected exported ID {record['id']}")
        validate_update(by_id[record['id']], record)
        if record['rules_sha256'] != rules_hash:
            raise ValueError('The rule file changed; review saved results before reusing them')
        results[record['id']] = record
    for recipe in recipes:
        id_ = recipe['id']
        if id_ in demo_ids or id_ in results:
            continue
        # Only known IDs are used as filenames; make no path from the LLM response.
        if not id_.replace('_', '').isalnum():
            raise ValueError(f'Invalid recipe ID: {id_}')
        path = CHECKPOINT / rules_hash / (id_ + '.json')
        if path.exists():
            record = json.loads(path.read_text(encoding='utf-8'))
            validate_update(recipe, record)
            if record['rules_sha256'] != rules_hash:
                raise ValueError(f'{id_}: saved result uses different conversion rules')
            results[id_] = record
    return results


def merge_results(recipes, demo, results, failures):
    by_id = {r['id']: r for r in recipes}
    # Check every entry before modifying any recipe, including the approved five.
    reports = []
    for update in [*demo, *results.values()]:
        recipe = by_id[update['id']]
        report = validate_update(recipe, update)
        reports.append({'id': recipe['id'], 'title': recipe['title'], **report,
                        'review_notes': update['review_notes']})
    for update in [*demo, *results.values()]:
        by_id[update['id']]['schedule_steps'] = update['schedule_steps']
    if results:
        write_jsonl(OUTPUT, [results[r['id']] for r in recipes if r['id'] in results])
    write_jsonl(DATA / 'recipes.jsonl', recipes)
    write_json(DATA / 'demo_recipes.json', [{k: by_id[d['id']][k] for k in ('id', 'title', 'steps', 'schedule_steps')} for d in demo])
    pending = [r['id'] for r in recipes if r['id'] not in results and r['id'] not in {d['id'] for d in demo}]
    # An interrupted retry must not erase earlier failures for unprocessed recipes.
    previous_failures = {}
    if REPORT.exists():
        try:
            old = json.loads(REPORT.read_text(encoding='utf-8')).get('failed', {})
            previous_failures = {id_: old[id_] for id_ in pending if id_ in old}
        except (ValueError, OSError, TypeError, AttributeError):
            pass
    usage = {k: sum(u.get('usage', {}).get(k, 0) for u in results.values()) for k in ('input_tokens', 'output_tokens', 'total_tokens')}
    summary = {'total_recipes': len(recipes), 'approved_demo': len(demo), 'newly_processed': len(results),
               'pending_count': len(pending), 'schedule_ready': sum(r['has_schedule'] for r in reports),
               'steps': sum(r['step_count'] for r in reports), 'usage_successful_records': usage,
               'failed': {**previous_failures, **failures}, 'pending_ids': pending, 'recipes': reports}
    write_json(REPORT, summary)
    sample_ids = sorted(results)
    sample_ids = random.Random(42).sample(sample_ids, min(30, len(sample_ids)))
    report_by_id = {r['id']: r for r in reports}
    write_json(DATA / 'review' / 'schedule_review_30.json', [
        {'id': id_, 'title': by_id[id_]['title'], 'steps': by_id[id_]['steps'],
         'schedule_steps': results[id_]['schedule_steps'], 'source_order_nos': results[id_]['source_order_nos'],
         'validation': report_by_id[id_], 'human_review': 'pending'} for id_ in sample_ids])
    print(f"Processed {len(results)}/{len(recipes)-len(demo)} remaining recipes; "
          f"pending={len(pending)}; schedule_ready={summary['schedule_ready']}; steps={summary['steps']}", flush=True)
    return summary


def main(argv=None):
    load_env()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default=os.getenv('OPENAI_SCHEDULE_MODEL', DEFAULT_MODEL))
    parser.add_argument('--reasoning-effort', choices=('none', 'low', 'medium', 'high', 'omit'), default='low')
    parser.add_argument('--workers', type=int, default=6)
    parser.add_argument('--limit', type=int, help='Maximum newly processed recipes this run')
    parser.add_argument('--merge-only', action='store_true', help='Reapply saved validated records; no API requests')
    args = parser.parse_args(argv)
    if not 1 <= args.workers <= 16 or (args.limit is not None and args.limit < 1):
        parser.error('--workers must be 1..16 and --limit must be positive')
    recipes, demo = load_inputs()
    rules = RULES.read_text(encoding='utf-8')
    rules_hash = digest(rules)
    results = load_saved(recipes, demo, rules_hash)
    if args.merge_only:
        merge_results(recipes, demo, results, {})
        return 0
    demo_ids = {d['id'] for d in demo}
    pending = [r for r in recipes if r['id'] not in demo_ids and r['id'] not in results]
    if args.limit is not None:
        pending = pending[:args.limit]
    print(f'{len(results)} cached conversions; {len(pending)} selected; model={args.model}; workers={args.workers}', flush=True)
    prompt = build_prompt(rules, recipes, demo)
    failures = {}

    def process(recipe):
        return convert_one(recipe, args.model, args.reasoning_effort, prompt, rules_hash)

    def save(update):
        write_json(CHECKPOINT / rules_hash / (update['id'] + '.json'), update)
        results[update['id']] = update
        print(f"[{len(results)}/{len(recipes)-len(demo)}] {update['id']} {len(update['schedule_steps'])} steps", flush=True)

    fatal = None
    try:
        # A single first live request verifies access before any concurrent spending.
        if pending:
            first = pending.pop(0)
            try:
                save(process(first))
            except FatalApiError:
                raise
            except Exception as exc:
                failures[first['id']] = str(exc)
                print(f"Failed {first['id']}: {exc}", file=sys.stderr, flush=True)
        # Only one bounded wave of calls is in flight. Each success is immediately saved.
        with ThreadPoolExecutor(max_workers=args.workers) as executor:
            for offset in range(0, len(pending), args.workers):
                futures = {executor.submit(process, r): r for r in pending[offset:offset+args.workers]}
                for future in as_completed(futures):
                    recipe = futures[future]
                    try:
                        save(future.result())
                    except FatalApiError as exc:
                        failures[recipe['id']] = str(exc)
                        fatal = str(exc)
                    except Exception as exc:
                        failures[recipe['id']] = str(exc)
                        print(f"Failed {recipe['id']}: {exc}", file=sys.stderr, flush=True)
                if fatal:
                    break
    except FatalApiError as exc:
        fatal = str(exc)
    except KeyboardInterrupt:
        fatal = 'Interrupted; saved conversions can be resumed.'
    if fatal:
        print(f'Stopped: {fatal}', file=sys.stderr, flush=True)
        failures['_run'] = fatal
    merge_results(recipes, demo, results, failures)
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
