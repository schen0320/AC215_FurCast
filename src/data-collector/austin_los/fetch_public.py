"""Acquire fresh Austin snapshots into a NEW directory; never overwrite frozen data.

Usage: python fetch_public.py --out snapshots/2026-10-15
No Kaggle downloads; users obtain those files after reviewing competition rules.
"""
import argparse,datetime,hashlib,json,urllib.parse,urllib.request
import os
import time
from urllib.error import HTTPError, URLError
from pathlib import Path

def get(url):
    headers = {'User-Agent': 'FurCast-AC215/0.1'}
    if os.getenv('SOCRATA_APP_TOKEN'):
        headers['X-App-Token'] = os.environ['SOCRATA_APP_TOKEN']
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=55) as r:
                return r.read()
        except (HTTPError, URLError, TimeoutError) as error:
            if isinstance(error, HTTPError) and error.code not in (429, 500, 502, 503, 504):
                raise
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def download_rows(base, count, page_size=10000):
    """Stable ordering and bounded requests; caller checks source version afterwards."""
    rows = []
    for offset in range(0, count, page_size):
        limit = min(page_size, count - offset)
        url = base + '?' + urllib.parse.urlencode({'$limit': limit, '$offset': offset, '$order': ':id'})
        page = json.loads(get(url))
        if not isinstance(page, list) or len(page) != limit:
            raise RuntimeError('Truncated or changed source snapshot')
        rows.extend(page)
    return rows

def main(argv=None):
    p=argparse.ArgumentParser();p.add_argument('--out',required=True)
    p.add_argument('--datasets', nargs='+', choices=['wter-evkm','9t4d-g238','pyqf-r2dc','gsvs-ypi7'],
                   default=['wter-evkm','9t4d-g238','pyqf-r2dc','gsvs-ypi7'])
    args=p.parse_args(argv)
    root=Path(args.out)
    if root.exists():raise SystemExit('Use a new output directory to preserve existing snapshots.')
    root.mkdir(parents=True)
    manifest=[]
    try:
        for rid in args.datasets:
            meta_url=f'https://data.austintexas.gov/api/views/{rid}.json'
            before=get(meta_url);metadata=json.loads(before)
            base=f'https://data.austintexas.gov/resource/{rid}.json'
            count_url=base+'?'+urllib.parse.urlencode({'$select':'count(*)'})
            count=int(json.loads(get(count_url))[0]['count'])
            url=base
            rows=download_rows(base,count)
            raw=json.dumps(rows,sort_keys=True,separators=(',',':')).encode()
            after=json.loads(get(meta_url));count_after=int(json.loads(get(count_url))[0]['count'])
            if len(rows)!=count or count!=count_after or metadata.get('rowsUpdatedAt')!=after.get('rowsUpdatedAt'):
                raise RuntimeError(f'{rid}: snapshot changed or truncated. Retain prior files; retry in a new directory.')
            (root/f'{rid}.json').write_bytes(raw);(root/f'{rid}_metadata.json').write_bytes(before)
            manifest.append({'dataset_id':rid,'url':url,'count':count,'sha256':hashlib.sha256(raw).hexdigest(),
                'bytes':len(raw),'retrieved_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
                'rowsUpdatedAt':metadata.get('rowsUpdatedAt'),'licenseId':metadata.get('licenseId')})
            print(rid,count,'rows')
        (root/'manifest.json').write_text(json.dumps({'complete':True,'tables':manifest},indent=2))
    except Exception as e:
        (root/'manifest.json').write_text(json.dumps({'complete':False,'tables':manifest,'error':str(e)},indent=2))
        raise

if __name__=='__main__':main()
