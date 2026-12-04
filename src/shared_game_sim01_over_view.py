"""Frozen, aggregate-only Over-policy view of previously persisted common grades."""
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from shared_game_sim01_metrics import BOOTSTRAP_DRAWS, FRACTIONS, SEED, _pair, _rank

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / 'reports/shared-game-sim-01'
OUT = REPORT / 'focused-over-policy-v1'
PRIVATE = ROOT / 'private/shared-game-sim-01'
WEEKS = range(4, 10)
POLICIES = [('OVER_ALL', 1.)] + [(name, fraction) for fraction in FRACTIONS
    for name in ('EXISTING_CAP_THEN_OVER', 'OVER_THEN_CAP')]
BASELINES = ('W0', 'W1')
DECIDED = ('WIN', 'LOSS')


def read_json(path):
    return json.loads(path.read_bytes())


def ratio(a, b):
    return a / b if b else None


def load_rows():
    freeze = read_json(OUT / 'POLICY_FREEZE.json')
    for binding in freeze['input_bindings']:
        data = (ROOT / binding['path']).read_bytes()
        assert len(data) == binding['bytes'] and hashlib.sha256(data).hexdigest() == binding['sha256']
    result = defaultdict(dict)
    sources = [(PRIVATE / 'raw_grades.json.gz', REPORT / 'execution-v1/RAW_GRADE_PERSISTENCE.json'),
               (PRIVATE / 'follow-through-v1/B_raw_grades.json.gz', REPORT / 'follow-through-v1/B_RAW_GRADE_BINDING.json')]
    compare = ('canonical_case_key', 'outcome_version', 'actual', 'available', 'status',
               'selected_side', 'point', 'probabilities', 'week', 'game_origin_key')
    for path, receipt in sources:
        data = path.read_bytes()
        spec = read_json(receipt)
        assert hashlib.sha256(data).hexdigest() == spec.get('binding', spec)['SHA256']
        rows = json.loads(gzip.decompress(data))
        assert len(rows) == spec['rows']
        seen = set()
        for row in rows:
            cat, method, cid = row['category'], row['method'], row['case_id']
            if cat not in freeze['targets'] or method.startswith(('S-P::', 'D-P::')):
                continue
            key = cat, method
            assert (key, cid) not in seen
            seen.add((key, cid))
            other = result[key].get(cid)
            if other is not None:
                assert method in (*BASELINES, 'ALWAYS_OVER', 'ALWAYS_UNDER')
                assert all(row[c] == other[c] for c in compare)
            else:
                result[key][cid] = row
    for (cat, method), rows in result.items():
        canonical = result[cat, 'W0']
        assert rows.keys() == canonical.keys()
        assert all((row['canonical_case_key'], row['actual'], row['outcome_version']) ==
                   tuple(canonical[cid][c] for c in ('canonical_case_key', 'actual', 'outcome_version'))
                   for cid, row in rows.items())
    return result


def select(rows, name, fraction, mask=None):
    batches = defaultdict(list)
    for r in rows:
        batches[r['game_origin_key']].append(r)
    lists = {}
    for game, batch in batches.items():
        ranked = _rank([r for r in batch if mask is None or r['case_id'] in mask])
        capacity = math.floor(fraction * len(batch))
        if name == 'EXISTING_CAP_THEN_OVER':
            ranked = ranked[:capacity]
        overs = [r for r in ranked if r['selected_side'] == 'OVER']
        lists[game] = overs[:capacity]
    return lists


def settlement(rows):
    count = Counter(r['status'] for r in rows)
    w, l = count['WIN'], count['LOSS']
    return dict(selected=len(rows), wins=w, losses=l, decided=w+l, rate=ratio(w, w+l),
                unknown=sum(r['actual'] is None for r in rows), pushes=count['PUSH'], voids=count['VOID'])


def description(rows, picks):
    d = settlement(picks)
    avail = [r for r in rows if r['available']]
    sides = Counter(r['selected_side'] for r in avail)
    assert all(r['selected_side'] == 'OVER' and r['available'] for r in picks)
    assert d['decided'] + d['unknown'] + d['pushes'] + d['voids'] == d['selected']
    d.update(eligible=len(rows), available=len(avail), unavailable=len(rows)-len(avail),
             unavailable_reasons=Counter(r['unavailable_reason'] for r in rows if not r['available']),
             abstained=len(avail)-len(picks), under_excluded=sides['UNDER'],
             direction_tie_or_missing=len(avail)-sides['UNDER']-sides['OVER'],
             cap_excluded=sides['OVER']-len(picks),
             unknown_board=sum(r['actual'] is None for r in rows),
             coverage_full=ratio(len(picks),len(rows)), coverage_available=ratio(len(picks),len(avail)),
             games_board=len({r['game_id'] for r in rows}), games_selected=len({r['game_id'] for r in picks}),
             games_decided=len({r['game_id'] for r in picks if r['status'] in DECIDED}),
             unique_player_games_selected=len({r['player_game_key'] for r in picks}),
             weeks_available=sorted({r['week'] for r in avail}), weeks_selected=sorted({r['week'] for r in picks}),
             weeks_decided=sorted({r['week'] for r in picks if r['status'] in DECIDED}),
             zero_selection_weeks=sorted({r['week'] for r in rows}-{r['week'] for r in picks}),
             selected_native=sum(r['native'] is True for r in picks),
             selected_fallback=sum(r['fallback'] for r in picks),
             selected_unattributed=sum(r['native'] is None and not r['fallback'] for r in picks))
    return d


def same_cases(picks, comparator):
    refs = [comparator[r['case_id']] for r in picks]
    for a, b in zip(picks, refs):
        if b['selected_side'] == 'OVER':
            assert a['status'] == b['status']
    result = _pair(picks, refs)
    result.update(control_sides=dict(Counter(r['selected_side'] or 'UNAVAILABLE' for r in refs)),
                  control_abstained=sum(r['available'] and r['selected_side'] not in ('UNDER','OVER') for r in refs),
                  control_unavailable=sum(not r['available'] for r in refs),
                  control_by_side={side: settlement([r for r in refs if r['selected_side'] == side])
                                   for side in ('OVER', 'UNDER')})
    return result


def own_delta(a, b, cluster):
    blocks = defaultdict(lambda: [0, 0, 0, 0])
    for offset, rows in ((0, a), (2, b)):
        for r in rows:
            key = r['game_id'] if cluster == 'game' else (r['season'], r['week'])
            blocks[key][offset] += r['status'] == 'WIN'
            blocks[key][offset+1] += r['status'] in DECIDED
    output = dict(clusters=len(blocks), valid_draws=0, low=None, high=None)
    if len(blocks) < 2:
        return output
    x = np.array([blocks[k] for k in sorted(blocks)], dtype=int)
    draw = np.random.default_rng(SEED).integers(len(x),size=(BOOTSTRAP_DRAWS,len(x)))
    aw, an, bw, bn = x[draw].sum(axis=1).T
    ok = (an > 0) & (bn > 0)
    if np.any(ok):
        lo, hi = np.quantile(aw[ok]/an[ok]-bw[ok]/bn[ok], [.025,.975])
        output.update(low=float(lo),high=float(hi),valid_draws=int(ok.sum()))
    return output


def matched(a_lists, b_lists):
    a, b = [], []
    for game in sorted(a_lists):
        x, y = a_lists[game], b_lists[game]
        k = min(len(x),len(y))
        a.extend(x[:k])
        b.extend(y[:k])
    a_ids = {r['case_id'] for r in a}
    b_ids = {r['case_id'] for r in b}
    assert len(a_ids) == len(b_ids) == len(a)
    aa, bb = settlement(a), settlement(b)
    delta = aa['rate']-bb['rate'] if aa['decided'] and bb['decided'] else None
    return dict(candidate=aa,control=bb,overlap=len(a_ids & b_ids),
                unique_to_each=len(a_ids-b_ids),own_rate_delta=delta,
                game_interval=own_delta(a,b,'game'),week_sensitivity=own_delta(a,b,'week'))


def a_contribution():
    a = read_json(REPORT / 'follow-through-v1/intake/A_RESULTS_V1.json')
    entries=[]
    for r in a['records']:
        if r['category'] not in ('rec','pass_td') or r['arm'].split('__')[0] != r['category']:
            continue
        for week, values in [('ALL',r['full'])]+[(v[0],v[1:]) for v in r['weekly']]:
            d=dict(zip(a['record_fields'],values))
            wins,losses=d['over_wins'],d['over_losses']
            lo=wins+losses
            hi=min(d['selected'],lo+d['unknown_selected']+d['push'])
            known_nondec=lo==hi or d['unknown_selected']==0
            entries.append(dict(category=r['category'],method=r['arm'],week=week,policy='OVER_ALL',
                eligible=d['eligible'],available=d['available'],unavailable=d['eligible']-d['available'],
                wins=wins,losses=losses,decided=lo,rate=ratio(wins,lo),selected=lo if lo==hi else None,
                selected_range=[lo,hi],coverage_range=[ratio(lo,d['eligible']),ratio(hi,d['eligible'])],
                abstained_range=[d['available']-hi,d['available']-lo],
                selected_unknown=0 if known_nondec else None,unknown_selected_both_sides=d['unknown_selected'],
                unknown_board=d['unknown_eligible'],both_sides_selected_games=d['selected_games'],
                over_games=0 if hi==0 else None,over_fallback=None))
    return entries


def main():
    groups=load_rows()
    policies, comparisons, strata=[],[],[]
    flat=[]
    for (category,method), by_id in sorted(groups.items()):
        refsets = {m:groups[category,m] for m in BASELINES}
        for week in ['ALL',*WEEKS]:
            rows=[r for r in by_id.values() if week=='ALL' or r['week']==week]
            for name,fraction in POLICIES:
                key=dict(category=category,method=method,week=week,policy=name,capacity=fraction)
                own=select(rows,name,fraction)
                selected=[r for picks in own.values() for r in picks]
                stats=description(rows,selected)
                policies.append(dict(**key,**stats))
                flat.append({**key,**{k:v for k,v in stats.items() if not isinstance(v,(list,dict))}})
                if week=='ALL':
                    for dim in ('venue','line_classification','position'):
                        for value in sorted({r[dim] for r in rows}):
                            strata.append(dict(**key,dimension=dim,value=value,**description(
                                [r for r in rows if r[dim]==value],[r for r in selected if r[dim]==value])))
                for m, ref in refsets.items():
                    if m==method:
                        continue
                    rr=[ref[r['case_id']] for r in rows]
                    common={r['case_id'] for r in rows if r['available'] and ref[r['case_id']]['available']}
                    both=matched(own,select(rr,name,fraction))
                    pairwise=both if len(common)==len(rows) else matched(
                        select(rows,name,fraction,common),select(rr,name,fraction,common))
                    comparisons.append(dict(**key,control=m,same_cases=same_cases(selected,ref),
                            complete_system=both,common_available=len(common),common_availability=pairwise))
    a=a_contribution()
    result=dict(id='C-FOCUSED-OVER-RETAINED-v1',scope='EXPOSED_RECONSTRUCTED_STATISTICAL_SETTLEMENT',
        policies=policies, paired_and_own_lists=comparisons, strata=strata, A_owner_aggregates=a)
    raw=json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    (OUT/'COMPARISON.json.gz').write_bytes(gzip.compress(raw,mtime=0))
    with (OUT/'WEEKLY.csv').open('w') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(flat[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(flat)
    (OUT/'A_OVER_AVAILABLE.json').write_text(json.dumps(a,indent=2)+'\n')
    print(len(policies),'policy-periods;',len(comparisons),'baseline comparisons;',len(a),'A records')


if __name__ == '__main__':
    main()
