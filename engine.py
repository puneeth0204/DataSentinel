"""Compare a batch with a trusted reference and record aggregate scan history."""
import sqlite3
from contextlib import closing
from statistics import median
from common import read_csv, local_ai, number

TITLE = 'DataSentinel'
PORT = 8765
HISTORY = 'scans.sqlite3'


def history(path, total, flagged, issues):
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS scans
                   (id INTEGER PRIMARY KEY, utc DEFAULT CURRENT_TIMESTAMP, records, flagged, issues)""")
        db.execute('INSERT INTO scans(records,flagged,issues) VALUES(?,?,?)',
                   (total, flagged, issues))
        return db.execute('SELECT id,utc,records,flagged,issues FROM scans ORDER BY id DESC LIMIT 5').fetchall()


def run(payload, path=None):
    names, rows = read_csv(payload['csv'])
    base, reference = read_csv(payload['baseline'])
    findings, flagged, alerts = [], set(), []
    counts = {}

    def flag(kind, field, ids, action):
        ids = list(ids)
        if not ids:
            return
        flagged.update(ids)
        counts[kind] = counts.get(kind, 0) + len(ids)
        findings.append([kind, field, len(ids), ', '.join(map(str, ids[:6])), action])

    for field in base:
        if field not in names:
            alerts.append('Missing column — ' + field)
    for field in names:
        if field not in base:
            alerts.append('New column — ' + field)
    seen = set()
    duplicates = []
    for i, row in enumerate(rows, 1):
        if tuple(row) in seen:
            duplicates.append(i)
        seen.add(tuple(row))
    flag('Duplicate', 'Entire row', duplicates, 'Check ingestion retries before deduplicating.')
    for j, field in enumerate(names):
        flag('Blank', field, (i for i, r in enumerate(rows, 1) if not r[j]),
             'Check upstream null handling. Confirm defaults with the owner.')
        if field not in base or field.lower().endswith(('id', 'code')):
            continue
        k = base.index(field)
        values = [number(r[k]) for r in reference if r[k]]
        if not values or None in values:
            continue
        actual = [(i, number(r[j])) for i, r in enumerate(rows, 1) if r[j]]
        flag('Type mismatch', field, (i for i, v in actual if v is None),
             'Check number formats and source schema.')
        valid = [(i, v) for i, v in actual if v is not None]
        if len(values) < 5 or not valid:
            continue
        center = median(values)
        mad = median(abs(v-center) for v in values)
        if mad == 0:
            alerts.append(f'{field} has zero baseline MAD. Statistical checks skipped.')
            continue
        flag('Outlier', field, (i for i, v in valid if abs(v-center)*0.67449 > 3.5*mad),
             'Verify magnitude, units and unusual transactions.')
        current = median(v for i, v in valid)
        if len(valid) >= 5 and abs(current-center) > 2*mad:
            alerts.append(f'Median drift in {field} from {center:g} to {current:g}. Check population and units.')

    summary = f'{len(flagged)} of {len(rows)} records triggered checks. '
    summary += ('Review ' + max(counts, key=counts.get).lower() + ' findings first.' if counts
                else 'No row-level issues detected.')
    mode = 'Rules + robust statistics'
    if payload.get('ai'):
        try:
            answer = local_ai('Return JSON with one string field advice. Suggest a possible cause and a check. '
                              'Do not claim certainty.', dict(counts=counts, alerts=alerts))
            if not answer or not isinstance(answer.get('advice'), str):
                raise ValueError
            summary += ' Model suggestion · ' + answer['advice'][:700]
            mode += ' + local LLM'
        except (OSError, ValueError, KeyError, TypeError):
            mode += ' · model unavailable, using rules'
    recent = history(path or HISTORY, len(rows), len(flagged), sum(counts.values()))
    return dict(metrics=[['Records', len(rows)], ['Flagged rows', len(flagged)],
                         ['Issue instances', sum(counts.values())], ['Alerts', len(alerts)]],
                summary=summary, mode=mode, alerts=alerts, chart=list(counts.items()),
                heading='Issue instances by check', columns=['Check','Field','Count','Record IDs (first 6)','Next step'],
                rows=findings, detail='Recent scans · all datasets',
                extra=['Run','UTC','Records','Flagged','Issues'], more=recent)
