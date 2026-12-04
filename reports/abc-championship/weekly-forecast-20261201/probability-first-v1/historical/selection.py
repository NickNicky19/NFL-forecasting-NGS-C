"""Reproduce the unchanged comparator, then expose its pre-outcome eligibility."""
import ast
from collections import defaultdict
from common import *

def policy():
    raw=gzip.decompress((BOARDS/'weekly_selected_rankings.py.gz').read_bytes())
    assert hashlib.sha256(raw).hexdigest()=='18c4f7387cdab5d7f37c0e9909024439e234adefce579cba1f1052cddc747dd5'
    tree=ast.parse(raw)
    return next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign)
                and getattr(n.targets[0],'id',None)=='POLICY')

def top(candidates, websitesort=False):
    # tuple = positive ranking value, original ordinal, (game,player,category).
    order=(lambda t:(-t[0],*t[2])) if websitesort else (lambda t:(-t[0],t[1]))
    seen=set(); result=[]
    for _,i,ident in sorted(candidates,key=order):
        if ident[1] not in seen:
            seen.add(ident[1]); result.append(i)
            if len(result)==12: break
    return result

def fixture():
    pol=policy()
    points=[r for r in bound('points.json.gz') if common(r) and offered(r) and r['week'] in WEEKS]
    lookup={(r['g'],r['p'],r['k']):(i,r) for i,r in enumerate(points)}
    assert len(lookup)==len(points)==2303 and all(r['line']%1==.5 for r in points)
    boards={b['week']:b for b in bound('boards.json') if common(b)}
    refs={(r['week'],r['side']):r for r in bound('lists.json.gz') if common(r) and r['arm']=='1'}
    metadata={}; references=[]; eligibility={}
    for w in WEEKS:
        meta=boards[w]; raw=gzip.decompress((BOARDS/(str(w)+'.gz')).read_bytes())
        assert hashlib.sha256(raw).hexdigest()==meta['source']['sha256']
        b=json.loads(raw); now=stamp(meta['decision_at'])
        assert b['week']==w and b['season']==2026 and all(g['state']=='pre' and now<stamp(g['kickoff']) for g in b['games'])
        assert stamp(b['generated_at'])<=now and (now-stamp(b['generated_at'])).total_seconds()<=86400
        rank=defaultdict(list); literal={}; visited=[]
        for player in b['players']:
            minimum=pol['minimum_projected_ppr'].get(player.get('pos'))
            ok=(minimum is not None and player.get('injury') not in pol['unavailable']
                and (player.get('games_this_season') or 0)>=pol['minimum_games']
                and (player.get('snap_share') or 0)>=pol['minimum_snap_share']
                and (player.get('proj_ppr') or 0)>=minimum)
            for prop in player.get('props',[]):
                ident=(player['game_id'],player['id'],prop['key'])
                if ident not in lookup: continue
                i,r=lookup[ident]; assert (prop.get('line_from'),prop.get('line'),prop.get('adj'))==(r['book'],r['line'],r['points']['1'])
                visited.append(i); c=pol['categories'][r['k']]; line=r['line']
                baseok=ok and type(prop.get('over')) is int and type(prop.get('n')) is int and 0<=prop['over']<=prop['n'] and line>=c['minimum_line']
                arms={s:bool(baseok and pol['projection_line_ratio'][0]<=r['points'][s]/line<=pol['projection_line_ratio'][1]) for s in S}
                gap=r['points']['1']-line; score=gap/c['scale']; side='over' if gap>0 else 'under'
                webside=side if arms['1'] and abs(gap)>c['lean'] and abs(score)>=pol['minimum_score'] else None
                eligibility[i]=dict(arms=arms,webside=webside,margin_side='over' if gap>c['lean'] else 'under' if -gap>c['lean'] else 'abstain')
                if webside:
                    rank[webside].append((abs(score),i,ident))
                    literal[i]=dict(game_id=ident[0],player_id=ident[1],key=ident[2],line=line,line_from=r['book'],adj=prop['adj'],score=score,
                       direction=side,model_version=player.get('reference_model'),selected_at=meta['decision_at'])
        assert visited==[i for i,r in enumerate(points) if r['week']==w]
        for side in ('over','under'):
            ids=top(rank[side],True); exact=[literal[i] for i in ids]
            ref=refs[w,side]
            assert json.dumps(exact,sort_keys=True)==json.dumps(ref['picks'],sort_keys=True),(w,side,'reference parity')
            references.append(dict(week=w,side=side,method='website',ids=ids))
        metadata[w]={k:meta[k] for k in ('origin','source','decision_at','generated_at','policy_sha256','quote_clock','model','server_persistence')}
    save('fixture.json.gz',dict(reference_lists=references,eligibility=eligibility,origins=metadata,
         full_ordered_pick_objects_matched=96,external_cases=len(points),uses_target_grades=False))

