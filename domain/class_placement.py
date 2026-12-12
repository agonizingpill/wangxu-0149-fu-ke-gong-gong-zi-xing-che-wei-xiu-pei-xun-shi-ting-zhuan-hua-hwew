"""报名关门前签名人数不足开班人数时，占住小班补贴或邻班座位暂排地点；凑齐后定班退还。"""
import json

from runtime.errors import BusinessError
from runtime.records import expect, pick, read, require, rows

TABLE = 'class_placements'
FALLBACK = 'placement_fallbacks'
FALLBACK_FIELDS = ('subsidies', 'neighbor_class', 'neighbor_seats')


def attributed(conn, code, cutoff):
    """归因人数：报名关门前签名的学员数，同学员重复签名只算一次。"""
    row = conn.execute(
        """SELECT COUNT(DISTINCT learner) AS n FROM trial_attendance
        WHERE course=? AND withdrawn=0 AND state='signed' AND signed_at<?""",
        (code, cutoff),
    ).fetchone()
    return row['n']


def reconciliation(conn, code, cutoff):
    """与柜台签单对账：归因人数必须等于截止前签名的人数。"""
    sheets = conn.execute(
        "SELECT COUNT(*) AS n FROM trial_attendance WHERE course=? AND withdrawn=0 AND state='signed'",
        (code,),
    ).fetchone()['n']
    late = conn.execute(
        "SELECT COUNT(*) AS n FROM trial_attendance WHERE course=? AND withdrawn=0 AND state='signed' AND signed_at>=?",
        (code, cutoff),
    ).fetchone()['n']
    return {'sheets': sheets, 'attributed': attributed(conn, code, cutoff), 'after_close': late}


def register_fallback(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code', *FALLBACK_FIELDS))
    require(conn, 'clinic_classes', code, live=True)
    if pick(conn, FALLBACK, code):
        raise BusinessError('Existing code has its own revision history', code='duplicate_code')
    neighbor = read(body, 'neighbor_class', 'code')
    if neighbor == code:
        raise BusinessError('Neighbor class must differ from the placed class', 400, code='invalid_field')
    require(conn, 'clinic_classes', neighbor, live=True)
    values = {
        'subsidies': read(body, 'subsidies', 'int:0:100'),
        'neighbor_class': neighbor,
        'neighbor_seats': read(body, 'neighbor_seats', 'int:0:1000'),
    }
    conn.execute(
        'INSERT INTO placement_fallbacks(code, subsidies, neighbor_class, neighbor_seats) VALUES (?, ?, ?, ?)',
        (code, *(values[name] for name in FALLBACK_FIELDS)),
    )
    return pick(conn, FALLBACK, code)


def fallback_status(conn, body, role):
    return require(conn, FALLBACK, read(body, 'code', 'code'))


def remember(conn, code, role, action):
    item = require(conn, TABLE, code)
    snapshot = json.dumps(item, ensure_ascii=False, sort_keys=True)
    conn.execute(
        'INSERT INTO class_placements_revisions(code, revision, actor_role, action, snapshot) VALUES (?,?,?,?,?)',
        (code, item['revision'], role, action, snapshot),
    )
    return item


def room_for(conn, course, location, fallback):
    if location == 'home':
        return course['room']
    neighbor = require(conn, 'clinic_classes', fallback['neighbor_class'])
    return neighbor['room']


def view(conn, row):
    course = require(conn, 'clinic_classes', row['code'])
    fallback = pick(conn, FALLBACK, row['code'])
    final = row['status'] == 'final'
    location = row['final_location'] if final else row['location']
    result = {
        'code': row['code'],
        'status': row['status'],
        'headcount': row['final_headcount'] if final else attributed(conn, row['code'], course['cutoff']),
        'location': location,
        'room': room_for(conn, course, location, fallback),
        'tentative_location': row['location'],
        'hold': {'kind': row['hold_kind'], 'seats': row['hold_seats']},
        'released': bool(row['released']),
    }
    if fallback:
        result['fallback'] = {
            'subsidies_left': fallback['subsidies'],
            'neighbor_class': fallback['neighbor_class'],
            'neighbor_seats_left': fallback['neighbor_seats'],
        }
    return result


def tentative(conn, body, role):
    code = read(body, 'code', 'code')
    policy = read(body, 'policy', 'choice:subsidy_first:merge_first', default='subsidy_first')
    expect(body, ('code', 'policy'))
    course = require(conn, 'clinic_classes', code, live=True)
    existing = pick(conn, TABLE, code)
    if existing:
        return view(conn, existing)
    headcount = attributed(conn, code, course['cutoff'])
    if headcount >= course['capacity']:
        location, hold_kind, hold_seats = 'home', 'none', 0
    else:
        fallback = pick(conn, FALLBACK, code)
        if fallback is None:
            raise BusinessError('Register subsidy and neighbor options before scheduling', code='missing_fallback')
        order = ('subsidy', 'seats') if policy == 'subsidy_first' else ('seats', 'subsidy')
        location, hold_kind, hold_seats = None, None, 0
        for option in order:
            if option == 'subsidy' and fallback['subsidies'] >= 1:
                conn.execute('UPDATE placement_fallbacks SET subsidies=subsidies-1 WHERE code=?', (code,))
                location, hold_kind = 'home', 'subsidy'
                break
            if option == 'seats' and fallback['neighbor_seats'] >= headcount:
                conn.execute('UPDATE placement_fallbacks SET neighbor_seats=neighbor_seats-? WHERE code=?', (headcount, code))
                location, hold_kind, hold_seats = 'neighbor', 'seats', headcount
                break
        if hold_kind is None:
            raise BusinessError('Remaining subsidy and neighbor seats cannot hold this class', code='insufficient_fallback')
    conn.execute(
        'INSERT INTO class_placements(code, status, headcount, location, hold_kind, hold_seats) VALUES (?,?,?,?,?,?)',
        (code, 'tentative', headcount, location, hold_kind, hold_seats),
    )
    remember(conn, code, role, 'tentative')
    result = view(conn, require(conn, TABLE, code))
    result['reconciliation'] = reconciliation(conn, code, course['cutoff'])
    return result


def current(conn, body, role):
    row = pick(conn, TABLE, read(body, 'code', 'code'))
    if row is None:
        raise BusinessError('Class has no placement yet', 404, code='missing_placement')
    return view(conn, row)


def receipt(conn, row):
    result = {
        'code': row['code'],
        'status': 'final',
        'headcount': row['final_headcount'],
        'final_location': row['final_location'],
        'tentative_location': row['location'],
        'released': {
            'kind': row['hold_kind'] if row['released'] else 'none',
            'seats': row['hold_seats'] if row['released'] and row['hold_kind'] == 'seats' else 0,
        },
    }
    fallback = pick(conn, FALLBACK, row['code'])
    if fallback:
        result['fallback'] = {
            'subsidies_left': fallback['subsidies'],
            'neighbor_class': fallback['neighbor_class'],
            'neighbor_seats_left': fallback['neighbor_seats'],
        }
    return result


def finalize(conn, body, role):
    code = read(body, 'code', 'code')
    expect(body, ('code',))
    course = require(conn, 'clinic_classes', code, live=True)
    row = pick(conn, TABLE, code)
    if row is None:
        raise BusinessError('Schedule the class tentatively before finalizing', code='missing_placement')
    if row['status'] == 'final':
        return receipt(conn, row)
    headcount = attributed(conn, code, course['cutoff'])
    full = headcount >= course['capacity']
    final_location = 'home' if full else row['location']
    release = full and row['hold_kind'] != 'none'
    if release:
        if row['hold_kind'] == 'subsidy':
            conn.execute('UPDATE placement_fallbacks SET subsidies=subsidies+1 WHERE code=?', (code,))
        else:
            conn.execute('UPDATE placement_fallbacks SET neighbor_seats=neighbor_seats+? WHERE code=?', (row['hold_seats'], code))
    conn.execute(
        """UPDATE class_placements SET status='final', final_headcount=?, final_location=?,
        released=?, revision=revision+1 WHERE code=?""",
        (headcount, final_location, int(release), code),
    )
    remember(conn, code, role, 'final')
    return receipt(conn, require(conn, TABLE, code))


def revisions(conn, body, role):
    item = current(conn, body, role)
    records = rows(conn, """SELECT revision, actor_role, action, recorded_at, snapshot
        FROM class_placements_revisions WHERE code=? ORDER BY revision DESC""", (item['code'],))
    for row in records:
        row['snapshot'] = json.loads(row['snapshot'])
    return {'code': item['code'], 'revisions': records}
