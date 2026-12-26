import gc

import pytest
from flask import Flask, request
from flask.signals import got_request_exception

from hawk_python_sdk.modules.flask import HawkFlask
from tests.conftest import TOKEN


@pytest.fixture(autouse=True)
def disconnect_catchers():
    yield
    for receiver in list(got_request_exception.receivers_for(None)):
        got_request_exception.disconnect(receiver)


def create_app(settings):
    app = Flask(__name__)
    HawkFlask(settings)

    @app.post('/')
    def fail():
        raise ValueError(request.args['q'])

    return app


def test_catch_in_app_factory(collector):
    app = create_app({**collector.settings, 'set_user': lambda request: {'id': request.args['q']}})
    gc.collect()

    assert app.test_client().post('/?q=1').status_code == 500

    payload, = collector.payloads
    assert payload['title'] == 'ValueError: 1'
    assert payload['user'] == {'id': '1'}
    assert payload['addons'] == {}


def test_addons(collector):
    client = create_app({**collector.settings, 'with_addons': True}).test_client()
    client.post('/?q=1', data={'a': 'b'})
    client.post('/?q=1', json={'c': 'd'})

    form, json = [payload['addons']['flask'] for payload in collector.payloads]
    assert (form['method'], form['params'], form['form'], form['json']) == ('POST', {'q': '1'}, {'a': 'b'}, None)
    assert json['json'] == {'c': 'd'}


def test_send_outside_request(collector):
    HawkFlask({**collector.settings, 'with_addons': True}).send(ValueError('x'))

    assert len(collector.payloads) == 1


def test_token_only():
    assert HawkFlask(TOKEN).params['token'] == TOKEN


@pytest.mark.parametrize('settings', ['', {'token': None}])
def test_empty_token_disables_catcher(settings):
    assert create_app(settings).test_client().post('/?q=1').status_code == 500
    HawkFlask(settings).send(ValueError('x'))
