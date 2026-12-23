"""Exercise real Grafana -> Mattermost delivery, always restarting the database."""
import json
from pathlib import Path
import time
import manage as lab


def posts(token):
    data, _ = lab.mm('/channels/' + lab.STATE['MM_CHANNEL_ID'] + '/posts?per_page=100', token=token)
    return list(data['posts'].values())


def text(post):
    attachments = post.get('props', {}).get('attachments', [])
    return post.get('message', '') + '\n' + '\n'.join(str(a.get(k, '')) for a in attachments for k in ['title', 'text', 'fallback'])


def find_new(token, before, predicate, seconds=150):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        for post in posts(token):
            if post['id'] not in before and predicate(text(post)):
                return post
        time.sleep(3)
    raise RuntimeError('Expected Mattermost notification was not delivered')


def main():
    lab.load()
    lab.verify()
    token = lab.mm_login()
    initial = {p['id'] for p in posts(token)}
    payload = {'receivers': [{'name': 'Mattermost', 'grafana_managed_receiver_configs': [{'name': 'Mattermost', 'type': 'slack', 'uid': 'mattermost', 'settings': {'url': lab.STATE['MATTERMOST_WEBHOOK_URL'], 'username': 'Grafana'}, 'disableResolveMessage': False}]}]}
    response = lab.graf('/api/alertmanager/grafana/config/api/v1/receivers/test', 'POST', payload)
    if response['receivers'][0]['grafana_managed_receiver_configs'][0]['status'] != 'ok':
        raise RuntimeError('Grafana contact-point test failed')
    test = find_new(token, initial, lambda s: 'TestAlert' in s or 'Notification test' in s)
    print('Grafana test notification received.', flush=True)
    before = {p['id'] for p in posts(token)}
    started = time.monotonic()
    firing = None
    try:
        print('Stopping application PostgreSQL (Mattermost DB stays running).', flush=True)
        lab.command(['docker', 'stop', 'devops-practices-db-1'])
        firing = find_new(token, before, lambda s: 'PostgresDown' in s and 'firing' in s.lower(), 150)
        seconds_to_fire = round(time.monotonic() - started, 1)
        print('Firing notification received after ' + str(seconds_to_fire) + ' seconds.', flush=True)
        if seconds_to_fire > 120:
            raise RuntimeError('Alert delivery exceeded the two-minute requirement')
    finally:
        lab.command(['docker', 'start', 'devops-practices-db-1'])
        print('Application PostgreSQL restarted.', flush=True)
    resolved = find_new(token, before | {firing['id']}, lambda s: 'PostgresDown' in s and 'resolved' in s.lower(), 180)
    lab.verify()
    report = {'result': 'PASSED', 'test_post_id': test['id'], 'firing_post_id': firing['id'], 'resolved_post_id': resolved['id'], 'seconds_to_fire': seconds_to_fire, 'database_restarted': True, 'test': text(test), 'firing': text(firing), 'resolved': text(resolved)}
    lab.REPORTS.mkdir(exist_ok=True)
    (lab.REPORTS / 'alert-demo.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    (lab.PRIVATE / 'alert-demo.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print('PASSED: real Test, Firing and Resolved notifications are in Mattermost.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(lab.mask(str(exc)))
        raise SystemExit(1)
