"""Windows-only release client. Python standard library + existing Node/OpenSSH."""
import argparse
import datetime
import functools
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request
import uuid
import zipfile

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / '.deployment'
KEY = Path.home() / '.ssh' / 'study-deploy' / 'id_ed25519'
KNOWN = KEY.parent / 'known_hosts'
SITE = 'study.cyberbx.co.uk'
# Use the endpoint already pinned during setup, without placing its address in Git.
HOST = os.environ.get('STUDY_DEPLOY_HOST') or (
    KNOWN.read_text(encoding='ascii').split(None, 1)[0] if KNOWN.is_file() else SITE
)
ID = r'[0-9]{8}T[0-9]{6}Z-[a-f0-9]{12}'

def ssh(command, archive=None):
    if not KEY.is_file() or not KNOWN.is_file():
        raise RuntimeError('Prepare the PC key and pin the root-verified server host key first')
    args = ['ssh.exe', '-F', 'NUL', '-T', '-p', '22', '-i', str(KEY),
            '-o', 'IdentitiesOnly=yes', '-o', 'IdentityAgent=none',
            '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
            '-o', 'UserKnownHostsFile=' + str(KNOWN).replace('\\', '/'),
            '-o', 'GlobalKnownHostsFile=NUL', '-o', 'HostKeyAlgorithms=ssh-ed25519',
            '-o', 'ClearAllForwardings=yes', '-o', 'ConnectTimeout=10',
            '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=2',
            'study-deploy@' + HOST, command]
    if archive:
        with archive.open('rb') as stream:
            result = subprocess.run(args, stdin=stream, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, timeout=210)
    else:
        result = subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=30)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors='replace'))
    return json.loads(result.stdout)

def build(client=None):
    client = client if client is not None else ROOT / 'client'
    env = os.environ.copy()
    env['GENERATE_SOURCEMAP'] = 'false'
    release = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:12]
    env['REACT_APP_RELEASE_ID'] = release
    env['REACT_APP_VERSION'] = json.loads((client / 'package.json').read_text(encoding='utf-8'))['version']
    subprocess.run(['npm.cmd', 'ci', '--no-audit', '--no-fund'], cwd=client, check=True)
    subprocess.run(['npm.cmd', 'run', 'build'], cwd=client, env=env, check=True)
    dest = OUT / release
    shutil.copytree(client / 'build', dest)
    (dest / '__release.json').write_text(json.dumps({'release': release, 'site': SITE}), encoding='utf-8')
    archive = OUT / (release + '.zip')
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
        for file in sorted(dest.rglob('*')):
            if file.is_symlink():
                raise RuntimeError('Symlink in frontend build')
            if file.is_file():
                z.write(file, file.relative_to(dest).as_posix())
    print(release)
    return release

class Preview(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # Blocks the hardcoded live API, WebSockets, forms and embedded remote content.
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'none'; form-action 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'")
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def do_GET(self):
        if self.path.split('?')[0].startswith('/api'):
            self.send_error(503, 'Local preview has no API access')
            return
        if not Path(self.translate_path(self.path)).exists() and '.' not in self.path.rsplit('/', 1)[-1]:
            self.path = '/index.html'
        super().do_GET()

def health(release, base='https://' + SITE):
    # Never follow redirects to another service, login page or fallback origin.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    for path in ['/__release.json', '/index.html', '/asset-manifest.json']:
        req = urllib.request.Request(base + path + '?health=' + uuid.uuid4().hex,
                                     headers={'Cache-Control': 'no-cache'})
        with opener.open(req, timeout=15) as response:
            body = response.read(2 * 1024 * 1024)
            if response.status != 200:
                raise RuntimeError('HTTP health check failed')
        if path == '/__release.json' and json.loads(body) != {'release': release, 'site': SITE}:
            raise RuntimeError('Wrong release served')
        if path == '/index.html' and b'<html' not in body.lower():
            raise RuntimeError('Invalid HTML')
        if path == '/asset-manifest.json':
            assets = json.loads(body).get('entrypoints', [])
            if not assets:
                raise RuntimeError('No entrypoint assets')
            for asset in assets:
                if not re.fullmatch(r'static/[a-zA-Z0-9_./-]+', asset) or '..' in asset:
                    raise RuntimeError('Unexpected asset URL')
                with opener.open(base + '/' + asset, timeout=15) as response:
                    if response.status != 200 or 'text/html' in response.headers.get('Content-Type', ''):
                        raise RuntimeError('Asset health check failed')
    print('Health passed: ' + release)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['build', 'preview', 'health', 'pin-host', 'status', 'upload', 'initialize', 'deploy', 'rollback'])
    parser.add_argument('value', nargs='?')
    parser.add_argument('--local', action='store_true', help='Check loopback preview instead of HTTPS')
    args = parser.parse_args()
    if os.name != 'nt':
        raise RuntimeError('Run this client on the Windows PC only')
    if args.action == 'build':
        build()
        return
    if args.action == 'pin-host':
        public = Path(args.value).read_text().strip().split()
        if len(public) < 2 or public[0] != 'ssh-ed25519' or not re.fullmatch(r'[A-Za-z0-9+/=]+', public[1]):
            raise RuntimeError('Expected the Ed25519 public host key from your trusted root session')
        if KNOWN.exists():
            raise RuntimeError('Host pin exists; review any rotation manually')
        KNOWN.write_text(HOST + ' ' + ' '.join(public[:2]) + '\n', encoding='ascii')
        subprocess.run(['ssh-keygen.exe', '-lf', str(KNOWN)], check=True)
        return
    if args.action == 'status':
        print(json.dumps(ssh('status'), indent=2))
        return
    if args.action == 'rollback':
        old = ssh('status')
        if not old['previous']:
            raise RuntimeError('No previous build')
        result = ssh('rollback ' + old['current'])
        health(result['current'])
        return
    release = args.value or ''
    if not re.fullmatch(ID, release):
        raise RuntimeError('Supply the release ID printed by build')
    if args.action == 'preview':
        folder = OUT / release
        if not (folder / 'index.html').is_file():
            raise RuntimeError('Build not found')
        handler = functools.partial(Preview, directory=str(folder))
        print('Preview: http://127.0.0.1:4173 (API blocked). Ctrl+C to stop.', flush=True)
        http.server.ThreadingHTTPServer(('127.0.0.1', 4173), handler).serve_forever()
    elif args.action == 'health':
        health(release, 'http://127.0.0.1:4173' if args.local else 'https://' + SITE)
    elif args.action == 'upload':
        archive = OUT / (release + '.zip')
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        print(ssh(f'upload {release} {digest} {archive.stat().st_size}', archive))
    elif args.action == 'initialize':
        if ssh('status')['current'] is not None:
            raise RuntimeError('Already initialized; use deploy')
        print(ssh('activate ' + release))
        print('Initial pointer set. Traffic integration remains a separate root action.')
    elif args.action == 'deploy':
        old = ssh('status')
        if not old['current']:
            raise RuntimeError('Initialize and verify a baseline before production deployment')
        if old['current'] == release:
            raise RuntimeError('Already current')
        # Upload separately so the exact previewed artifact is what gets activated.
        try:
            ssh('activate ' + release)
            health(release)
        except Exception:
            # Also handles an ambiguous activation response after a network interruption.
            now = ssh('status')
            if now['current'] == release:
                restored = ssh('rollback ' + release)
                print('Restored previous build: ' + restored['current'])
                health(restored['current'])
            else:
                print('Current pointer differs; no automatic rollback performed.')
            raise

if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as error:
        print('ERROR: ' + str(error), file=sys.stderr)
        sys.exit(1)
