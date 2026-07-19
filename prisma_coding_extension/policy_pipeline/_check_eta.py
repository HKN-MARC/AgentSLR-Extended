import csv, os, collections, datetime
base = r'<path-to-your-workspace>\new_work\PRISMA_output_policy'

for name, path, idcol in [
    ('table2', os.path.join(base, 'v1_primary', 'table2_ai_draft.csv'), 'policy_id'),
    ('table3', os.path.join(base, 'v1_primary', 'table3_ai_draft.csv'), 'policy_id'),
]:
    rows = list(csv.DictReader(open(path, encoding='utf-8-sig')))
    ids = collections.Counter(r[idcol] for r in rows)
    ts_by_id = {}
    for r in rows:
        ts_by_id[r[idcol]] = r.get('run_timestamp', '')
    tss = sorted(ts_by_id.values())
    first_ts = datetime.datetime.fromisoformat(tss[0])
    last_ts = datetime.datetime.fromisoformat(tss[-1])
    elapsed_min = (last_ts - first_ts).total_seconds() / 60
    n = len(ids)
    rate = elapsed_min / max(n - 1, 1)
    remaining = 120 - n
    eta_min = remaining * rate
    print(f'{name}: done={n}/120, elapsed={elapsed_min:.1f}min, rate={rate:.2f}min/policy, ETA remaining={eta_min/60:.1f}h')

print('now:', datetime.datetime.now().isoformat(timespec='seconds'))
