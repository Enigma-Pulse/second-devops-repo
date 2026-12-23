"""Local setup, validation and verification for the observability lab."""
import base64
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
PRIVATE = Path.home() / '.local/share/devops-practice6'
STATE_FILE = PRIVATE / 'state.json'
REPORTS = ROOT / 'monitoring/reports'
ENV_FILE = ROOT / 'monitoring/.env'
STATE = {}


def save():
    PRIVATE.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(PRIVATE, 0o700)
    STATE_FILE.write_text(json.dumps(STATE, ensure_ascii=False, indent=2))
    STATE_FILE.chmod(0o600)


def load():
    global STATE
    if STATE_FILE.exists():
        STATE = json.loads(STATE_FILE.read_text())


def mask(text):
    for key, value in STATE.items():
        if any(word in key for word in ['PASSWORD', 'WEBHOOK', 'TOKEN']) and isinstance(value, str) and value:
            text = text.replace(value, '***')
    return text


def command(args, data=None):
    result = subprocess.run(args, input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise RuntimeError(mask(result.stdout.decode(errors='replace')[-5000:] + result.stderr.decode(errors='replace')[-7000:]))
    return result.stdout


def compose(which, *args):
    file = 'dependencies/docker-compose.mattermost.yml' if which == 'mattermost' else 'monitoring/docker-compose.monitoring.yml'
    return command(['docker', 'compose', '--env-file', str(ENV_FILE), '-f', file] + list(args))


def http(url, method='GET', payload=None, token=None, grafana=False):
    headers = {}
    if payload is not None:
        payload = json.dumps(payload).encode()
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    if grafana:
        headers['Authorization'] = 'Basic ' + base64.b64encode(('admin:' + STATE['GRAFANA_PASSWORD']).encode()).decode()
    req = urllib.request.Request(url, data=payload, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=25) as response:
        data = response.read()
        return (json.loads(data) if data and 'json' in response.headers.get('Content-Type', '') else data), response.headers


def mm(path, method='GET', payload=None, token=None):
    return http('http://127.0.0.1:8065/api/v4' + path, method, payload, token)


def graf(path, method='GET', payload=None):
    return http('http://127.0.0.1:3000' + path, method, payload, grafana=True)[0]


def wait(url, seconds=300):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            data, _ = http(url)
            if not isinstance(data, dict) or data.get('status', 'OK') == 'OK' or data.get('database') == 'ok':
                return data
        except Exception:
            pass
        time.sleep(3)
    raise RuntimeError('Service readiness timeout: ' + url)


def mm_login():
    _, headers = mm('/users/login', 'POST', {'login_id': 'student', 'password': STATE['MM_ADMIN_PASSWORD']})
    return headers['Token']


def write_env():
    ENV_FILE.parent.mkdir(exist_ok=True)
    keys = ['APP_NETWORK', 'APP_DB_HOST', 'APP_DB_NAME', 'GRAFANA_PASSWORD', 'PG_EXPORTER_PASSWORD', 'MM_DB_PASSWORD', 'MATTERMOST_WEBHOOK_URL']
    ENV_FILE.write_text(''.join(key + '=' + STATE.get(key, '') + '\n' for key in keys))
    ENV_FILE.chmod(0o600)


def query(expr):
    result, _ = http('http://127.0.0.1:9090/api/v1/query?' + urllib.parse.urlencode({'query': expr}))
    if result.get('status') != 'success':
        raise RuntimeError('Prometheus query failed: ' + expr)
    return result['data']['result']


def setup():
    for key in ['GRAFANA_PASSWORD', 'PG_EXPORTER_PASSWORD', 'MM_DB_PASSWORD']:
        STATE.setdefault(key, secrets.token_hex(16))
    STATE.setdefault('MM_ADMIN_PASSWORD', 'Dm6_' + secrets.token_hex(12) + '!')
    db = json.loads(command(['docker', 'inspect', 'devops-practices-db-1']))[0]
    app_env = dict(x.split('=', 1) for x in db['Config']['Env'] if '=' in x)
    STATE.update(APP_NETWORK=next(iter(db['NetworkSettings']['Networks'])), APP_DB_HOST='db', APP_DB_NAME=app_env.get('POSTGRES_DB', 'appdb'))
    STATE['APP_DB_ADMIN'] = app_env.get('POSTGRES_USER', 'app')
    save()
    command(['docker', 'start', 'devops-practices-db-1', 'devops-practices-app-1'])
    for _ in range(30):
        if subprocess.run(['docker', 'exec', 'devops-practices-db-1', 'pg_isready', '-U', STATE['APP_DB_ADMIN']], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            break
        time.sleep(2)
    password = STATE['PG_EXPORTER_PASSWORD']
    # A dedicated monitoring login; no access to application tables is granted.
    sql = f"""DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='exporter') THEN CREATE ROLE exporter; END IF; END $$;
ALTER ROLE exporter WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION PASSWORD '{password}';
ALTER ROLE exporter SET default_transaction_read_only=on;
GRANT CONNECT ON DATABASE {STATE['APP_DB_NAME']} TO exporter;
GRANT pg_read_all_stats TO exporter;
"""
    command(['docker', 'exec', '-i', 'devops-practices-db-1', 'psql', '-v', 'ON_ERROR_STOP=1', '-U', STATE['APP_DB_ADMIN'], '-d', STATE['APP_DB_NAME']], sql.encode())
    write_env()
    print('Starting Mattermost notification receiver.', flush=True)
    compose('mattermost', 'up', '-d', '--wait', '--wait-timeout', '240')
    wait('http://127.0.0.1:8065/api/v4/system/ping', 480)
    try:
        mm('/users', 'POST', {'email': 'student@example.test', 'username': 'student', 'password': STATE['MM_ADMIN_PASSWORD']})
    except urllib.error.HTTPError as exc:
        if exc.code != 400:
            raise
    token = mm_login()
    teams, _ = mm('/users/me/teams', token=token)
    team = next((t for t in teams if t['name'] == 'monitoring'), None)
    if not team:
        team, _ = mm('/teams', 'POST', {'name': 'monitoring', 'display_name': 'Мониторинг DevOps', 'type': 'I'}, token)
    channels, _ = mm('/users/me/teams/' + team['id'] + '/channels', token=token)
    channel = next((c for c in channels if c['name'] == 'ops-alerts'), None)
    if not channel:
        channel, _ = mm('/channels', 'POST', {'team_id': team['id'], 'name': 'ops-alerts', 'display_name': 'Оповещения мониторинга', 'type': 'O'}, token)
    hooks, _ = mm('/hooks/incoming', token=token)
    hook = next((h for h in hooks if h['channel_id'] == channel['id'] and h.get('display_name') == 'Grafana'), None)
    if not hook:
        hook, _ = mm('/hooks/incoming', 'POST', {'channel_id': channel['id'], 'display_name': 'Grafana', 'description': 'Практика 6: тревоги и восстановление'}, token)
    STATE['MATTERMOST_WEBHOOK_URL'] = 'http://mattermost:8065/hooks/' + hook['id']
    STATE['MM_CHANNEL_ID'] = channel['id']
    STATE['MM_HOOK_ID'] = hook['id']
    save()
    write_env()
    access = ROOT / 'monitoring/local-access.txt'
    access.write_text('Grafana: http://localhost:3000\nЛогин: admin\nПароль: ' + STATE['GRAFANA_PASSWORD'] + '\n\nMattermost: http://localhost:8065/monitoring/channels/ops-alerts\nЛогин: student\nПароль: ' + STATE['MM_ADMIN_PASSWORD'] + '\n')
    access.chmod(0o600)
    print('Receiver and read-only exporter role configured; credentials are stored locally.', flush=True)


def validate():
    write_env()
    compose('monitoring', 'config', '-q')
    cmd = ['docker', 'run', '--rm', '--entrypoint', '/bin/promtool', '-v', str(ROOT / 'monitoring/prometheus') + ':/etc/prometheus:ro', 'prom/prometheus:v2.53.0']
    print(command(cmd + ['check', 'config', '/etc/prometheus/prometheus.yml']).decode(), flush=True)
    for name in ['nodes.yml', 'containers.yml']:
        print(command(cmd + ['check', 'rules', '/etc/prometheus/alerts/' + name]).decode(), flush=True)


def deploy():
    write_env()
    validate()
    print('Starting observability stack.', flush=True)
    print(compose('monitoring', 'up', '-d', '--build', '--remove-orphans').decode(), flush=True)
    wait('http://127.0.0.1:9090/-/ready')
    wait('http://127.0.0.1:3000/api/health')
    verify()


def verify():
    REPORTS.mkdir(exist_ok=True)
    targets = []
    expected = {'devops-practices-app-1', 'devops-practices-db-1', 'prz6-mattermost', 'prz6-mattermost-db'}
    for _ in range(40):
        data, _ = http('http://127.0.0.1:9090/api/v1/targets')
        targets = data['data']['activeTargets']
        pg = query('pg_up{job="postgres"}')
        if len(targets) == 4 and all(t['health'] == 'up' for t in targets) and pg and pg[0]['value'][1] == '1':
            names = {v['metric']['name'] for v in query('count by (name) (container_memory_usage_bytes{name=~".+"})')}
            if expected <= names and query('node_cpu_seconds_total'):
                break
        time.sleep(3)
    else:
        errors = [{k: t.get(k) for k in ['health', 'lastError', 'labels']} for t in targets]
        raise RuntimeError('Targets or database not ready: ' + json.dumps(errors))
    dashboards = graf('/api/search?type=dash-db')
    if len(dashboards) < 3:
        raise RuntimeError('Expected three dashboards')
    required = ['node_cpu_seconds_total', 'node_memory_MemTotal_bytes', 'container_memory_usage_bytes{name=~".+"}', 'pg_stat_database_numbackends{datname="' + STATE['APP_DB_NAME'] + '"}']
    for expr in required:
        if not query(expr):
            raise RuntimeError('No live metric: ' + expr)
    containers = query('count by (name) (container_memory_usage_bytes{name=~".+"})')
    names = {v['metric']['name'] for v in containers}
    for name in ['devops-practices-app-1', 'devops-practices-db-1', 'prz6-mattermost', 'prz6-mattermost-db']:
        if name not in names:
            raise RuntimeError('cAdvisor cannot see required container: ' + name)
    privileges = command(['docker', 'exec', 'devops-practices-db-1', 'psql', '-U', STATE['APP_DB_ADMIN'], '-d', STATE['APP_DB_NAME'], '-Atc', "SELECT has_table_privilege('exporter','items','INSERT'), has_table_privilege('exporter','items','UPDATE'), has_table_privilege('exporter','items','DELETE');"]).decode().strip()
    if privileges != 'f|f|f':
        raise RuntimeError('Exporter has unexpected application write permissions')
    report = {'result': 'PASSED', 'targets': {t['labels']['job']: t['health'] for t in targets}, 'dashboards': [d['title'] for d in dashboards], 'containers': sorted(names), 'exporter_write_permissions': False, 'host_scope': 'Linux Docker host (Docker Desktop VM on macOS)', 'time': int(time.time())}
    (REPORTS / 'verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)


def status():
    write_env()
    print(compose('monitoring', 'ps').decode())
    print(compose('mattermost', 'ps').decode())


def main():
    os.umask(0o077)
    load()
    action = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if action == 'setup':
        setup()
    elif action == 'validate':
        validate()
    elif action == 'deploy':
        deploy()
    elif action == 'verify':
        verify()
    elif action == 'status':
        status()
    elif action == 'stop':
        write_env(); compose('monitoring', 'stop'); compose('mattermost', 'stop')
    else:
        raise RuntimeError('Unknown action: ' + action)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(mask(str(exc)), file=sys.stderr)
        sys.exit(1)
