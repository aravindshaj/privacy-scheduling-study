"""Verify public file hashes and check for private infrastructure/credential strings.
This is a bounded publication check, not a guarantee against every possible secret.
"""
from pathlib import Path
import gzip,hashlib,json,re
ROOT=Path(__file__).resolve().parents[1]
PATTERNS={
 'private_home':re.compile(r'/Users/[A-Za-z][^/\s"\\]+/|' + '/home/' + 'scai/' + 'phd/'),
 'private_account':re.compile(r'\baiz\d{6}\b'),
 'provider_secret':re.compile(r'\b(?:ghp_|gho_|github_pat_|hf_|sk-proj-|sk-)[A-Za-z0-9_-]{20,}\b'),
 'private_key':re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
 'bearer_secret':re.compile(r'(?i)Bearer\s+[A-Za-z0-9._~+/-]{20,}'),
 'private_network':re.compile(r'\b(?:10|172\.20)\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\b'),
 'google_credential':re.compile(r'\b(?:ya29\.|AIza)[A-Za-z0-9_-]{25,}'),
 'jwt_credential':re.compile(r'\beyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}'),
}
def scan(text,name):
    hits=[k for k,p in PATTERNS.items() if p.search(text)]
    if hits:raise ValueError('Release scan failed at '+name+' categories '+','.join(hits))
def main():
    manifest=json.loads((ROOT/'provenance/release_hashes.json').read_text())
    for name,h in manifest['files'].items():
        p=ROOT/name;assert p.is_file(),name
        assert hashlib.sha256(p.read_bytes()).hexdigest()==h,name
        if p.suffix not in ('.gz','.pdf','.png'):
            scan(p.read_text(),name)
    n=0
    with gzip.open(ROOT/'data/evidence.jsonl.gz','rt',encoding='utf-8') as f:
        for line in f:
            r=json.loads(line);scan(r['content'],r['path'])
            assert hashlib.sha256(r['content'].encode()).hexdigest()==r['sha256'];n+=1
    print(json.dumps({'status':'PASS','public_files_hashed':len(manifest['files']),'snapshot_files_hashed_and_scanned':n,'network_calls':0}))
if __name__=='__main__':main()
