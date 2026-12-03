import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from hakone_app.public_players import PLAYER_SCHEMA, TEAM_SCHEMA, export, validate

ROOT = Path(__file__).resolve().parents[1]


def check_payload(forecast, teams, players):
    digest = hashlib.sha256(forecast.read_bytes()).hexdigest()
    f = json.loads(forecast.read_text())
    t = json.loads(teams.read_text())
    p = json.loads(players.read_text())
    validate(t, {'schema': int, 'forecast_sha256': str, 'teams': [TEAM_SCHEMA]})
    validate(p, {'schema': int, 'forecast_sha256': str, 'players': [PLAYER_SCHEMA]})
    assert t['schema'] == p['schema'] == 2
    assert t['forecast_sha256'] == p['forecast_sha256'] == digest
    assert len(p['players']) == f['run']['candidate_count']
    assert set(x['team'] for x in t['teams']) == set(x['team'] for x in f['teams'])
    people = {x['id']: x for x in p['players']}
    assert len(people) == len(p['players'])
    for x in people.values():
        assert 1 <= x['grade'] <= 4
        assert [l['section'] for l in x['legs']] == list(range(1,11))
        assert x['id'].startswith('p-')
        assert 0 <= x['start_probability'] <= 1+1e-12
        assert sum(l['probability'] for l in x['legs']) == pytest.approx(x['start_probability'], abs=1e-9)
        for l in x['legs']:
            assert 0 <= l['probability'] <= 1+1e-12
            assert l['predicted_sec'] == pytest.approx(sum(l[k] for k in ['base_sec','individual_sec','team_sec','annual_sec']), abs=1e-8, rel=0)
        for h in x['history']:
            assert 2020 <= h['year'] < 2027 and 1 <= h['section'] <= 10 and h['time_sec'] > 0
    for i in range(10):
        times = np.array([p['legs'][i]['predicted_sec'] for p in people.values()])
        expected = np.searchsorted(np.sort(times), times, side='left')+1
        np.testing.assert_array_equal(expected, [p['legs'][i]['rank'] for p in people.values()])
    for team in t['teams']:
        roster = [p for p in people.values() if p['team_id']==team['id']]
        order = team['lineup']
        assert [r['section'] for r in order] == list(range(1,11))
        assert len(set(r['player_id'] for r in order)) == 10
        assert all(people[r['player_id']]['team_id']==team['id'] for r in order)
        assert sum(p['start_probability'] for p in roster) == pytest.approx(10, abs=1e-8)
        for i in range(10):
            assert sum(p['legs'][i]['probability'] for p in roster) == pytest.approx(1, abs=1e-8)
    for team in f['teams']:
        assert team['win'] == pytest.approx(team['rank_distribution'][0], abs=1e-6)
        assert team['seed'] == pytest.approx(sum(team['rank_distribution'][:10]), abs=1e-5)
    return t,p


def test_published_payload():
    d=ROOT/'web/public/data'
    check_payload(d/'forecast.json',d/'teams.json',d/'players.json')


def test_strict_player_schema():
    d=ROOT/'web/public/data'
    p=json.loads((d/'players.json').read_text())['players'][0]
    validate(p,PLAYER_SCHEMA)
    for key in ['identity','source_url','high_school','extra']:
        bad={**p,key:'forbidden'}
        with pytest.raises(ValueError): validate(bad,PLAYER_SCHEMA)
    p['legs'][0]['source_url']='forbidden'
    with pytest.raises(ValueError): validate(p,PLAYER_SCHEMA)


def test_source_reexport_if_available():
    """Private source check, enabled explicitly with HAKONE_TEST_RUN etc."""
    import os
    run=os.getenv('HAKONE_TEST_RUN')
    if not run:
        pytest.skip('private run not supplied')
    d=ROOT/'web/public/data'
    expected=export(Path(run),Path(os.environ['HAKONE_TEST_PROFILES']),Path(os.environ['HAKONE_TEST_PROCESSED']),d/'forecast.json')
    for k in ('teams','players'):
        assert json.loads((d/(k+'.json')).read_text())==expected[k]
