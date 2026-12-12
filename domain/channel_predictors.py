"""在实时招生条件内按成熟 CTR 和试听后报名概率进行排序，稀疏候选使用先验。"""
import json
import math
from runtime.errors import BusinessError
from runtime.records import active, expect, pick, read, require, rows, terms


FIELDS = ('skill', 'minimum_n', 'click_alpha', 'click_beta', 'enroll_alpha', 'enroll_beta', 'window', 'owner')
TABLE = 'channel_predictors'


def values_for(conn, body):
    values = {
        'skill': read(body, 'skill', 'choice:wheel:chain:care'),
        'minimum_n': read(body, 'minimum_n', 'int:1:1000'),
        'click_alpha': read(body, 'click_alpha', 'int:1:100'),
        'click_beta': read(body, 'click_beta', 'int:1:100'),
        'enroll_alpha': read(body, 'enroll_alpha', 'int:1:100'),
        'enroll_beta': read(body, 'enroll_beta', 'int:1:100'),
        'window': read(body, 'window', 'int:1:10000'),
        'owner': read(body, 'owner', 'text'),
    }

    return values


def current(conn, body, role):
    """Return the current record, including explicit withdrawal state."""
    return require(conn, TABLE, read(body, 'code', 'code'))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM channel_predictors_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        "INSERT INTO channel_predictors_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)",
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
        'INSERT INTO channel_predictors(code, skill, minimum_n, click_alpha, click_beta, enroll_alpha, enroll_beta, window, owner) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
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
        'UPDATE channel_predictors SET skill=?, minimum_n=?, click_alpha=?, click_beta=?, enroll_alpha=?, enroll_beta=?, window=?, owner=?, revision=revision+1 WHERE code=?',
        (*(values[name] for name in FIELDS), previous['code']),
    )
    return remember(conn, previous['code'], role, 'revised')


def withdraw(conn, body, role):
    expect(body, ('code', 'if_revision'))
    previous = checked_revision(conn, body)
    conn.execute(
        'UPDATE channel_predictors SET withdrawn=1, revision=revision+1 WHERE code=?',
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
    matches = rows(conn, f'SELECT * FROM channel_predictors WHERE {where_sql} ORDER BY code LIMIT ?', (*values, limit + 1))
    return {'items': matches[:limit], 'next': matches[limit-1]['code'] if len(matches) > limit else None}


def values_for_filter(column, body):
    policies = {'skill': 'choice:wheel:chain:care', 'minimum_n': 'int:1:1000', 'click_alpha': 'int:1:100', 'click_beta': 'int:1:100', 'enroll_alpha': 'int:1:100', 'enroll_beta': 'int:1:100', 'window': 'int:1:10000', 'owner': 'text'}
    return read(body, column, policies[column])


def evaluate(conn, body, role):
    from domain import trial_channels,trial_attendance
    model = require(conn,TABLE,read(body,'code','code'),live=True)
    at = read(body,'at','int:0:1000000')
    recommendations,blocked = [],[]
    for route in rows(conn,"""SELECT t.* FROM trial_channels t JOIN clinic_classes c ON c.code=t.course
           WHERE c.skill=? AND t.withdrawn=0 ORDER BY t.code""",(model['skill'],)):
        current = trial_channels.evaluate(conn,{'code':route['code'],'at':at},role)
        if current['status']!='promotable':
            blocked.append({'channel':route['code'],'reason':current['reason']})
            continue
        report = trial_attendance.evaluate(conn,{'channel':route['code'],'at':at,'lag':model['window']},role)
        mature = report['exposures']>=model['minimum_n']
        n,k,c = (report[key] if mature else 0 for key in ('exposures','clicks','enrollments'))
        ctr = (model['click_alpha']+k)/(model['click_alpha']+model['click_beta']+n)
        cvr = (model['enroll_alpha']+c)/(model['enroll_alpha']+model['enroll_beta']+k)
        recommendations.append({'channel':route['code'],'mature':mature,'ctr':round(ctr,7),'cvr':round(cvr,7),
                 'score':round(ctr*cvr,7),'class_revision':current['class_revision'],'remaining':current['remaining']})
    recommendations.sort(key=lambda row:(-row['score'],row['channel']))
    return {'status':'can_promote' if recommendations else 'no_open_classes','recommendations':recommendations,
            'blocked':blocked,'model_version':model['revision']}
