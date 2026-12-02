from collections import defaultdict
from common import *
from metrics import *

def h2_scores(commitment):
    grouped=defaultdict(dict); summaries=[]; comparisons=[]; bind=hashlib.sha256(); nviews=0
    for name,sha in H2_INPUTS:
        path=H2/name; assert digest(path)==sha
        for r in read(path):
            m=r['method']
            if m not in H2_METHODS:continue
            fields=[r[k] for k in ('canonical_case_key','method','available','probabilities','native','fallback')]
            bind.update(json.dumps(fields,sort_keys=True).encode()+b'\n'); nviews+=1
            group=grouped[r['category']]; ident=r['canonical_case_key']
            y=r['actual']; line=r['line']; state='known' if y is not None and r['appearance']=='PLAYED' else 'void' if r['appearance']=='DNP' else 'unknown'
            event=None if state!='known' else 2 if y>line else 0 if y<line else 1
            if event==1:state='push'
            rec=group.setdefault(ident,dict(week=r['week'],g=r['game_id'],p=r['player_id'],source=r['venue'],line=line,
                 state=state,y=None if state!='known' else int(event==2),event=event,probs={},unconditional={},attribution={}))
            assert (rec['event'],rec['line'],rec['g'],rec['p'])==(event,line,r['game_id'],r['player_id'])
            p=r['probabilities']
            if p:
                u,h,o=[p[k] for k in ('under','push','over')]
                rec['unconditional'][m]=[u,h,o]
                rec['probs'][m]=[u/(u+o),0,o/(u+o)] if u+o>0 else None
            else: rec['probs'][m]=None
            rec['probs']['neutral']=[.5,0,.5]
            rec['attribution'][m]='unavailable' if p is None else 'fallback' if r['fallback'] else 'native' if r['native'] else 'unattributed'
    assert (bind.hexdigest(),nviews)==(commitment['H2_projection_SHA256'],commitment['H2_projection_views'])
    for cat,group in grouped.items():
        rows=list(group.values()); methods=H2_METHODS[:2] if cat=='rec' else H2_METHODS[2:]
        for w in ('all',4,5,6,7,8,9):
            subset=[r for r in rows if w=='all' or r['week']==w]
            for m in methods:
                mass=[(r['unconditional'][m],r['event']) for r in subset if m in r['unconditional'] and r['event'] is not None]
                B=sum(sum((p-int(i==y))**2 for i,p in enumerate(probs))/2 for probs,y in mass)
                L=[-math.log(probs[y]) if probs[y]>0 else math.inf for probs,y in mass]
                summaries.append(dict(category=cat,week=w,method=m,three_state_n=len(mass),three_state_Brier=ratio(B,len(mass)),
                  three_state_log_loss=logvalue(ratio(sum(L),len(L))),availability=dict(Counter(r['attribution'].get(m,'unavailable') for r in subset)),
                  conditional_decisive=evaluate(subset,m,w=='all')))
        for m in methods: comparisons.append(dict(category=cat,**paired(rows,m,'neutral')))
        comparisons.append(dict(category=cat,**paired(rows,*methods)))
    return dict(saved_H2=summaries,paired_decisive=comparisons,
      conditioning='Native U/push/O proper scores use settled cases. Binary contrasts condition on a decisive side. H2 horizons incompatible with H1 pre-slate; H1 matches admitted: zero.',
      external_references='A owner-only aggregate and source-blocked market controls retained in original CANDIDATES and INVENTORY.')

def grade():
    frozen=read(OUT/'FORECAST_FREEZE.json')
    for name,ref in frozen['files'].items():
        assert digest(OUT/name)==ref['sha256']
    rows=read(OUT/'probabilities.json.gz'); lists=read(OUT/'ordered-lists.json.gz')
    labels={key(r):(r['actual'],r['participation'],r['outcome_source']) for r in bound('graded-cases.json.gz') if common(r) and r['week'] in WEEKS and offered(r)}
    assert len(labels)==len(rows) and set(labels)=={key(r) for r in rows}
    outcomes=[]
    for i,r in enumerate(rows):
        y,part,src=labels[key(r)]; line=r['line']
        assert r['id']==i
        state='known' if part=='played' and y is not None else 'void' if part=='dnp' else 'unknown'
        if state=='known' and y==line:state='push'
        r['state']=state; r['y']=int(y>line) if state=='known' else None
        outcomes.append(dict(id=i,actual=y,participation=part,outcome_source=src,state=state,over_result=r['y']))
    save('outcomes.json.gz',outcomes)
    summaries=[]; strata=[]; paired_scores=[]
    for cat in CATS:
        subset=[r for r in rows if r['k']==cat]
        methods=[s+'_'+kind for s in S for kind in ('raw','smooth','cal')]+['neutral']+(['direct'] if cat=='rec' else [])
        for m in methods:
            for w in ('all',*WEEKS):
                x=[r for r in subset if w=='all' or r['week']==w]
                summaries.append(dict(category=cat,method=m,week=w,**evaluate(x,m,True)))
            for split in ('source','book','contribution'):
                groups=defaultdict(list)
                if split=='contribution' and not m.endswith('_cal'):continue
                for r in subset:groups[r['calibration'][m.split('_')[0]] if split=='contribution' else r[split]].append(r)
                for label,x in groups.items():
                    strata.append(dict(category=cat,method=m,split=split,value=label,**evaluate(x,m)))
        pairs=[(s+'_cal',s+'_raw') for s in S]+[(m,'neutral') for m in methods if m!='neutral' and not m.endswith('_smooth')]
        pairs += [(s+'_'+k,'1_'+k) for s in ('0','0.5') for k in ('raw','cal')]
        if cat=='rec':pairs += [('direct',s+'_'+k) for s in S for k in ('raw','cal')]
        for m,b in pairs:paired_scores.append(dict(category=cat,**paired(subset,m,b)))
    graded,selection_summary=selection_results(rows,lists)
    save('H1-scores.json.gz',summaries);save('H1-strata.json.gz',strata);save('H1-paired.json.gz',paired_scores)
    save('list-grades.json.gz',graded);save('list-summary.json',selection_summary)
    save('H2-saved-comparisons.json.gz',h2_scores(frozen))

