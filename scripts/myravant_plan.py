"""Explain test selection and escalation. Never filters mandatory certification."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re
import time
import zlib

import myravant_assist as a
import myravant_batch as batch
import myravant_contracts as contracts
import myravant_index as idx
from myravant_impact import callers


def test_file(path):
    p = Path(path)
    return path.startswith('tests/') and p.suffix == '.py' and (
        p.name.startswith('test_') or p.name.endswith('_test.py'))


def route(work, paths=(), *, minimum='FAST', gaps=(), domains=()):
    reasons = set(work)
    if not reasons:
        raise ValueError('Declare the task purpose')
    for path in paths:
        reasons.add('implementation')
        if path.startswith(('schemas/', 'docs/decisions/', 'docs/doctrine/', '.github/')) or path == 'AGENTS.md':
            reasons.add('authority')
        if re.search(r'checkpoint|persist|restor|serializ|replay|journal|migration', path):
            reasons.add('persistence')
        if path in ('pyproject.toml', 'requirements-ci.txt', 'requirements-dev.txt'):
            reasons.add('release')
    if len(set(domains)) > 1:
        reasons.add('integration')
    return dict(batch.route(sorted(reasons), minimum=minimum, uncertain=bool(gaps)),
                unresolved=sorted(set(gaps)), domains=sorted(set(domains)),
                mandatory_certification='unchanged', authorized=False)


def score(selected, observed, universe):
    """Evaluate against an explicit reference set, not an implicit empty sample."""
    selected, observed, universe = map(set, (selected, observed, universe))
    if not observed or not selected | observed <= universe:
        raise ValueError('Missing or foreign reference sample')
    positive = len(selected & observed)
    misses = sorted(observed - selected)
    extras = sorted(selected - observed)
    negative = len(universe - selected - observed)
    return dict(true_positive=positive, true_negative=negative, false_negative=misses,
                false_positive=extras, false_negative_rate=len(misses)/len(observed),
                false_positive_rate=len(extras)/(negative+len(extras)) if negative+len(extras) else None)


def regressions(commit, *, count=24, repo=a.ROOT):
    """Tests edited alongside the same source. Bound training by a prior commit."""
    if not re.fullmatch('[a-f0-9]{40}', commit) or type(count) is not int or not 1 <= count <= 100:
        raise ValueError('Bounded pinned training prefix required')
    rows = a.dev.git(repo, 'log', '--first-parent', '--diff-merges=first-parent', '--no-renames',
                     '--format=@@%H', '--name-only', '-n', str(count), commit,
                     '--', 'src/', 'scripts/', 'tests/').decode()
    result = defaultdict(list)
    for patch in rows.split('@@')[1:]:
        rev, *files = patch.splitlines()
        tests = sorted(p for p in files if test_file(p))
        for name in files:
            if name.startswith(('src/', 'scripts/')) and tests:
                result[name].append((rev, tests))
    return result


class Planner:
    """One in-process inventory for a stationary checkout, sampled on each use."""
    def __init__(self, cache, *, training=None, repo=a.ROOT):
        self.repo = Path(repo)
        self.index = idx.inventory(cache, repo)
        self.names = a.tracked(repo)
        self.universe = {f for f in self.names if test_file(f)}
        catalog = a.read_json(a.source(repo, a.CATALOG, self.names))
        if type(catalog['version']) is not int or catalog['version'] != 1:
            raise ValueError('Unsupported feedback catalog')
        self.routes = catalog['routes']
        self.rows = a.read_json(a.source(repo, idx.REGISTER, self.names))['obligations']
        self.past = regressions(training, repo=repo) if training else {}
        self.training = training
        self.literal = defaultdict(set)
        self.loaders = defaultdict(set)
        read = a._module_reader(repo, self.names)
        for test in sorted(self.universe):
            text = read(test).decode('utf-8-sig')
            dynamic = re.search(r'\b(?:spec_from_file_location|SourceFileLoader|run_path|subprocess)\b', text)
            for name in re.findall(r'\b(?:tarrow-[\w-]+|generated-worksite|[\w.-]+\.py|myravant_\w+)\b', text):
                self.literal[name].add(test)
                if dynamic and name.endswith('.py'):
                    self.loaders[name].add(test)
        self.guard()

    def guard(self):
        if self.index['source'] != a.dev.context(self.repo):
            raise ValueError('Refresh stale planning inputs')

    def plan(self, paths, *, required=(), work=('focused',), minimum='STANDARD'):
        self.guard()
        paths = set(paths)
        if not paths:
            raise ValueError('Identify changed paths')
        tests, gaps, domains, links = defaultdict(set), set(), set(), {}
        if self.index['gaps']:
            gaps.add('unresolved import or syntax')
        def add(test, reason):
            name = test.partition('::')[0]
            if name in self.universe:
                tests[name].add(reason)
            else:
                gaps.add('missing expected test: ' + name)
        for target in required:
            add(target, 'acceptance requirement ' + target)
            path, sep, node = target.partition('::')
            if sep:
                # Static presence is only a lead. The acceptance runner checks
                # the exact collected parameter IDs and skips on execution.
                blob = self.index['indexed'].get(path)
                symbol = node.split('::')[-1]
                if not blob or not any(k == 'definition' and name == symbol
                                       for k, name, *_ in json.loads(zlib.decompress(blob))):
                    gaps.add('unresolved acceptance node: ' + target)
        for name in sorted(paths):
            if name not in self.names:
                gaps.add('deleted or unknown source: ' + name)
                continue
            if name.endswith('/conftest.py') or name.endswith('/__init__.py'):
                gaps.add('collection or package boundary')
            if test_file(name):
                add(name, 'changed test')
            downstream = set(callers(name, self.index['edges']))
            for test in downstream & self.universe:
                add(test, 'reverse import: ' + name)
            # A dynamically loaded assessor can import several application
            # modules without the test importing any of them by name.
            for script in downstream | {name}:
                if script.startswith('scripts/'):
                    for test in self.loaders.get(Path(script).name, ()):
                        add(test, 'possible dynamic launcher ' + script + ' for ' + name)
                        gaps.add('verify indirect execution: ' + script)
            # Installed objectives are often assessed by a separate script
            # with no import edge back to the application under assessment.
            for locality, provider in contracts.BINDING_CLASSES.items():
                if contracts.path(provider) == name:
                    for test in self.literal[locality]:
                        add(test, 'installed locality ' + locality + ' for ' + name)
            for key in (Path(name).stem, Path(name).name):
                for test in self.literal[key]:
                    add(test, 'source or launcher reference: ' + name)
            for rev, prior in self.past.get(name, ()):
                for test in prior:
                    if test in self.universe:
                        add(test, 'co-change ' + rev)
            if name in self.index['indexed']:
                facts = json.loads(zlib.decompress(self.index['indexed'][name]))
                links[name] = {k: sorted({row[1] for row in facts if row[0] in idx.KINDS[k]})
                               for k in ('get_state_writers', 'get_persistence_impact', 'get_registrations')}
                if any(kind == 'dynamic' for kind, *_ in facts):
                    gaps.add('dynamic dispatch: ' + name)
                if name.startswith('src/') and links[name]['get_persistence_impact']:
                    gaps.add('persistence effects: ' + name)
                if name.startswith('src/') and links[name]['get_state_writers']:
                    gaps.add('state writer review: ' + name)
            elif not test_file(name):
                gaps.add('outside static graph: ' + name)
            for p in contracts.PROFILES:
                if name in contracts.sources(p):
                    domains.add(p.key)
                    add('tests/' + p.test, p.decision + ' reviewed owner and outcome')
                    for test in self.literal[p.locality]:
                        add(test, 'installed journey: ' + p.locality)
        for entry in self.routes:
            if paths.intersection(entry['sources'] + entry['tests']):
                for test in entry['tests']:
                    add(test, 'feedback catalog: ' + entry['id'])
        for entry in self.rows:
            if paths.intersection(entry['implementation']):
                for test in entry['tests']:
                    add(test, 'obligation: ' + entry['id'])
        if not tests:
            gaps.add('no evidence of coverage')
        for name in paths:
            if not test_file(name) and not any(name in r for rs in tests.values() for r in rs):
                gaps.add('no direct test link: ' + name)
        if any(p.startswith('src/') for p in paths):
            gaps.add('static references do not establish full runtime coverage')
        routing = route(work, paths, minimum=minimum, gaps=gaps, domains=domains)
        mandatory = routing['workflow'] == 'COMPREHENSIVE'
        args = a.dev.pytest_command(sorted(tests)) if tests else None
        # Avoid command-line truncation on Windows. No response file or shell.
        if args and sum(len(arg) + 3 for arg in args) > 28000:
            args = None
            mandatory = True
            routing = route(work, paths, minimum='COMPREHENSIVE',
                            gaps=gaps | {'selection too long'}, domains=domains)
        self.guard()
        return dict(source=self.index['source']['head'], changes=sorted(paths), training=self.training,
                    tests={t: sorted(rs) for t, rs in sorted(tests.items())}, links=links, routing=routing,
                    focused=args, command=a.dev.pytest_command() if mandatory else args,
                    full_fallback=mandatory, certification=a.dev.pytest_command(), certified=False)

    def transfer(self, assignments):
        """Historical change-set proxy. Labels are not used to generate predictions."""
        results = []
        for item in assignments:
            base, head = item['base'], item['head']
            if not all(re.fullmatch('[a-f0-9]{40}', rev) for rev in (base, head)):
                raise ValueError('Pinned assignment required')
            if self.training:
                self._check_prefix(base)
            files = a.dev.git(self.repo, 'diff', '--no-renames', '--name-only', '-z', base, head, '--').decode().split('\0')
            plan = self.plan([p for p in files if p.startswith('src/')])
            actual = [p for p in files if test_file(p)]
            references = set(actual) & self.universe
            results.append(dict(assignment=item, prediction=plan, missing_reference=sorted(set(actual)-references),
                                proxy=score(plan['tests'], references, self.universe),
                                fallback=score(self.universe if plan['full_fallback'] else plan['tests'],
                                               references, self.universe)))
        return dict(universe=len(self.universe), results=results, independent=False,
                    limits='Historical test edits are a proxy. Current imports include later code. '
                           'Unchanged tests may be essential. Inspect actual coverage separately.')

    def _check_prefix(self, base):
        a.dev.git(self.repo, 'merge-base', '--is-ancestor', self.training, base)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('lookup', 'status', 'plan', 'transfer'))
    parser.add_argument('--cache', type=Path)
    parser.add_argument('--base')
    parser.add_argument('--path', action='append')
    parser.add_argument('--required', action='append', default=[])
    parser.add_argument('--training')
    parser.add_argument('--cases', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    start = time.monotonic()
    if args.operation in ('lookup', 'status'):
        if args.required or args.cases or args.base:
            parser.error('Use plan or transfer for verification')
        report = dict(routing=route([args.operation]), source=a.dev.context())
        if args.path:
            names = a.tracked(a.ROOT)
            report['files'] = {p: a.digest(a.source(a.ROOT, p, names).read_bytes()) for p in args.path}
            if report['source'] != a.dev.context():
                raise ValueError('Refresh changed sources')
    else:
        if not args.cache:
            parser.error('Use a private external cache directory')
        planner = Planner(args.cache, training=args.training)
        if args.operation == 'transfer':
            if not args.cases:
                parser.error('Provide frozen historical assignments')
            report = planner.transfer(a.read_json(args.cases)['historical'])
        else:
            paths = set(args.path or ())
            if args.base:
                baseline, delta = a.changed_paths(a.ROOT, args.base)
                paths.update(delta)
            report = planner.plan(paths, required=args.required)
            if args.base:
                report['base'] = baseline
    report['elapsed_s'] = time.monotonic() - start
    if args.output:
        a.write_report(args.output, report, a.ROOT)
    else:
        print(json.dumps(report, sort_keys=True))
