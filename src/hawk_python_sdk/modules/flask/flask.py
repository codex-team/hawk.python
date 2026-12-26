from ...core import Hawk
from typing import Union
from hawk_python_sdk.modules.flask.types import FlaskSettings, Addons
from hawk_python_sdk.errors import ModuleError

try:
    from flask.signals import got_request_exception
    from flask import Flask, has_request_context, request
except ImportError:
    raise ModuleError("Flask is not installed")

# class for catching errors in flask app
class HawkFlask(Hawk):
    params: FlaskSettings = {}

    def init(self, settings: Union[str, FlaskSettings] = None) -> None:
        self.params = self.get_params(settings) or {}

        if self.params:
            # Strong reference: the catcher is often a local variable of an app factory
            got_request_exception.connect(self._handle_request_exception, weak=False)

    def send(self, exception=None, context=None, user=None):
        """
        Method for manually send error to Hawk
        :param exception: exception or text message, the exception being handled by default
        :param context: additional context to send with error
        :param user: user information who faced with that event
        """

        if user is None and has_request_context():
            user = self._set_user(request)

        super().send(exception, context, user)

    def _handle_request_exception(self, sender: Flask, exception):
        """
        Catch, prepare and send error

        :param sender: flask app
        :param exception: exception
        """

        self.send(exception)

    def _set_addons(self) -> Union[Addons, None]:
        """
        Set flask addons to send with error
        """
        if not self.params.get('with_addons') or not has_request_context():
            return None

        return {
            'flask': {
                'url': request.url,
                'method': request.method,
                'headers': dict(request.headers),
                'cookies': dict(request.cookies),
                'params': request.args.to_dict(),
                'form': request.form.to_dict(),
                'json': request.get_json(silent=True)
            }
        }
