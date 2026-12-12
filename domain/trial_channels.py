"""核对查询渠道的在用时段和课程能力，过时的试听海报不参与招生。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('course', 'surface', 'audience', 'published', 'pause_at', 'version_note')
TABLE = 'trial_channels'


def values_for(conn, body):
    values = {
        'course': read(body, 'course', 'code'),
        'surface': read(body, 'surface', 'choice:display:newsletter:counter'),
        'audience': read(body, 'audience', 'choice:adult:all'),
        'published': read(body, 'published', 'int:0:1000000'),
        'pause_at': read(body, 'pause_at', 'int:1:1000000'),
        'version_note': read(body, 'version_note', 'text'),
    }
    require(conn, 'clinic_classes', values['course'], live=True)
    if values['published']>=values['pause_at']:
        raise BusinessError('Published channel requires a positive operating interval')
    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM trial_channels_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO trial_channels_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO trial_channels(code, course, surface, audience, published, pause_at, version_note) VALUES (?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE trial_channels SET course=?, surface=?, audience=?, published=?, pause_at=?, version_note=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE trial_channels SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM trial_channels WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'course': 'code', 'surface': 'choice:display:newsletter:counter', 'audience': 'choice:adult:all', 'published': 'int:0:1000000', 'pause_at': 'int:1:1000000', 'version_note': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain.clinic_classes import evaluate as admission
    route = require(conn,TABLE,read(body,'code','code'))
    at = read(body,'at','int:0:1000000')
    live = admission(conn,{'code':route['course'],'at':at},role)
    if route['withdrawn'] or not route['published']<=at<route['pause_at'] or live['status']!='seats_open':
        return {'status':'not_promotable','reason':live['status'] if live['status']!='seats_open' else 'channel_closed'}
    return {'status':'promotable','remaining':live['remaining'],'skill':live['skill'],
            'class_revision':live['class_revision'],'channel_revision':route['revision'],'surface':route['surface']}
