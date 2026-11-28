"""Recover the committed weekly training design without fitting or querying a game."""
import gzip
import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

from data_v2 import History, load, vector
from forward_sources_v4 import kickoff_frame, quarantine_stat_orphans, team
from targeted_data_m3 import digest, feature_names


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verified(path, record):
    data = Path(path).read_bytes()
    if len(data) != record['bytes'] or sha(data) != (record.get('SHA256') or record['sha256']):
        raise ValueError('Recovery input digest or length mismatch: ' + Path(path).name)
    return data


def weekly_design(recipe_root, weekly_body, schedule_body, proof, *, projected=False):
    """Fixed weekly origin only. No roster, team query, returns or future offers enter X/y."""
    report = recipe_root / 'reports/shared-game-sim-01/saved-method-follow-through-v1'
    spec = json.loads((report/'REC_MEAN_CURRENT_DELIVERY_REQUEST_V1.json').read_bytes())
    amend = json.loads((report/'REC_MEAN_NEXT_WINDOW_AMENDMENT_V1.json').read_bytes())
    expected = amend['reusable_inputs']['weekly_design']
    prior = amend['reusable_inputs']['reopened_source_bodies']
    schedule = kickoff_frame(pd.read_csv(io.BytesIO(schedule_body),low_memory=False))
    schedule = schedule[(schedule.game_type=='REG') & (schedule.season==2026)]
    boundary = pd.Timestamp('2026-11-26T01:00:00Z').timestamp()
    if not schedule.game_id.is_unique or schedule.loc[schedule.week==12,'kickoff'].min()!=boundary:
        raise ValueError('Weekly origin mismatch')
    eligible = schedule[schedule.kickoff+7*86400 < boundary]
    if len(eligible)!=150 or eligible[['home_score','away_score']].isna().any().any():
        raise ValueError('Historical training calendar mismatch')
    with gzip.GzipFile(fileobj=io.BytesIO(weekly_body)) as f:
        decoded=f.read(33554433)
    if len(decoded)>33554432:
        raise ValueError('Decoded weekly source exceeds cap')
    data=pd.read_csv(io.BytesIO(decoded),low_memory=False)
    history=data[(data.season==2026)&(data.season_type=='REG')&data.game_id.isin(eligible.game_id)]
    history, _ = quarantine_stat_orphans(history)
    expected_games = eligible.loc[eligible.week > 9,'game_id'] if projected else eligible.game_id
    if set(history.game_id)!=set(expected_games) or history.duplicated(['game_id','player_id']).any():
        raise ValueError('Incomplete or duplicate player-game facts')
    new=history[history.week>9].copy()
    for c in ('team','opponent_team'):
        new[c]=new[c].map(team)
    inputs=spec['inputs']['retained_prefix']
    with zipfile.ZipFile(io.BytesIO(verified(recipe_root/inputs[0]['path'],inputs[0]))) as z:
        base=pd.read_csv(io.BytesIO(z.read('facts.csv.gz')),compression='gzip',low_memory=False)
        games=pd.read_csv(io.BytesIO(z.read('schedule.csv')))
    old=recipe_root/'sources/category-decision-release-01'
    def earlier(name, compression):
        raw=verified(old/name,prior['W8_W9_'+name])
        df=pd.read_csv(io.BytesIO(raw),compression=compression,low_memory=False)
        field='season_type' if 'season_type' in df else 'game_type'
        return df[(df.season==2026)&df.week.isin([8,9])&(df[field]=='REG')]
    if projected:
        # Display names are excluded from the recovery projection and unused by the recipe.
        new['player_display_name'] = None
    facts=pd.concat([base,earlier('current_facts_2026.csv.gz','gzip')[base.columns],new[base.columns]],ignore_index=True)
    all_games=pd.concat([games,earlier('schedule.csv',None)[games.columns],
                         eligible.loc[eligible.game_id.isin(new.game_id),games.columns]],ignore_index=True)
    if not all_games.game_id.is_unique or facts.duplicated(['game_id','player_id']).any():
        raise ValueError('Duplicate frozen prefix')
    class MemoryInputs:
        def __truediv__(self,name):
            return io.StringIO({'facts.csv.gz':facts,'schedule.csv':all_games}[name].to_csv(index=False))
    parsed,_,teams=load(MemoryInputs())
    parsed=parsed[(parsed.season>=2022)&(parsed.season_type=='REG')]
    added=parsed[(parsed.season==2026)&(parsed.week>9)&parsed.game_id.isin(eligible.game_id)&
                 parsed.position.isin(['RB','WR','TE'])]
    players=History(parsed[parsed.player_id.isin(set(added.player_id))],'player_id')
    team_history=History(teams[teams.season>=2022],'team')
    frozen=json.loads(gzip.decompress(verified(recipe_root/inputs[1]['path'],inputs[1])))
    idx=[i for i,r in enumerate(frozen['rows']) if not r['query_only'] and r['available'] is not None
         and r['available']<boundary and r['values']['rec'] is not None]
    extension=[r for r in added.to_dict('records') if r['values']['rec'] is not None]
    rows=[frozen['rows'][i] for i in idx]+extension
    order=feature_names('rec')
    X=np.asarray([frozen['X_by_target']['rec'][i] for i in idx]+
                 [vector(r,'rec',players,team_history,'E0_OP') for r in extension],dtype=np.float64)
    y=np.asarray([r['values']['rec'] for r in rows],dtype=np.float64)
    roles=np.asarray([r['position'] for r in rows],dtype='U2')
    ids=[(r['game_id'],r['player_id']) for r in rows]
    checks=dict(feature_order_sha256=digest(order),training_member_sha256=digest(ids),
                role_sequence_sha256=digest(roles.tolist()),training_NaN_mask_sha256=sha(np.isnan(X).tobytes()),
                retained_recipe_X_y_sha256=sha(np.nan_to_num(X,nan=999999.).tobytes()+y.tobytes()))
    matches={k:v==expected[k] for k,v in checks.items()}
    proof.update(design_checks=matches,rows=len(rows),features=X.shape[1],extension_rows=len(extension))
    if not all(matches.values()) or list(X.shape)!=expected['shape'] or len(set(ids))!=len(ids):
        raise ValueError('Design reconstruction differs from original commitments')
    out=io.BytesIO()
    np.savez_compressed(out,X=X,y=y,roles=roles)
    raw=out.getvalue()
    proof.update(container_bytes=len(raw),container_sha256=sha(raw),
                 byte_exact=sha(raw)==expected['working_body']['sha256'] and len(raw)==expected['working_body']['bytes'])
    return raw
