"""Measure a verified local retained prefix. Cached history never permits skipping steps."""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3

import myravant_journal as j


def record(repo, directory, history):
    repo, folder, history = (Path(x).resolve() for x in (repo, directory, history))
    if (folder.is_relative_to(repo) or history.is_relative_to(repo)
            or history.is_relative_to(folder)):
        raise ValueError('Use separate external evidence and history')
    env = dict(os.environ, PYTHONUTF8='1', PYTEST_ADDOPTS='')
    with j.lock(folder, True):
        identity = j.identify(repo, folder, env)
        state, tip = j.validate(folder/'journal.json', identity)
        final = folder/'verification.json'
        complete = j.present(final)
        if complete and j.regular(final).read_bytes() != j.encode(j.assemble(state, tip)):
            raise ValueError('Final assembly changed')
        rows = state['receipts']
        costs = [(r['step']['argv'][1], r['step']['elapsed_seconds'],
                  sum((folder/name).stat().st_size for name in r['hashes'])) for r in rows]
        attempts = sum(s['elapsed_seconds'] for s in state['failures'])
        pending = state['pending']
        if identity != j.identify(repo, folder, env):
            raise ValueError('Unstable measurement')
    history.mkdir(parents=True, exist_ok=True)
    path = history/'retained.sqlite3'
    if j.present(path):
        j.regular(path)
    # A repeated snapshot replaces exactly one run. Never double count its prefix.
    run = j.digest(j.encode(identity))
    head = identity['source']['head']
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS observations('
                   'run TEXT PRIMARY KEY, head TEXT, count INTEGER, tip TEXT, complete INTEGER, '
                   'failures INTEGER, failure_seconds REAL, costs TEXT)')
        prior = db.execute('SELECT count,tip,complete,failures FROM observations WHERE run=?',
                           (run,)).fetchone()
        if prior:
            n, pin, assembled, failures = prior
            if (n > len(rows) or (n and rows[n-1]['digest'] != pin)
                    or (assembled and not complete) or failures > len(state['failures'])):
                raise ValueError('Regression against saved prefix')
        db.execute('INSERT OR REPLACE INTO observations VALUES(?,?,?,?,?,?,?,?)',
                   (run, head, len(rows), tip, int(complete), len(state['failures']), attempts,
                    json.dumps(costs, allow_nan=False)))
    done = len(rows)
    remaining = identity['jobs'][done:]
    return dict(head=head, run=run, tip=tip, completed=done, assembled=complete,
                successful_seconds=sum(t for _, t, _ in costs), output_bytes=sum(b for _, _, b in costs),
                slowest=sorted(costs, key=lambda row: (-row[1], row[0]))[:5],
                recorded_failures=len(state['failures']), failed_seconds=attempts,
                pending=pending, next_command=remaining[0][0] if remaining else None,
                certified=False, limits=['Unreceipted worker time and environment setup excluded.',
                                         'No model usage or accepted throughput measurement.'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory')
    parser.add_argument('--history', required=True)
    args = parser.parse_args()
    print(json.dumps(record(j.dev.ROOT, args.directory, args.history), indent=2))
