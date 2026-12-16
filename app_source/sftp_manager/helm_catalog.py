"""Artifact Hub public catalog and Helm command helpers."""
import json
from .version import APP_VERSION
from urllib.request import urlopen, Request
from urllib.parse import urlencode, quote

def api(path, params=None):
    url='https://artifacthub.io/api/v1/'+path
    if params: url+='?'+urlencode(params)
    with urlopen(Request(url,headers={'Accept':'application/json','User-Agent':'SFTP-Manager/'+APP_VERSION}),timeout=12) as response:
        raw=response.read(4*1024*1024+1)
    if len(raw)>4*1024*1024: raise ValueError('Catalog response too large')
    return json.loads(raw)

def search(term):
    return api('packages/search',{'ts_query_web':term,'kind':0,'limit':30}).get('packages',[])

def detail(package):
    return api('packages/helm/'+quote(package['repository']['name'],safe='')+'/'+quote(package['name'],safe=''))

def helm_args(context,*args):
    if not context: raise ValueError('Test cluster connection first')
    return ['helm','--kube-context='+context,*args]
