"""Single-process observer for MDIAL test criteria. Never loaded by gameplay or ordinary pytest."""
from pathlib import Path
import json
import sys


def main():
    # Match python -m pytest import resolution in the selected checkout.
    sys.path[0] = str(Path.cwd())
    import pytest

    class Observer:
        def __init__(self):
            self.events = dict(collected=[], deselected=[], collection_errors=[], reports=[],
                               started=[], finished=[])

        def pytest_sessionstart(self, session):
            config = session.config
            self.events.update(version=1, pytest=pytest.__version__,
                               root=str(config.rootpath.resolve()),
                               config=str(config.inipath.resolve()) if config.inipath else None,
                               targets=config.args)

        def pytest_itemcollected(self, item):
            # Raw node IDs here precede collection_modifyitems and its filters.
            self.events['collected'].append(item.nodeid)

        @pytest.hookimpl(hookwrapper=True, tryfirst=True)
        def pytest_collectreport(self, report):
            yield
            if report.outcome != 'passed':
                self.events['collection_errors'].append([report.nodeid, report.outcome])

        def pytest_deselected(self, items):
            self.events['deselected'].extend(item.nodeid for item in items)

        def pytest_collection_finish(self, session):
            self.events['selected'] = [item.nodeid for item in session.items]

        def pytest_runtest_logstart(self, nodeid, location):
            self.events['started'].append(nodeid)

        def pytest_runtest_logreport(self, report):
            self.events['reports'].append([report.nodeid, report.when, report.outcome,
                                           hasattr(report, 'wasxfail')])

        def pytest_runtest_logfinish(self, nodeid, location):
            self.events['finished'].append(nodeid)

        def pytest_sessionfinish(self, session, exitstatus):
            self.events.update(final=[item.nodeid for item in session.items],
                               exit=int(exitstatus), count=session.testscollected,
                               failures=session.testsfailed)

    observer = Observer()
    code = pytest.main(sys.argv[2:], plugins=[observer])
    with Path(sys.argv[1]).open('x', encoding='utf-8') as out:
        json.dump(observer.events, out, sort_keys=True, allow_nan=False)
    return int(code)


if __name__ == '__main__':
    raise SystemExit(main())
