from bisect import bisect_left,bisect_right
from collections import defaultdict
from common import *
from selection import top

def sigmoid(x):
    return 1/(1+math.exp(-x))

def decile_fit(xs,ys):
    def slope(d):
        return d+sum(sigmoid(x+d)-y for x,y in zip(xs,ys))
    lo,hi=-3.,3.
    if slope(lo)>=0: return lo
    if slope(hi)<=0: return hi
    for _ in range(40):
        mid=(lo+hi)/2
        if slope(mid)>0: hi=mid
        else: lo=mid
    return (hi+lo)/2

def bank_key(r,s):
    return '|'.join((r['k'],r['source'],s))

def cents(v):
    # Archived adjusted points have two decimal places. Use integer arithmetic
    # at half-up boundaries to reproduce the specified mathematical rounding.
    return int(round(100*v))

def tail(r,s,banks):
    bank=banks[bank_key(r,s)]
    if len(bank['e_cents'])<30 or bank['games']<5: return None
    line=r['line']; m=cents(r['points'][s])
    # For a positive half point, clamping count support to zero leaves this tail invariant.
    assert line>=.5 and line%1==.5
    threshold=100*(math.floor(line)+1)-50-m
    n=len(bank['e_cents']); k=n-bisect_left(bank['e_cents'],threshold)
    return k,n

def direct_bin(r):
    return bisect_right((-1,-.35,.35,1),(r['points']['1']-r['line'])/1.2)

def forecast():
    fx=read(OUT/'fixture.json.gz')
    points=[r for r in bound('points.json.gz') if common(r)]
    assert len(points)==10517 and len({key(r) for r in points})==len(points)
    # The upstream archive contains several periods. Only this explicitly
    # restricted view exposes an actual to bank construction or calibration.
    prior={key(r):r['actual'] for r in bound('graded-cases.json.gz') if common(r)
           and 6<=r['week']<=8 and r['participation']=='played' and r['actual'] is not None}
    banks={}; samples=defaultdict(list); games=defaultdict(set); bins=defaultdict(list)
    for r in points:
        if r['week'] not in (6,7) or key(r) not in prior: continue
        y=prior[key(r)]
        for s in S:
            bk=bank_key(r,s)
            samples[bk].append(cents(y)-cents(r['points'][s])); games[bk].add(r['g'])
        if r['k']=='rec' and offered(r):
            for b in (direct_bin(r),'pooled'): bins[b].append((r['g'],int(y>r['line'])))
    for r in points:
        for s in S:
            bk=bank_key(r,s)
            if bk not in banks: banks[bk]=dict(e_cents=sorted(samples[bk]),games=len(games[bk]))
    assert len(banks)<=60
    direct={}
    for b in [0,1,2,3,4,'pooled']:
        data=bins[b]; n=len(data); g=len(set(v[0] for v in data)); y=sum(v[1] for v in data)
        enough=n>=(30 if b=='pooled' else 10) and g>=(5 if b=='pooled' else 3)
        direct[b]=dict(n=n,games=g,overs=y,p=(y+.5)/(n+1) if enough else None)
    calib=defaultdict(list)
    for r in points:
        if r['week']!=8 or not offered(r) or key(r) not in prior: continue
        y=int(prior[key(r)]>r['line'])
        for s in S:
            mass=tail(r,s,banks)
            if mass:
                k,n=mass
                calib[r['k'],s].append((math.log((k+.5)/(n-k+.5)),y,r['g']))
    fits={}
    for cat in CATS:
        for s in S:
            rows=calib[cat,s]; n=len(rows); y=sum(x[1] for x in rows); ng=len({x[2] for x in rows})
            ok=n>=40 and ng>=8 and min(y,n-y)>=5
            d=decile_fit([x[0] for x in rows],[x[1] for x in rows]) if ok else None
            fits[cat+'|'+s]=dict(n=n,games=ng,overs=y,unders=n-y,d=d)
    del prior
    forecast=[]; candidates=defaultdict(list)
    for r in points:
        if r['week'] not in WEEKS or not offered(r): continue
        i=len(forecast); e=fx['eligibility'][str(i)]
        rec={k:r[k] for k in (*KEY,'week','source','model','base','factor','points')}
        rec.update(id=i,selector=e,probs={},calibration={},residual_counts={},direct_support=None)
        for s in S:
            pair=tail(r,s,banks); d=fits[r['k']+'|'+s]['d']; over=None
            if pair is not None:
                k,n=pair; raw=k/n; smooth=(k+.5)/(n+1)
                over=sigmoid(math.log((k+.5)/(n-k+.5))+d) if d is not None else raw
                rec['residual_counts'][s]=[k,n]
            else: raw=smooth=None
            rec['calibration'][s]='unavailable' if pair is None else 'raw_fallback' if d is None else 'fitted'
            for label,p in [('raw',raw),('smooth',smooth),('cal',over)]:
                rec['probs'][s+'_'+label]=[1-p,0,p] if p is not None else None
            if over is None: continue
            ident=r['g'],r['p'],r['k']
            if e['arms'][s] and over!=.5:
                side='over' if over>.5 else 'under'
                candidates[r['week'],s,side].append((max(over,1-over),i,ident))
            if e['webside']:
                side=e['webside']; prob=over if side=='over' else 1-over
                candidates[r['week'],s+'_rank_only',side].append((prob,i,ident))
        if r['k']=='rec':
            b=direct_bin(r); p=direct[b]['p']; where='bin'
            if p is None: p=direct['pooled']['p']; where='pooled' if p is not None else 'unavailable'
            rec['probs']['direct']=[1-p,0,p] if p is not None else None
            rec['direct_support']=where
        rec['probs']['neutral']=[.5,0,.5]
        forecast.append(rec)
    lists=list(fx['reference_lists'])
    for w in WEEKS:
        for s in S:
            for method in (s,s+'_rank_only'):
                for side in ('over','under'):
                    lists.append(dict(week=w,method=method,side=side,ids=top(candidates[w,method,side])))
    assert len(forecast)==2303 and len(lists)==56
    h2=hashlib.sha256(); h2_n=0
    for name,sha in H2_INPUTS:
        path=H2/name; assert digest(path)==sha
        for r in read(path):
            if r['method'] not in H2_METHODS: continue
            fields=[r[k] for k in ('canonical_case_key','method','available','probabilities','native','fallback')]
            if r['probabilities'] is not None:
                masses=list(r['probabilities'].values())
                assert all(0<=v<=1 for v in masses) and abs(sum(masses)-1)<1e-8
            h2.update(json.dumps(fields,sort_keys=True).encode()+b'\n'); h2_n+=1
    files={}; files['fit.json.gz']=save('fit.json.gz',dict(banks=banks,intercepts=fits,direct=direct))
    files['probabilities.json.gz']=save('probabilities.json.gz',forecast)
    files['ordered-lists.json.gz']=save('ordered-lists.json.gz',lists)
    save('FORECAST_FREEZE.json',dict(UTC=utc(),registration=PIN,files=files,fixture_sha256=digest(OUT/'fixture.json.gz'),
         H2_preexisting_body_hashes=[sha for _,sha in H2_INPUTS],H2_projection_SHA256=h2.hexdigest(),H2_projection_views=h2_n,
         units='Each non-null triple is conditional [Under, push, Over]. id is original external-offer ordinal in filtered points body.',
         control='website is full scaled gap; 0/0.5/1 are complete calibrated-with-raw-fallback own lists. rank_only preserves the Website eligible same-side candidate pool.'))

