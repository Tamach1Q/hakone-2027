"""Explicit opt-in export of approved player-derived values; no raw records or source IDs."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import unicodedata
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

LEGS = list(range(1, 11))
TEAM_META = dict(zip(
    ['青山学院大学','國學院大學','中央大学','早稲田大学','順天堂大学','駒澤大学','創価大学','帝京大学','城西大学','東洋大学','東海大学','日本大学','神奈川大学','中央学院大学','法政大学','大東文化大学','山梨学院大学','東京農業大学','日本体育大学','専修大学'],
    [('aoyama','青学','#16805a'),('kokugakuin','國學院','#a32c42'),('chuo','中央','#d13543'),('waseda','早稲田','#812341'),('juntendo','順天堂','#365b94'),('komazawa','駒澤','#75469a'),('soka','創価','#2461a7'),('teikyo','帝京','#b33139'),('josai','城西','#d45036'),('toyo','東洋','#233c79'),('tokai','東海','#3784b8'),('nihon','日本','#d15d92'),('kanagawa','神奈川','#334f89'),('chuo-gakuin','中央学院','#d2a522'),('hosei','法政','#e57825'),('daito','大東文化','#268b65'),('yamanashi','山梨学院','#317ab0'),('nodai','東京農業','#347c3d'),('nittai','日体大','#297da1'),('senshu','専修','#18704e')], strict=True))
VARIANTS = str.maketrans('𠮷髙﨑濱濵澤國廣齊齋斎邊邉學鼡兒豫將瀨栁圓','吉高崎浜浜沢国広斉斉斉辺辺学鼠児予将瀬柳円')

def normalized(x):
    return re.sub(r'[\s・]', '', unicodedata.normalize('NFKC', str(x))).translate(VARIANTS)

def person_key(d):
    return d.team.map(normalized)+'|'+d.name.map(normalized)+'|'+(d.year-d.grade).astype(int).astype(str)

def slug(team, name, cohort):
    return 'p-'+uuid.uuid5(uuid.NAMESPACE_URL, f'hakone-app-v2/{team}/{normalized(name)}/{cohort}').hex

def number(x):
    return None if pd.isna(x) else float(x)

PLAYER_SCHEMA = {'id':str,'team_id':str,'name':str,'grade':int,'start_probability':float,
                 'legs':[{'section':int,'predicted_sec':float,'rank':int,'probability':float,
                          'base_sec':float,'individual_sec':float,'team_sec':float,'annual_sec':float}],
                 'pb':{'5000_sec':(float,type(None)),'10000_sec':(float,type(None)),'half_sec':(float,type(None))},
                 'history':[{'year':int,'section':int,'time_sec':float,'rank':(int,type(None))}]}
TEAM_SCHEMA = {'id':str,'team':str,'short':str,'color':str,'lineup':[{'section':int,'player_id':str}]}

def validate(value, schema, path='$'):
    if isinstance(schema,dict):
        if not isinstance(value,dict) or set(value)!=set(schema):
            raise ValueError(f'{path}: unexpected or missing keys')
        for k,s in schema.items(): validate(value[k],s,path+'.'+k)
    elif isinstance(schema,list):
        if not isinstance(value,list): raise ValueError(f'{path}: expected array')
        for x in value: validate(x,schema[0],path+'[]')
    elif not isinstance(value,schema) or isinstance(value,bool) or (isinstance(value,float) and not math.isfinite(value)):
        raise ValueError(f'{path}: invalid value')

def history_rows(processed):
    entries=pd.read_csv(processed/'entries.csv').query("race == 'hakone' and 2020 <= year <= 2026").copy()
    entries['identity']=person_key(entries)
    entries=entries[~entries.duplicated(['year','identity'],keep=False)]
    results=pd.read_csv(processed/'race_results.csv').query("race == 'hakone' and status == 'finished' and 2020 <= year <= 2026").copy()
    results=results[results.section.isin(LEGS)&results.time_sec.gt(0)]
    results=results[~results.duplicated(['year','team','section'],keep=False)]
    results=results.merge(entries[['year','athlete_id','identity']],on=['year','athlete_id'],validate='many_to_one')
    return {k:[{'year':int(r.year),'section':int(r.section),'time_sec':float(r.time_sec),'rank':None if pd.isna(r.rank) else int(r.rank)} for r in d.sort_values('year').itertuples()] for k,d in results.groupby('identity')}

def export(run, profiles, processed, forecast):
    meta=json.loads((run/'summary.json').read_text())
    raw=forecast.read_bytes(); public=json.loads(raw)
    if any(str(public['run'].get(k))!=str(meta[k]) for k in ['model','seed','simulations','candidate_count']): raise ValueError('forecast/run mismatch')
    if public['run']['version'].lstrip('v')!=str(meta['version']).lstrip('v'): raise ValueError('version mismatch')
    if meta['inputs_sha256'][profiles.name]!=hashlib.sha256(profiles.read_bytes()).hexdigest(): raise ValueError('profile input hash mismatch')
    if meta['inputs_sha256'].get('entries.csv') and meta['inputs_sha256']['entries.csv']!=hashlib.sha256((processed/'entries.csv').read_bytes()).hexdigest(): raise ValueError('history roster input hash mismatch')
    if abs(float(public['run']['annual_correction_sec'])-float(meta['annual_correction_sec']))>0.0051: raise ValueError('annual correction mismatch')
    f=pd.read_csv(run/'team_forecast.csv').set_index('team')
    ranks=pd.read_csv(run/'rank_distribution.csv').pivot(index='team',columns='rank',values='probability')
    if not f.index.is_unique or len(public['teams'])!=len(f) or set(f.index)!=set(t['team'] for t in public['teams']): raise ValueError('team set mismatch')
    for t in public['teams']:
        for dest,src in [('win','win_probability'),('seed','seed_probability'),('first_day_win','first_day_win_probability'),('second_day_win','second_day_win_probability'),('expected_rank','expected_rank'),('mean_sec','mean_sec'),('p5_sec','p5_sec'),('p50_sec','p50_sec'),('p95_sec','p95_sec')]:
            if abs(t[dest]-f.loc[t['team'],src])>(0.051 if dest.endswith('_sec') else 0.00000051): raise ValueError('forecast value mismatch: '+dest)
        if not np.allclose(t['rank_distribution'],ranks.loc[t['team']],atol=0.00000051,rtol=0): raise ValueError('rank distribution mismatch')
    p=pd.read_csv(profiles)
    if not p.year.eq(2027).all() or not p.grade.between(1,4).all(): raise ValueError('invalid profile year or grade')
    p['identity']=person_key(p); p=p.set_index('identity',verify_integrity=True)
    prob=pd.read_csv(run/'lineup_probabilities.csv').set_index('identity',verify_integrity=True)
    if set(prob.index)!=set(p.index) or len(p)!=meta['candidate_count']: raise ValueError('candidate mismatch')
    c=pd.read_csv(run/'corrections.csv').query('year == 2027').copy()
    c['annual_sec']=float(meta['annual_correction_sec']); c['predicted_sec']=c[['base_sec','individual_sec','team_sec','annual_sec']].sum(axis=1,min_count=4)
    if len(c)!=len(p)*10 or set(c.identity)!=set(p.index) or c.duplicated(['identity','section']).any() or not np.isfinite(c.predicted_sec).all(): raise ValueError('incomplete corrections')
    if not c.groupby('identity').section.agg(lambda v:set(v)==set(LEGS)).all(): raise ValueError('missing legs')
    if (run/'candidate_predictions.csv').exists():
        saved=pd.read_csv(run/'candidate_predictions.csv'); z=c.merge(saved,on=['identity','section'],validate='one_to_one',suffixes=('_calc','_saved'))
        if len(z)!=len(c) or len(saved)!=len(c) or not np.allclose(z.predicted_sec_calc,z.predicted_sec_saved,atol=1e-8,rtol=0): raise ValueError('saved candidate times mismatch')
    c['rank']=c.groupby('section').predicted_sec.rank(method='min').astype(int)
    hist=history_rows(processed); players=[]; lookup={}
    for ident,row in prob.iterrows():
        profile=p.loc[ident]; tid=TEAM_META[row.team][0]; pid=slug(tid,row['name'],2027-int(profile.grade))
        if row.team!=profile.team or (row.team,row['name']) in lookup: raise ValueError('ambiguous player')
        lookup[(row.team,row['name'])]=pid
        d=c[c.identity==ident].sort_values('section'); legs=[]
        for v in d.itertuples():
            legs.append({'section':int(v.section),'predicted_sec':float(v.predicted_sec),'rank':int(v.rank),'probability':float(row[f'leg_{v.section}']),**{k:float(getattr(v,k)) for k in ['base_sec','individual_sec','team_sec','annual_sec']}})
        if not 0<=row.start_probability<=1+1e-12 or not all(0<=v['probability']<=1+1e-12 for v in legs) or not math.isclose(sum(v['probability'] for v in legs),float(row.start_probability),abs_tol=1e-9): raise ValueError('invalid marginal')
        players.append({'id':pid,'team_id':tid,'name':str(row['name']),'grade':int(profile.grade),'start_probability':float(row.start_probability),'legs':legs,'pb':{k:number(profile['pb_'+k]) for k in ['5000_sec','10000_sec','half_sec']},'history':hist.get(ident,[])})
    by_id={x['id']:x for x in players}
    if len(by_id)!=len(players): raise ValueError('duplicate public ID')
    maps=pd.read_csv(run/'map_lineups.csv'); teams=[]
    for t in public['teams']:
        name=t['team']; tid,short,color=TEAM_META[name]; order=[]
        group=maps[maps.team==name].sort_values('section'); roster=[p for p in players if p['team_id']==tid]
        if group.section.tolist()!=LEGS or group.name.duplicated().any(): raise ValueError('invalid MAP')
        for i in LEGS:
            if not math.isclose(sum(p['legs'][i-1]['probability'] for p in roster),1,abs_tol=1e-9): raise ValueError('invalid team marginals')
        for r in group.itertuples():
            pid=lookup[(name,r.name)]; leg=by_id[pid]['legs'][r.section-1]
            if not math.isclose(leg['predicted_sec'],r.predicted_sec,abs_tol=1e-8,rel_tol=0) or not math.isclose(leg['probability'],r.probability,abs_tol=1e-9): raise ValueError('MAP mismatch')
            order.append({'section':int(r.section),'player_id':pid})
        teams.append({'id':tid,'team':name,'short':short,'color':color,'lineup':order})
    digest=hashlib.sha256(raw).hexdigest(); header={'schema':2,'forecast_sha256':digest}
    out={ 'teams':{**header,'teams':teams},'players':{**header,'players':players} }
    for k,s in [('teams',TEAM_SCHEMA),('players',PLAYER_SCHEMA)]: validate(out[k],{'schema':int,'forecast_sha256':str,k:[s]})
    return out

def main():
    a=argparse.ArgumentParser(description=__doc__); a.add_argument('--run',type=Path,required=True); a.add_argument('--profiles',type=Path,required=True); a.add_argument('--processed',type=Path,required=True); a.add_argument('--forecast',type=Path,required=True); a.add_argument('--output',type=Path,required=True); a.add_argument('--approved-player-data',action='store_true'); args=a.parse_args()
    if not args.approved_player_data: a.error('explicit --approved-player-data is required')
    out=export(args.run,args.profiles,args.processed,args.forecast); args.output.mkdir(parents=True,exist_ok=True)
    for k,v in out.items(): (args.output/(k+'.json')).write_text(json.dumps(v,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n',encoding='utf-8')

if __name__=='__main__': main()
