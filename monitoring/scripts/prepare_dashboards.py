"""Adapt the catalog dashboards to standalone Docker instead of Kubernetes."""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1] / 'grafana/dashboards'
(ROOT / '11003.json').unlink(missing_ok=True)
for ident, uid, title in [(1860, 'prz6-host', '01 Linux host — Node Exporter Full'), (11600, 'prz6-containers', '02 Containers — Docker Container'), (9628, 'prz6-postgres', '03 PostgreSQL — Database')]:
    file = ROOT / f'{ident}.json'
    data = json.loads(file.read_text())
    data.update(id=None, uid=uid, title=title, version=1, refresh='15s', time={'from':'now-15m','to':'now'})
    data.pop('__inputs', None)
    data['tags'] = ['practice6', 'catalog-' + str(ident)]
    # The PostgreSQL template originally assumes Helm/Kubernetes labels.
    def patch(value):
        if isinstance(value, dict):
            for k, v in list(value.items()):
                if k == 'datasource' and (v is None or isinstance(v, str) and (v.startswith('$') or v.lower() == 'prometheus')):
                    value[k] = {'type':'prometheus','uid':'prometheus'}
                else:
                    value[k] = patch(v)
            if value.get('type') == 'singlestat':
                value['type'] = 'stat'
                value['fieldConfig'] = {'defaults': {'unit':value.get('format','none')}, 'overrides':[]}
                value['options'] = {'reduceOptions':{'calcs':['lastNotNull'],'fields':'','values':False},'orientation':'auto','textMode':'auto','colorMode':'value','graphMode':'none'}
            if value.get('type') == 'graph':
                value['type'] = 'timeseries'
                value['fieldConfig'] = {'defaults':{'unit':(value.get('yaxes') or [{}])[0].get('format','short')},'overrides':[]}
                value['options'] = {'legend':{'displayMode':'list','placement':'bottom'},'tooltip':{'mode':'multi','sort':'none'}}
            return value
        if isinstance(value, list):
            return [patch(x) for x in value]
        if isinstance(value, str) and ident == 9628:
            value = re.sub(r'(?:release|kubernetes_namespace)\s*=~?\s*"\$(?:release|namespace)"\s*,?\s*', '', value)
            value = value.replace(',}', '}').replace('{,', '{')
            value = value.replace(' != 0','').replace(' !=0','')
            return value
        return value
    data = patch(data)
    variables = data.get('templating', {}).get('list', [])
    variables[:] = [v for v in variables if v['name'] not in ['namespace','release','Prod','NonProd']]
    for v in variables:
        name=v['name']
        if v.get('type') == 'datasource':
            v['current']={'selected':True,'text':'Prometheus','value':'prometheus'}
        elif name == 'interval':
            v['current']={'text':'1m','value':'1m'}
        elif name == 'job':
            val='node' if ident==1860 else 'cadvisor'
            v['current']={'text':val,'value':val,'selected':True}
        elif name == 'node':
            val='devops-runner' if ident==1860 else 'cadvisor:8080'
            v['current']={'text':val,'value':val,'selected':True}
        elif name == 'instance':
            v['query']='label_values(pg_up{job="postgres"}, instance)'
            v['regex']=''
            v['current']={'text':'postgres-exporter:9187','value':'postgres-exporter:9187','selected':True}
        elif name == 'datname':
            v['query']='label_values(pg_stat_database_numbackends{job="postgres"}, datname)'
            v['current']={'text':'appdb','value':'appdb','selected':True}
        elif name == 'mode':
            v['includeAll']=True;v['allValue']='.*';v['current']={'text':'All','value':'$__all'}
        elif name == 'nodename':
            v['current']={'text':'docker-desktop','value':'docker-desktop','selected':True}
        v.pop('options',None)
        if v.get('type') == 'query':v['refresh']=1
    if ident==9628:
        def change_panel(obj):
            if isinstance(obj,dict):
                for t in obj.get('targets',[]):
                    if str(t.get('expr','')).startswith('pg_static'):
                        t['expr']='pg_up{job="postgres",instance="$instance"}'
                        obj['title']='PostgreSQL доступна'
                        obj.setdefault('fieldConfig',{}).setdefault('defaults',{})['unit']='bool_on_off'
                for x in obj.values():change_panel(x)
            elif isinstance(obj,list):
                for x in obj:change_panel(x)
        change_panel(data)
    file.write_text(json.dumps(data,ensure_ascii=False,indent=2))
print('Catalog dashboards prepared: 1860, 11600 (correct Docker ID), 9628')
