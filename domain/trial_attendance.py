"""对每个成熟点击按同课程、学员和事件窗口连接试听与报名，最多记一个正式转化。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('impression', 'course', 'learner', 'walkin_at', 'signed_at', 'event_tag', 'state')
TABLE = 'trial_attendance'


def values_for(conn, body):
    values = {
        'impression': read(body, 'impression', 'code'),
        'course': read(body, 'course', 'code'),
        'learner': read(body, 'learner', 'code'),
        'walkin_at': read(body, 'walkin_at', 'int:0:1000000'),
        'signed_at': read(body, 'signed_at', 'int:0:1000000'),
        'event_tag': read(body, 'event_tag', 'code'),
        'state': read(body, 'state', 'choice:walkin:signed:withdrawn'),
    }
    require(conn, 'learner_impressions', values['impression'], live=True)
    require(conn, 'clinic_classes', values['course'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM trial_attendance_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO trial_attendance_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
        (code, item['revision'], role, action, snapshot),
    )
    return item


def register(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code', *FIELDS))
    if pick(conn, TABLE, code):
        raise BusinessError('Existing code has its own revision history', code='duplicate_code')
    values = values_for(conn, body)
    conn.execute(
        'INSERT INTO trial_attendance(code, impression, course, learner, walkin_at, signed_at, event_tag, state) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (code, *(values[name] for name in FIELDS)),
    )
    return remember(conn, code, role, 'registered')


def checked_revision(conn, body):
    code = read(body, 'code', 'code')
    previous = require(conn, TABLE, code, live=True)
    expected = read(body, 'if_revision', 'int:1:1000000000')
    if expected != previous['revision']:
        raise BusinessError('Revision moved, refresh before changing this record', code='stale_revision')
    return previous


def revise(conn, body, role):
    expect(body, ('code', 'if_revision', *FIELDS))
    previous = checked_revision(conn, body)
    values = values_for(conn, {**previous, **body})
    if all(previous[name] == values[name] for name in FIELDS):
        return previous
    conn.execute(
        'UPDATE trial_attendance SET impression=?, course=?, learner=?, walkin_at=?, signed_at=?, event_tag=?, state=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE trial_attendance SET withdrawn=1, revision=revision+1 WHERE code=?',
        (previous['code'],),
    )
    return remember(conn, previous['code'], role, 'withdrawn')


def browse(conn, body, role):
    limit = read(body, 'limit', 'int:1:100', default=30)
    cursor = read(body, 'after', 'code', default=None)
    where = ['withdrawn=0']
    values = []
    if cursor is not None:
        where.append('code > ?')
        values.append(cursor)
    for column in FIELDS:
        if column in body:
            where.append(column + '=?')
            values.append(values_for_filter(column, body))
    expect(body, ('limit', 'after', *FIELDS))
    where_sql = ' AND '.join(where)
    matches = rows(conn, f'SELECT * FROM trial_attendance WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'impression': 'code', 'course': 'code', 'learner': 'code', 'walkin_at': 'int:0:1000000', 'signed_at': 'int:0:1000000', 'event_tag': 'code', 'state': 'choice:walkin:signed:withdrawn'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain.learner_impressions import evaluate as mature
    channel = require(conn,'trial_channels',read(body,'channel','code'))
    at = read(body,'at','int:0:1000000'); lag = read(body,'lag','int:1:10000')
    cohort = mature(conn,{'channel':channel['code'],'at':at,'lag':lag},role)
    alternatives = rows(conn, 'SELECT code FROM trial_channels WHERE course=? AND withdrawn=0', (channel['course'],))
    sessions = {}
    for route in alternatives:
        group = mature(conn,{'channel':route['code'],'at':at,'lag':lag},role)
        for touch in group['impressions']:
            if touch['detail'] is not None:
                sessions[touch['impression']] = (route['code'],touch)
    counted, excluded, enrolled_learners = {},{},set()
    for event in rows(conn,"""SELECT * FROM trial_attendance WHERE course=? AND withdrawn=0 AND signed_at<=?
            ORDER BY signed_at,code""",(channel['course'],at)):
        if event['state']!='signed' or event['impression'] not in sessions:
            continue
        origin, observed = sessions[event['impression']]
        if event['learner']!=observed['learner']:
            excluded[event['code']] = 'learner_mismatch'
        elif not observed['detail']<=event['walkin_at']<=event['signed_at']<=observed['detail']+lag:
            excluded[event['code']] = 'outside_trial_sequence'
        elif event['learner'] in enrolled_learners:
            excluded[event['code']] = 'duplicate_enrollment'
        else:
            enrolled_learners.add(event['learner'])
            if origin==channel['code']:
                counted[event['impression']] = event['code']
    return {'status':'attributed','exposures':cohort['n'],'clicks':cohort['clicks'],'enrollments':len(counted),
            'pairs':counted,'excluded':excluded,'dirty_impressions':cohort['excluded']}
