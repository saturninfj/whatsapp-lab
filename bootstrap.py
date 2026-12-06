#!/usr/bin/env python3
"""Installer stdlib untuk paket latihan. Tidak menjalankan konektor WhatsApp."""
from __future__ import annotations
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

FILES = ('.gitignore', 'mulai.py', 'bisnis.json', 'README.md', 'TECHNICAL.md', 'bootstrap.py', 'test_starter.py',
         'tools/waha-lab/waha_case.py', 'tools/waha-lab/selfchat_runner.py',
         'tools/waha-lab/test_selfchat_runner.py', 'tools/waha-lab/test_waha_case.py',
         'tools/waha-lab/K01.json', 'tools/waha-lab/requirements.txt', 'tools/waha-lab/README.md')
MARKER = '.lab-install.json'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def remote_files(repo, revision):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
        raise ValueError('Nama repo tidak valid.')
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('Pakai commit lengkap 40 karakter, bukan cabang yang berubah.')
    url = f'https://codeload.github.com/{repo}/zip/{revision}'
    with urllib.request.urlopen(url, timeout=30) as response:
        archive = response.read(10_000_001)
    if len(archive) > 10_000_000:
        raise ValueError('Arsip melebihi batas ukuran latihan.')
    result = {}
    with zipfile.ZipFile(io.BytesIO(archive)) as source:
        # Never extract archive paths. Only known files are read into fixed paths.
        roots = {name.split('/')[0] for name in source.namelist()}
        if len(roots) != 1:
            raise ValueError('Struktur arsip tidak sesuai.')
        prefix = next(iter(roots)) + '/'
        for name in FILES:
            info = source.getinfo(prefix + name)
            if info.file_size > 1_000_000 or (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('File arsip tidak sesuai.')
            result[name] = source.read(info)
    return result


def local_files(source):
    root = Path(source).resolve()
    return {name: (root / name).read_bytes() for name in FILES}


def install(files, destination, origin):
    destination = Path(destination).expanduser().absolute()
    if destination.is_symlink():
        raise ValueError('Folder tujuan tidak boleh berupa symlink.')
    hashes = {name: digest(data) for name, data in files.items()}
    if destination.exists():
        marker = destination / MARKER
        if not marker.is_file() or marker.is_symlink():
            raise ValueError(f'Folder {destination} sudah ada dan bukan instalasi latihan ini; pilih folder lain.')
        old = json.loads(marker.read_text(encoding='utf-8'))
        if old.get('format') != 'whatsapp-lab-v1':
            raise ValueError('Penanda instalasi tidak cocok.')
        # Re-run of the same release is safe; we never overwrite user changes.
        if old.get('sha256') != hashes:
            raise ValueError('Versi berbeda. Pilih folder baru supaya perubahan lo tidak tertimpa.')
        for name in FILES:
            target = destination / name
            internal_parents = [destination.joinpath(*Path(name).parts[:index]) for index in range(1, len(Path(name).parts))]
            if target.is_symlink() or any(p.is_symlink() for p in internal_parents):
                raise ValueError('Symlink di dalam instalasi ditolak.')
            if not target.is_file():
                raise ValueError(f'File {name} hilang. Pilih folder baru untuk memasang ulang.')
            if name != 'bisnis.json' and digest(target.read_bytes()) != hashes[name]:
                raise ValueError(f'File {name} sudah diedit. Perubahan lo dipertahankan; pilih folder baru.')
        print(f'Latihan sudah tersedia di {destination}; isian usaha lo dipertahankan.')
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.whatsapp-lab-', dir=destination.parent))
    try:
        for name, data in files.items():
            target = stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        (stage / MARKER).write_text(json.dumps({'format': 'whatsapp-lab-v1', 'origin': origin, 'sha256': hashes}, indent=2) + '\n', encoding='utf-8')
        # Existing nonempty targets are never replaced; rename also fails if another install wins.
        if destination.exists():
            raise ValueError('Folder tujuan dibuat proses lain; tidak ditimpa.')
        stage.rename(destination)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    print(f'Latihan dipasang di {destination}. Tidak ada paket Python tambahan atau sambungan WhatsApp yang dipasang.')
    return destination


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', help='repo publik owner/name')
    parser.add_argument('--revision', help='commit lengkap 40 karakter')
    parser.add_argument('--source', help='folder sumber lokal untuk tes/paket ZIP')
    parser.add_argument('--destination', default=str(Path.home() / 'whatsapp-lab'))
    parser.add_argument('--no-start', action='store_true')
    args = parser.parse_args(argv)
    try:
        if sys.version_info < (3, 10):
            raise ValueError('Butuh Python 3.10 atau lebih baru.')
        if args.source:
            files = local_files(args.source)
            origin = 'local-package'
        else:
            if not args.repo or not args.revision:
                raise ValueError('Isi --repo dan --revision, atau --source untuk paket lokal.')
            files = remote_files(args.repo, args.revision)
            origin = f'{args.repo}@{args.revision}'
        destination = install(files, args.destination, origin)
        print(f'Untuk mengisi usaha: cd "{destination}" lalu python3 mulai.py --atur')
        if not args.no_start:
            return subprocess.call([sys.executable, str(destination / 'mulai.py')], cwd=destination)
        return 0
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        print(f'Pemasangan dihentikan: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
