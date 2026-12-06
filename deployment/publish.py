"""Build and publish the checked-out, merged frontend from the local PC."""
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
import deploy

def run(*args, **kwargs):
    return subprocess.run(args, cwd=deploy.ROOT, check=True, **kwargs)

def git(*args):
    return run('git', *args, stdout=subprocess.PIPE, text=True).stdout.strip()

def main():
    if git('branch', '--show-current') != 'main':
        raise RuntimeError('Switch to the merged main branch before publishing')
    if git('status', '--porcelain', '--untracked-files=all', '--', 'client'):
        raise RuntimeError('Commit frontend changes before publishing')
    run('git', 'fetch', 'origin', 'main')
    if git('rev-parse', 'HEAD') != git('rev-parse', 'FETCH_HEAD'):
        raise RuntimeError('Local main must match the merged GitHub main branch')
    current = deploy.ssh('status')['current']
    if not current:
        raise RuntimeError('Complete the one-time publishing setup first')
    deploy.health(current)
    with tempfile.TemporaryDirectory(prefix='study-build-') as work:
        snapshot = Path(work) / 'source.zip'
        run('git', 'archive', '--format=zip', '--output=' + str(snapshot), 'HEAD', 'client')
        with zipfile.ZipFile(snapshot) as bundle:
            bundle.extractall(work)
        release = deploy.build(Path(work) / 'client')
    tool = str(Path(__file__).with_name('deploy.py'))
    run(sys.executable, tool, 'upload', release)
    run(sys.executable, tool, 'deploy', release)

if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError, OSError, ValueError) as error:
        print('Publishing stopped: ' + str(error), file=sys.stderr)
        sys.exit(1)
