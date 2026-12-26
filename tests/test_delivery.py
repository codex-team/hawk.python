import os
import subprocess
import sys
import time
from datetime import datetime

import pytest

from hawk_python_sdk import Hawk

COLLECTOR_SIZE_LIMIT = 614400


def test_send_does_not_wait_for_collector(collector):
    collector.delay = 0.5
    started_at = time.monotonic()

    Hawk(collector.settings).send(ValueError('slow'))

    assert time.monotonic() - started_at < 0.3
    assert collector.payloads[0]['title'] == 'ValueError: slow'


def test_uncaught_exception_is_printed_and_sent(collector):
    script = f'from hawk_python_sdk import Hawk\nHawk({collector.settings!r})\nHawk({collector.settings!r})\n1 / 0'
    result = subprocess.run([sys.executable, '-c', script], capture_output=True, text=True, timeout=30)

    assert result.returncode == 1
    assert result.stderr.count('ZeroDivisionError: division by zero') == 1
    assert [payload['type'] for payload in collector.payloads] == ['ZeroDivisionError']


@pytest.mark.skipif(not hasattr(os, 'fork'), reason='requires fork')
def test_send_after_fork(collector):
    hawk = Hawk(collector.settings)
    hawk.send(ValueError('parent'))
    hawk.flush()

    pid = os.fork()
    if pid == 0:
        hawk.send(ValueError('child'))
        os._exit(0 if hawk.flush() else 1)

    assert os.waitpid(pid, 0)[1] == 0
    assert [payload['title'] for payload in collector.payloads] == ['ValueError: parent', 'ValueError: child']


def test_missing_source(collector):
    hawk = Hawk(collector.settings)

    try:
        exec(compile('1 / 0', 'missing/_module.pyx', 'exec'))
    except ZeroDivisionError as e:
        hawk.send(e)

    frames = collector.payloads[0]['backtrace']
    assert frames[0]['sourceCode'] == []
    assert any('exec(compile' in line['content'] for line in frames[1]['sourceCode'])


def test_deep_recursion_fits_collector_limit(collector):
    def recursion():
        return recursion()

    try:
        recursion()
    except RecursionError as e:
        Hawk(collector.settings).send(e)

    assert collector.payloads[0]['type'] == 'RecursionError'
    assert len(collector.bodies[0]) < COLLECTOR_SIZE_LIMIT


def test_traceback_belongs_to_sent_exception(collector):
    hawk = Hawk(collector.settings)

    def fail():
        raise ValueError('first')

    try:
        fail()
    except ValueError as e:
        error = e

    hawk.send(error)

    try:
        1 / 0
    except ZeroDivisionError:
        hawk.send(error)

    assert [payload['backtrace'][0]['function'] for payload in collector.payloads] == ['fail', 'fail']


def test_causes(collector):
    hawk = Hawk(collector.settings)

    try:
        try:
            1 / 0
        except ZeroDivisionError as e:
            raise ValueError('outer') from e
    except ValueError as e:
        hawk.send(e)

    causes = collector.payloads[0]['addons']['causes']
    assert [cause['title'] for cause in causes] == ['ZeroDivisionError: division by zero']
    assert 'test_causes' in causes[0]['backtrace'][0]


def test_context_that_is_not_json(collector):
    hawk = Hawk(collector.settings)
    circular = {}
    circular['self'] = circular

    for context in ({'at': datetime(2026, 1, 2)}, {'value': float('nan')}, circular, {(1, 2): 'tuple key'}):
        hawk.send(ValueError('x'), context)

    payloads = collector.payloads
    assert len(payloads) == 4
    assert payloads[0]['context'] == {'at': '2026-01-02 00:00:00'}


def test_broken_field_does_not_affect_others(collector):
    Hawk(collector.settings).send(ValueError('x'), {'a': 1}, {'id': float('nan')})

    payload = collector.payloads[0]
    assert payload['user'] == {'value': "{'id': nan}"}
    assert payload['context'] == {'a': 1}


@pytest.mark.skipif(sys.version_info < (3, 11), reason='requires add_note')
def test_title_ignores_notes(collector):
    error = ValueError('x')
    error.add_note('note')
    Hawk(collector.settings).send(error)

    assert collector.payloads[0]['title'] == 'ValueError: x'


def test_syntax_error_title(collector):
    try:
        compile('a b', 'x.py', 'exec')
    except SyntaxError as e:
        Hawk(collector.settings).send(e)

    assert collector.payloads[0]['title'].startswith('SyntaxError: invalid syntax')


def test_before_send_cancels_event(collector):
    Hawk({**collector.settings, 'before_send': lambda event: False}).send(ValueError('x'))

    assert collector.payloads == []


def test_before_send_error_does_not_reach_application(collector):
    Hawk({**collector.settings, 'before_send': lambda event: 1 / 0}).send(ValueError('x'))

    assert collector.payloads == []


def test_before_send_does_not_change_settings(collector):
    def before_send(event):
        del event['payload']['context']['secret']

    context = {'secret': 1}
    hawk = Hawk({**collector.settings, 'before_send': before_send, 'context': context})
    hawk.send(ValueError('x'))
    hawk.send(ValueError('x'))

    assert len(collector.payloads) == 2
    assert context == {'secret': 1}


def test_send_text(collector):
    Hawk(collector.settings).send('Something happened')

    assert collector.payloads[0]['title'] == 'Something happened'


def test_send_other_type(collector):
    Hawk(collector.settings).send(123)

    assert collector.payloads[0]['title'] == '123'


def test_send_without_exception(collector):
    Hawk(collector.settings).send()

    assert collector.payloads == []
