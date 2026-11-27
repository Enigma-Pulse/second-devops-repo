import json, os, subprocess, urllib.request
from html.parser import HTMLParser
from pathlib import Path
class Items(HTMLParser):
    def __init__(self):
        super().__init__(); self.rows=[]; self.current=None
    def handle_starttag(self, tag, attrs):
        a=dict(attrs)
        if tag=='li' and 'data-id' in a: self.current={'id':int(a['data-id']),'name':''}
    def handle_data(self, data):
        if self.current is not None: self.current['name']+=data
    def handle_endtag(self, tag):
        if tag=='li' and self.current is not None: self.rows.append(self.current); self.current=None
out=Path('artifacts');out.mkdir(exist_ok=True)
try:
    base='http://127.0.0.1:'+os.environ.get('APP_PORT','8080')
    def get(path):
        with urllib.request.urlopen(base+path,timeout=10) as response: return response.read().decode()
    assert get('/health')=='ok', 'Health check failed'
    raw=subprocess.check_output(['docker','compose','exec','-T','db','sh','-c', 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "SELECT json_agg(t) FROM (SELECT id,name FROM items ORDER BY id) t;"'],text=True)
    db=json.loads(raw);api=json.loads(get('/api/items')); page=Items();page.feed(get('/'))
    assert db, 'Seed data missing'
    assert db==api==page.rows, 'Database, API and rendered page differ'
    report=f'# Stack test: PASSED\n\nDatabase connection: OK\n\nDB = API = HTML: {len(db)} records\n'
    print(report);(out/'test-report.md').write_text(report)
except Exception as exc:
    (out/'test-report.md').write_text('# Stack test: FAILED\n\n'+str(exc)+'\n');raise
