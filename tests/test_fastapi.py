import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from hawk_python_sdk.errors import ModuleError
from hawk_python_sdk.modules.fastapi import HawkFastapi
from tests.conftest import TOKEN


def create_client(settings):
    app = FastAPI()
    HawkFastapi({**settings, 'app_instance': app})

    @app.get('/')
    def fail(q: str):
        raise ValueError(q)

    return TestClient(app)


def test_catch_and_reraise(collector):
    client = create_client({**collector.settings, 'set_user': lambda request: {'id': request.query_params['q']}})

    with pytest.raises(ValueError):
        client.get('/?q=1')

    payload, = collector.payloads
    assert payload['title'] == 'ValueError: 1'
    assert payload['user'] == {'id': '1'}
    assert payload['addons']['fastapi']['params'] == {'q': '1'}


def test_disabled_addons(collector):
    with pytest.raises(ValueError):
        create_client({**collector.settings, 'with_addons': False}).get('/?q=1')

    assert collector.payloads[0]['addons'] == {}


def test_failed_set_user_keeps_event(collector):
    with pytest.raises(ValueError):
        create_client({**collector.settings, 'set_user': lambda request: 1 / 0}).get('/?q=1')

    assert collector.payloads[0]['user'] is None


def test_empty_token_disables_catcher():
    with pytest.raises(ValueError):
        create_client({'token': None}).get('/?q=1')

    HawkFastapi('').send(ValueError('x'))


def test_app_instance_is_required():
    with pytest.raises(ModuleError):
        HawkFastapi(TOKEN)
