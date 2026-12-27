"""Fetch official API pages, retain exact response bytes and resume completed pages."""
import argparse
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from .config import RAW, DIMENSIONS, MODEL, load_env, required, write_json

SERVICES = {
    "mfds": "COOKRCP01",
    "mafra_basic": "Grid_20150827000000000226_1",
    "mafra_ingredients": "Grid_20150827000000000227_1",
    "mafra_steps": "Grid_20150827000000000228_1",
}
IDENTIFIERS = {
    "mfds": ("RCP_SEQ", "RCP_NM"),
    "mafra_basic": ("RECIPE_ID", "RECIPE_NM_KO"),
    "mafra_ingredients": ("RECIPE_ID", "IRDNT_SN", "IRDNT_NM"),
    "mafra_steps": ("RECIPE_ID", "COOKING_NO"),
}


class ApiError(RuntimeError):
    pass


def page_url(service, start, end):
    load_env()
    if service == "mfds":
        base = os.getenv("MFDS_BASE_URL", "https://openapi.foodsafetykorea.go.kr/api")
        key = urllib.parse.quote(required("MFDS_API_KEY"), safe="")
        return f"{base.rstrip('/')}/{key}/{SERVICES[service]}/json/{start}/{end}"
    base = os.getenv("MAFRA_BASE_URL", "http://211.237.50.150:7080/openapi")
    key = urllib.parse.quote(required("MAFRA_API_KEY"), safe="")
    return f"{base.rstrip('/')}/{key}/json/{SERVICES[service]}/{start}/{end}"


def request_bytes(url, data=None, headers=None, attempts=3):
    # Never log the URL or exception text: public API keys are in the URL path.
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, data=data, headers=headers or {"Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as response:
                return response.read()
        except urllib.error.HTTPError as e:
            error = f"HTTP {e.code}"
            if e.code < 500 and e.code != 429:
                raise ApiError(error) from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            error = f"{type(e).__name__} ({type(getattr(e, 'reason', e)).__name__})"
            if isinstance(getattr(e, "reason", None), PermissionError):
                raise ApiError(error) from None
        if attempt + 1 < attempts:
            time.sleep(2 ** attempt)
    raise ApiError(error)


def parse_page(service, payload):
    try:
        result = json.loads(payload)
    except (json.JSONDecodeError, UnicodeError):
        raise ApiError(f"{service}: response is not valid JSON") from None
    body = result.get(SERVICES[service]) if isinstance(result, dict) else None
    if body is None:
        body = result
    # Some MAFRA JSON exports wrap metadata and row lists in a list.
    if isinstance(body, list):
        parts = [part for part in body if isinstance(part, dict)]
        body = {k: v for part in parts for k, v in part.items()}
    if not isinstance(body, dict):
        raise ApiError(f"{service}: unexpected response structure")
    outer = result if isinstance(result, dict) else {}
    status = body.get("RESULT") or body.get("result") or outer.get("RESULT") or outer.get("result") or {}
    code = status.get("CODE") or status.get("code") if isinstance(status, dict) else None
    if code == "INFO-200":
        return [], 0
    if code is not None and code != "INFO-000":
        raise ApiError(f"{service}: {code}")
    rows = body.get("row", [])
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ApiError(f"{service}: invalid row list")
    total = body.get("total_count", body.get("totalCnt"))
    try:
        total = int(total) if total is not None else None
    except (ValueError, TypeError):
        total = None
    if code is None and not rows and total is None:
        raise ApiError(f"{service}: unrecognized response (no rows or result code)")
    return rows, total


def fetch_page(service, start, end, folder, refresh=False):
    path = folder / f"{start:06d}_{end:06d}.json"
    if path.exists() and not refresh:
        payload = path.read_bytes()
    else:
        payload = request_bytes(page_url(service, start, end))
        parse_page(service, payload)
        folder.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".tmp")
        temp.write_bytes(payload)
        temp.replace(path)
    rows, total = parse_page(service, payload)
    return rows, total, path


def collect(service, batch=1000, refresh=False):
    folder = RAW / service
    manifest = folder / "manifest.json"
    folder.mkdir(parents=True, exist_ok=True)
    manifest.unlink(missing_ok=True)
    count, start, expected_total = 0, 1, None
    pages, seen = [], set()
    while True:
        end = start + batch - 1
        rows, total, path = fetch_page(service, start, end, folder, refresh)
        if start == 1 and not rows:
            raise ApiError(f"{service}: first page returned no data")
        if start == 1 and total is not None and (service == "mfds" or total > len(rows)):
            expected_total = total
        if len(rows) > batch:
            raise ApiError(f"{service}: oversized page")
        fingerprint = tuple(json.dumps(row, sort_keys=True, ensure_ascii=False) for row in rows)
        if rows and fingerprint in seen:
            raise ApiError(f"{service}: repeated page; pagination failed")
        seen.add(fingerprint)
        if rows:
            pages.append(path.name)
        count += len(rows)
        print(f"{service}: {start}-{end}: {len(rows)} rows (cumulative {count}, reported {total})", flush=True)
        # MFDS contains a documented total_count; MAFRA may report page-size totals.
        if expected_total is not None and count >= expected_total:
            if count != expected_total:
                raise ApiError(f"{service}: collected {count} but expected {expected_total}")
            break
        if len(rows) < batch:
            if expected_total is not None and count != expected_total:
                raise ApiError(f"{service}: incomplete dataset, {count}/{expected_total}")
            break
        start += batch
    write_json(manifest, {"service": service, "row_count": count, "reported_total": expected_total, "pages": pages})
    return count


def read_collected(service):
    folder = RAW / service
    path = folder / "manifest.json"
    if not path.exists():
        raise ApiError(f"{service}: no completed collection manifest")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for page in manifest["pages"]:
        rows.extend(parse_page(service, (folder / page).read_bytes())[0])
    if len(rows) != manifest["row_count"]:
        raise ApiError(f"{service}: raw manifest count mismatch")
    return rows


def check(service):
    rows, total, _ = fetch_page(service, 1, 5, RAW / "check" / service, refresh=True)
    if not rows:
        raise ApiError(f"{service}: no rows returned")
    if any(any(field not in row for field in IDENTIFIERS[service]) for row in rows):
        raise ApiError(f"{service}: expected identifier fields are missing")
    print(f"{service}: OK ({len(rows)} sample rows; reported count {total}); fields: {', '.join(rows[0])}", flush=True)


def check_openai():
    body = json.dumps({"model": MODEL, "input": "두부 된장국", "dimensions": DIMENSIONS}).encode()
    raw = request_bytes("https://api.openai.com/v1/embeddings", data=body,
                        headers={"Authorization": "Bearer " + required("OPENAI_API_KEY"), "Content-Type": "application/json"})
    size = len(json.loads(raw)["data"][0]["embedding"])
    if size != DIMENSIONS:
        raise ApiError(f"OpenAI unexpected dimension {size}")
    print(f"OpenAI: OK ({MODEL}, {size} dimensions)", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", choices=["mfds", "mafra", "all"], default="mfds")
    parser.add_argument("--batch", type=int, default=1000)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--check", action="store_true", help="Verify selected public APIs and OpenAI with sample requests")
    args = parser.parse_args()
    if not 1 <= args.batch <= 1000:
        parser.error("--batch must be 1..1000")
    services = [s for s in SERVICES if args.source == "all" or s.startswith(args.source)]
    if args.check:
        with ThreadPoolExecutor() as pool:
            jobs = {s: pool.submit(check, s) for s in services}
            jobs["OpenAI"] = pool.submit(check_openai)
            failed = False
            for name, job in jobs.items():
                try:
                    job.result()
                except Exception as e:
                    print(f"{name}: FAILED ({e if isinstance(e, ApiError) else type(e).__name__})")
                    failed = True
        raise SystemExit(int(failed))
    for service in services:
        try:
            collect(service, args.batch, args.refresh)
        except ApiError as e:
            raise SystemExit(f"Collection failed: {e}") from None


if __name__ == "__main__":
    main()
