"""Bind locally prepared sources to the exact rendered task batch."""
import hashlib
import json
from pathlib import Path


def checksum(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def hashes(files):
    return {key: checksum(path) for key, path in files.items()}


def verify_prepared(doc, pdf, text):
    files = dict(docx=doc, pdf=pdf, text=text)
    actual = hashes(files)
    if actual != json.loads((text.parent / 'inputs.json').read_text()):
        raise ValueError('Source version mismatch. Prepare this revision again.')
    return actual


def snapshot(doc, pdf, text, plan):
    files = dict(docx=doc, pdf=pdf, text=text, plan=plan)
    expected = verify_prepared(doc, pdf, text)
    expected['plan'] = checksum(plan)
    return dict(paths={k: str(v.absolute()) for k, v in files.items()}, hashes=expected)


def bind(folder, record):
    # Absolute paths stay in the private sidecar. Never include them in jobs.
    record['batch'] = hashes({n: folder / n for n in ('packets.json', 'review.json')})
    with (folder / 'sources.json').open('x') as stream:
        json.dump(record, stream)


def verify(folder, *, current=None, pdf=None, text=None, expected_packet=None):
    record = json.loads((folder / 'sources.json').read_text())
    paths = {k: Path(v) for k, v in record['paths'].items()}
    if set(paths) != {'docx', 'pdf', 'text', 'plan'} or any(not p.is_absolute() for p in paths.values()):
        raise ValueError('Incomplete source binding')
    if current is not None:
        text = current / 'numbered.txt'
    for key, p in [('text', text), ('pdf', pdf)]:
        if p is not None and not p.samefile(paths[key]):
            raise ValueError('Different input selected')
    if snapshot(paths['docx'], paths['pdf'], paths['text'], paths['plan'])['hashes'] != record['hashes']:
        raise ValueError('Inputs changed. Rebuild the batch.')
    if expected_packet is not None and record['batch']['packets.json'] != expected_packet:
        raise ValueError('Packet version changed during preflight')
    if record['batch'] != hashes({n: folder / n for n in ('packets.json', 'review.json')}):
        raise ValueError('Rendered batch changed')
    return record['hashes']
