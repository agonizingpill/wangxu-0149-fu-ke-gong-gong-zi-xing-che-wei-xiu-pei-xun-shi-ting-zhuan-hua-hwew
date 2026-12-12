"""班级尚可纳入新人且在报名关门前时，给招生服务提供候选供给。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('skill', 'level', 'starts', 'cutoff', 'capacity', 'reserved', 'room')
TABLE = 'clinic_classes'


def values_for(conn, body):
    values = {
        'skill': read(body, 'skill', 'choice:wheel:chain:care'),
        'level': read(body, 'level', 'int:1:3'),
        'starts': read(body, 'starts', 'int:0:1000000'),
        'cutoff': read(body, 'cutoff', 'int:0:1000000'),
        'capacity': read(body, 'capacity', 'int:1:1000'),
        'reserved': read(body, 'reserved', 'int:0:1000'),
        'room': read(body, 'room', 'text'),
    }
    if values['cutoff']>=values['starts'] or values['reserved']>values['capacity']:
        raise BusinessError('Class admission window contradicts teaching schedule')
    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM clinic_classes_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO clinic_classes_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO clinic_classes(code, skill, level, starts, cutoff, capacity, reserved, room) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE clinic_classes SET skill=?, level=?, starts=?, cutoff=?, capacity=?, reserved=?, room=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE clinic_classes SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM clinic_classes WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'skill': 'choice:wheel:chain:care', 'level': 'int:1:3', 'starts': 'int:0:1000000', 'cutoff': 'int:0:1000000', 'capacity': 'int:1:1000', 'reserved': 'int:0:1000', 'room': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    course = require(conn,TABLE,read(body,'code','code'))
    at = read(body,'at','int:0:1000000')
    seats = course['capacity']-course['reserved']
    if course['withdrawn'] or at>=course['cutoff']:
        return {'status':'registration_closed','remaining':0}
    return {'status':'seats_open' if seats else 'full','remaining':seats,
            'skill':course['skill'],'level':course['level'],'class_revision':course['revision']}
