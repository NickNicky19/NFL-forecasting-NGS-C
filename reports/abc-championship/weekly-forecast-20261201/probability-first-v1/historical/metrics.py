from collections import Counter, defaultdict
import numpy as np
from common import *

def ratio(a,b):
    return a/b if b else None

def binary_side(p):
    return 'over' if p>.5 else 'under' if p<.5 else 'abstain'

def loss(p,y):
    q=p if y else 1-p
    return -math.log(q) if q>0 else math.inf

def logvalue(v):
    return v if v is None or math.isfinite(v) else 'INF' if v>0 else '-INF'

def quantiles(values):
    a=np.asarray(values); valid=a[~np.isnan(a)]
    return np.quantile(valid,[.025,.975]).tolist() if len(valid) else None

def bin_table(entries):
    # entries: (side probability, binary truth or None, game, state)
    bins=[[] for _ in range(10)]
    for row in entries: bins[min(9,int(row[0]*10))].append(row)
    result=[]
    for rows in bins:
        decided=[r for r in rows if r[1] is not None]; n=len(decided)
        result.append(dict(total=len(rows),decided=n,unknown=sum(r[3]=='unknown' for r in rows),
            void=sum(r[3]=='void' for r in rows),games=len({r[2] for r in rows}),
            mean_p=ratio(sum(r[0] for r in decided),n),observed=ratio(sum(r[1] for r in decided),n),
            all_available_mean_p=ratio(sum(r[0] for r in rows),len(rows))))
    return result

def tally(directions):
    c=Counter()
    for side,state,y in directions:
        if side in ('abstain','unavailable'): c[side]+=1; continue
        c['selected']+=1
        if state!='known': c[state]+=1; continue
        c['wins' if ((side=='over')==bool(y)) else 'losses']+=1
    count=lambda k:c[k]
    wins,losses,u=c['wins'],c['losses'],c['unknown']; n=wins+losses
    return dict(selected=c['selected'],wins=wins,losses=losses,decided=n,rate=ratio(wins,n),
        unknown=u,push=c['push'],void=c['void'],abstained=c['abstain'],unavailable=c['unavailable'],
        sensitivity=[ratio(wins,n+u),ratio(wins+u,n+u)])

def evaluate(rows,method,reliability=False):
    a=[]; sides=[]; flags=Counter(); ns=len(rows)
    for r in rows:
        probs=r['probs'].get(method)
        if probs is None: sides.append(('unavailable',r['state'],r['y'])); continue
        p=probs[2]; a.append((p,r['y'],r['g'],r['state']))
        sides.append((binary_side(p),r['state'],r['y']))
        if method.endswith('_cal'): flags[r['calibration'][method.split('_')[0]]]+=1
        if method=='direct': flags[r['direct_support']]+=1
    known=[(p,y) for p,y,g,state in a if y is not None]; n=len(known)
    bs=sum((p-y)**2 for p,y in known); ll=[loss(p,y) for p,y in known]
    out=dict(eligible=ns,available=len(a),known=n,unknown=sum(v[3]=='unknown' for v in a),
         void=sum(v[3]=='void' for v in a),eligible_unknown=sum(r['state']=='unknown' for r in rows),
         games=len({r['g'] for r in rows}),player_games=len({(r['g'],r['p']) for r in rows}),
         available_games=len({g for _,_,g,_ in a}),eligibility_by_base=dict(Counter(r['source'] for r in rows)),
         Brier=ratio(bs,n),log_loss=logvalue(ratio(sum(ll),n)),endpoint_contradictions=sum(math.isinf(z) for z in ll),
         mean_p=ratio(sum(p for p,y in known),n),observed=ratio(sum(y for p,y in known),n),
         bias=ratio(sum(p-y for p,y in known),n),contribution=dict(flags),combined=tally(sides),
         over=tally(r for r in sides if r[0]=='over'),under=tally(r for r in sides if r[0]=='under'))
    if reliability: out['reliability']=bin_table(a)
    return out

def weights(rows,seed=20261202):
    games=sorted({(r['week'],r['g']) for r in rows})
    weights=np.zeros((1000,len(games)),dtype=np.int16); rng=np.random.default_rng(seed)
    for w in sorted(set(g[0] for g in games)):
        inds=[i for i,g in enumerate(games) if g[0]==w]; n=len(inds)
        weights[:,inds]=rng.multinomial(n,np.full(n,1/n),size=1000)
    return games,weights

def paired(rows,a,b):
    games,W=weights(rows); index={g:i for i,g in enumerate(games)}
    sums=np.zeros((len(games),6)); lower=upper=0.; unknown=0; finite=True; base_inf=cand_inf=0
    paired_weeks=Counter(); paired_games=set()
    for r in rows:
        pa=r['probs'].get(a); pb=r['probs'].get(b)
        if pa is None or pb is None: continue
        p,q=pa[2],pb[2]; g=r['week'],r['g']; y=r['y']
        if y is None:
            if r['state']=='unknown':
                d=[(p-z)**2-(q-z)**2 for z in (0,1)]; lower+=min(d); upper+=max(d); unknown+=1
            continue
        s=sums[index[g]]; s[0]+=1; s[1]+=(p-y)**2-(q-y)**2
        paired_weeks[g[0]]+=1; paired_games.add(g)
        lp,lq=loss(p,y),loss(q,y); cand_inf+=int(math.isinf(lp));base_inf+=int(math.isinf(lq))
        if math.isfinite(lp) and math.isfinite(lq): s[2]+=lp-lq
        else: finite=False
        da,db=binary_side(p),binary_side(q)
        if 'abstain' not in (da,db):
            s[3]+=1; s[4]+=int((da=='over')==bool(y))-int((db=='over')==bool(y)); s[5]+=da!=db
    v=sums.sum(axis=0); boot=W@sums
    def interval(i,j):
        keep=boot[:,j]>0
        return quantiles(boot[keep,i]/boot[keep,j]) if sum(sums[:,j]>0)>=2 else None
    def per(mask):
        z=sums[mask].sum(axis=0);return {'n':int(z[0]),'delta_Brier':ratio(z[1],z[0]),'both_decided':int(z[3]),'delta_hit_rate':ratio(z[4],z[3])}
    return dict(candidate=a,control=b,n=int(v[0]),games=len(paired_games),paired_by_week=dict(paired_weeks),
      delta_Brier=ratio(v[1],v[0]),Brier_CI95=interval(1,0),unknown=unknown,
      Brier_sensitivity=[ratio(v[1]+lower,v[0]+unknown),ratio(v[1]+upper,v[0]+unknown)],
      delta_log_loss=ratio(v[2],v[0]) if finite else ('INDETERMINATE_BOTH_INF' if cand_inf and base_inf else 'INF' if cand_inf else '-INF'),
      finite_log_CI95=interval(2,0) if finite else None,endpoint_violations=[cand_inf,base_inf],
      both_decided=int(v[3]),direction_disagreements=int(v[5]),delta_hit_rate=ratio(v[4],v[3]),hit_CI95=interval(4,3),
      by_week={w:per([wk==w for wk,g in games]) for w in sorted({g[0] for g in games})},
      leave_one_week_out={w:per([wk!=w for wk,g in games]) for w in sorted({g[0] for g in games})})

def ticket(states):
    if len(states)<6:return 'NO_TICKET'
    if 'miss' in states:return 'FAIL'
    return 'ALL_HIT' if states.count('hit')==6 else 'INDETERMINATE'

def selection_results(rows,lists):
    index={(x['week'],x['method'],x['side']):x['ids'] for x in lists}
    def direction(r,method):
        if method=='website':return r['selector']['margin_side']
        s=method.split('_')[0]
        if method.endswith('_rank_only'):return r['selector']['margin_side']
        probs=r['probs'][s+'_cal'];return binary_side(probs[2]) if probs else 'unavailable'
    def breakdown(ids,side):
        return tally((side,rows[i]['state'],rows[i]['y']) for i in ids)
    def samemask(ids,method):
        return tally((direction(rows[i],method),rows[i]['state'],rows[i]['y']) for i in ids)
    out=[]
    for entry in lists:
        w,method,side,ids=[entry[k] for k in ('week','method','side','ids')]
        web=index[w,'website',side]; n=min(len(web),len(ids)); s=method.split('_')[0]
        states=[]; bins=[]; cat={}
        for i in ids:
            r=rows[i]; status=r['state']
            hit=None if status!='known' else int((side=='over')==bool(r['y']))
            states.append(status if hit is None else 'hit' if hit else 'miss')
            if method!='website':
                p=r['probs'][s+'_cal'][2];bins.append((p if side=='over' else 1-p,hit,r['g'],status))
        for k in CATS:cat[k]=breakdown([i for i in ids if rows[i]['k']==k],side)
        week=[r for r in rows if r['week']==w]
        if method=='website' or method.endswith('_rank_only'):
            eligible=[r for r in week if r['selector']['webside']==side]
        else: eligible=[r for r in week if r['selector']['arms'][s]]
        unavailable=0 if method=='website' else sum(r['probs'][s+'_cal'] is None for r in eligible)
        abstain=0 if method=='website' or method.endswith('_rank_only') else sum(r['probs'][s+'_cal'] is not None and r['probs'][s+'_cal'][2]==.5 for r in eligible)
        out.append(dict(**entry,settlements=states,own=breakdown(ids,side),full_board=len(week),eligible_pool=len(eligible),
          available_in_pool=len(eligible)-unavailable,technical_unavailable=unavailable,ties=abstain,by_category=cat,
          selected_games=len({rows[i]['g'] for i in ids}),selected_calibration=dict(Counter(rows[i]['calibration'][s] for i in ids)) if method!='website' else {},
          matched_capacity=n,own_at_capacity=breakdown(ids[:n],side),website_at_capacity=breakdown(web[:n],side),
          overlap=len(set(web[:n])&set(ids[:n])),candidate_only=sorted(set(ids[:n])-set(web[:n])),website_only=sorted(set(web[:n])-set(ids[:n])),
          candidate_directions_on_own=samemask(ids,method),website_margin_on_candidate=samemask(ids,'website'),
          candidate_on_website=samemask(web,method),website_on_website=samemask(web,'website'),
          selected_side_reliability=bin_table(bins) if bins else None,first_six=ticket(states[:6]) if side=='under' else None))
    summaries=[]
    for method,side in sorted({(x['method'],x['side']) for x in out}):
        x=sorted([r for r in out if (r['method'],r['side'])==(method,side)],key=lambda r:r['week'])
        web=[r for r in out if (r['method'],r['side'])==('website',side)]
        web=sorted(web,key=lambda r:r['week']); weeks=len(x)
        W=np.random.default_rng(20261202).multinomial(weeks,np.full(weeks,1/weeks),size=1000)
        def effects(zz):
            z=np.asarray(zz,dtype=float); v=z.sum(axis=0); b=W@z
            ok=(b[:,1]>0)&(b[:,3]>0)
            return dict(delta=(v[0]/v[1]-v[2]/v[3]) if v[1]*v[3] else None,CI95=quantiles(b[ok,0]/b[ok,1]-b[ok,2]/b[ok,3]))
        legs=effects([[r['own_at_capacity']['wins'],r['own_at_capacity']['decided'],r['website_at_capacity']['wins'],r['website_at_capacity']['decided']] for r in x])
        tickets=effects([[r['first_six']=='ALL_HIT',r['first_six'] in ('ALL_HIT','FAIL'),v['first_six']=='ALL_HIT',v['first_six'] in ('ALL_HIT','FAIL')] for r,v in zip(x,web)]) if side=='under' else None
        ids=[i for r in x for i in r['ids']]
        summaries.append(dict(method=method,side=side,own=breakdown(ids,side),week_cluster_matched_hit_difference=legs,
          tickets=dict(Counter(r['first_six'] for r in x)) if side=='under' else None,decided_ticket_rate_difference=tickets,
          assessed_weeks=weeks,zero_selection_weeks=[r['week'] for r in x if not r['ids']],
          eligible_pool=sum(r['eligible_pool'] for r in x),external_board=sum(r['full_board'] for r in x),
          abstain=sum(r['ties'] for r in x),technical_unavailable=sum(r['technical_unavailable'] for r in x),
          leave_one_week_out={w:breakdown([i for r in x if r['week']!=w for i in r['ids']],side) for w in WEEKS}))
    return out,summaries

