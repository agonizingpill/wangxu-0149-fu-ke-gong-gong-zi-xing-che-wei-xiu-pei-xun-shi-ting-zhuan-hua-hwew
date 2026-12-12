"""按同学员和试听群次去重曝光，成熟详情点击才进入分母；跨群次保留不同观察。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('channel', 'learner', 'seen', 'detail_at', 'group_key', 'consent', 'source_id')
TABLE = 'learner_impressions'


def values_for(conn, body):
    values = {
        'channel': read(body, 'channel', 'code'),
        'learner': read(body, 'learner', 'code'),
        'seen': read(body, 'seen', 'int:0:1000000'),
        'detail_at': read(body, 'detail_at', 'int:0:1000000'),
        'group_key': read(body, 'group_key', 'code'),
        'consent': read(body, 'consent', 'flag'),
        'source_id': read(body, 'source_id', 'code'),
    }
    require(conn, 'trial_channels', values['channel'], live=True)

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM learner_impressions_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO learner_impressions_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO learner_impressions(code, channel, learner, seen, detail_at, group_key, consent, source_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE learner_impressions SET channel=?, learner=?, seen=?, detail_at=?, group_key=?, consent=?, source_id=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE learner_impressions SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM learner_impressions WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'channel': 'code', 'learner': 'code', 'seen': 'int:0:1000000', 'detail_at': 'int:0:1000000', 'group_key': 'code', 'consent': 'flag', 'source_id': 'code'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    channel = read(body,'channel','code')
    require(conn,'trial_channels',channel)
    at = read(body,'at','int:0:1000000')
    lag = read(body,'lag','int:1:10000')
    included,dirty,seen = [],[],set()
    items = rows(conn,"""SELECT * FROM learner_impressions WHERE channel=? AND withdrawn=0
        AND seen<=? ORDER BY seen,code""",(channel,at))
    revoked = {(item['learner'],item['group_key']) for item in items if not item['consent']}
    for item in items:
        identity = (item['learner'],item['group_key'])
        if identity in revoked:
            continue
        if identity in seen:
            dirty.append({'code':item['code'],'reason':'duplicate_learner_group'})
            continue
        if item['detail_at'] and not item['seen']<=item['detail_at']<=item['seen']+lag:
            dirty.append({'code':item['code'],'reason':'invalid_detail_clock'})
            continue
        seen.add(identity)
        clock = item['detail_at'] or item['seen']
        if at<clock+lag:
            continue
        included.append({'impression':item['code'],'learner':item['learner'],
                        'detail':item['detail_at'] or None,'impression_revision':item['revision']})
    return {'status':'matured','impressions':included,'excluded':dirty,'n':len(included),
            'clicks':sum(row['detail'] is not None for row in included)}
