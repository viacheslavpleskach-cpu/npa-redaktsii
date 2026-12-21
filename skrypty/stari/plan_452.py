"""Лише офлайн. Працювати зі знімком 4.5.2 або 4.5.3 без --spysok. Стан архіву не змінюється."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # skrypty/stari → skrypty
try:
    import sync_api_v4_1 as S
finally:
    sys.path.pop(0)


def plan(root):
    path = root / "dani" / S.MAIBUTNI_FILE
    result = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise ValueError("Очікується об'єкт стану")
    adopted = {}
    for row in S._rows_for(root, None):
        n = row["nreg"].strip()
        old = result.get(n)
        if not old or not isinstance(old, str):
            continue
        card = S._load_old_card(root, n) or {}
        if (card.get("api") or {}).get("doc_update_modified") != old:
            continue
        report = S.audit_act(root, row, include_conditional=True)
        entries = {e.get("ed"): e for e in card.get("redaktsii", [])}
        today = S.dt.date.today().strftime("%Y%m%d")
        items = [it for it in report["items"] if S._maibutnia(it["ed"], today)]
        expected = sorted(it["ed"] for it in items)
        checked = []
        kept = []
        for it in items:
            ed = it["ed"]
            entry = entries.get(ed, {})
            if it["state"] == "legacy_unverified" and entry.get("api_text_issue"):
                kept.append(ed)
            if (it["state"] == "verified" and entry.get("text_status") == "verified"
                    and entry.get("sha256") and not entry.get("api_text_issue")):
                checked.append(ed)
        if expected:
            adopted[n] = sorted(checked)
            result[n] = dict(modified=old, expected=expected, checked=sorted(checked),
                             kept=sorted(kept), deferred=[], complete=sorted(checked) == expected)
    return result, adopted


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--export-verified-452", "--export-verified-legacy", type=Path,
                        help="Окремий новий файл лише для підтвердженого знімка 4.5.2 або 4.5.3 без --spysok")
    args = parser.parse_args()
    try:
        data, inherited = plan(args.snapshot)
    except (OSError, ValueError, S.SyncError) as exc:
        parser.error(f"План не створено. Перевірте знімок і dani/maibutni.json. {exc}")
    print(json.dumps(inherited, ensure_ascii=False, indent=2))
    print("Можна успадкувати за умови підтвердженого походження:", sum(map(len, inherited.values())))
    if args.export_verified_452:
        if args.export_verified_452.resolve().is_relative_to(args.snapshot.resolve()):
            parser.error("Вихідний файл має бути поза знімком")
        try:
            with args.export_verified_452.open("x", encoding="utf-8") as fp:
                json.dump(data, fp, ensure_ascii=False, sort_keys=True, indent=0)
                fp.write("\n")
        except OSError as exc:
            parser.error(f"Експорт не завершено. {exc}")
