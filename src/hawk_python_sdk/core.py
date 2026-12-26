import linecache
import os
import sys
import traceback
from typing import Union

from base64 import b64decode
import json

import hawk_python_sdk
from hawk_python_sdk.errors import InvalidHawkToken
from hawk_python_sdk.transport import logger, transport
from hawk_python_sdk.types import HawkCatcherSettings, Addons, User

MAX_BACKTRACE_FRAMES = 50


class Hawk:
    params: HawkCatcherSettings = {}
    _previous_excepthook = None

    def __init__(self, settings: Union[str, HawkCatcherSettings] = None):
        """
        Init Hawk Catcher class with params.
        Set exceptions hook.

        :param settings String|Dict: init params
        """
        if settings is not None:
            self.init(settings)

    def init(self, settings: Union[str, HawkCatcherSettings] = None):
        self.params = self.get_params(settings) or {}

        if self.params:
            self._install_excepthook()

    def _install_excepthook(self):
        if self._previous_excepthook is not None:
            return

        current = sys.excepthook
        owner = getattr(current, '__self__', None)

        # Replace the hook of another catcher instead of chaining to it, otherwise the error is sent twice
        self._previous_excepthook = owner._previous_excepthook if isinstance(owner, Hawk) else current
        sys.excepthook = self._excepthook

    def _excepthook(self, exc_cls, exc, tb):
        self.handler(exc_cls, exc, tb)
        self._previous_excepthook(exc_cls, exc, tb)

    @staticmethod
    def get_params(settings) -> Union[HawkCatcherSettings, None]:
        if settings is None:
            return None

        settings = {'token': settings} if isinstance(settings, str) else settings

        if not settings['token']:
            return None

        return {
            'token': settings.get('token'),
            'collector_endpoint': settings.get('collector_endpoint') or Hawk.get_collector_endpoint(
                settings.get('token')),
            'release': settings.get('release'),
            'before_send': settings.get('before_send'),
            'context': settings.get('context', None),
            'set_user': settings.get('set_user'),
            'with_addons': settings.get('with_addons')
        }

    def handler(self, exc_cls: type, exc: Union[BaseException, str], tb, context=None, user=None):
        """
        Catch, prepare and send error. Never raises, so it can't break the application

        :param exc_cls: error class
        :param exc: exception or text message
        :param tb: exception traceback
        :param context: additional context to be send with event
        :param user: user information who faced with that event
        """

        if not self.params:
            return

        try:
            event = self._prepare_event(exc_cls, exc, tb, context, user)

            if self.params['before_send'] is not None and self.params['before_send'](event) is False:
                return

            self.send_to_collector(event)
        except Exception as e:
            logger.warning('[Hawk] Event dropped: %r', e)

    def _prepare_event(self, exc_cls, exc, tb, context, user) -> dict:
        # in case passed context is empty set default from config
        if context is None:
            context = self.params.get('context')

        # Copy to keep before_send from changing the object owned by the application
        context = dict(context) if isinstance(context, dict) else {'value': context}
        addons = self._call_safely(self._set_addons) or {}

        if not isinstance(exc, BaseException):
            title, event_type = str(exc), None
        else:
            title, event_type = self._get_title(exc), exc_cls.__name__
            causes = self._get_causes(exc)

            if causes:
                addons['causes'] = causes

        return {
            'token': self.params['token'],
            'catcherType': 'errors/python',
            'payload': {
                'title': title,
                'type': event_type,
                'backtrace': tb and Hawk.parse_traceback(tb),
                'release': self.params['release'],
                'context': context,
                'catcherVersion': hawk_python_sdk.__version__,
                'user': user,
                'addons': addons
            }
        }

    def send_to_collector(self, event):
        transport.send(self.params['collector_endpoint'], self._serialize(event))

    @staticmethod
    def _serialize(event) -> str:
        options = {'default': str, 'skipkeys': True, 'allow_nan': False}

        try:
            return json.dumps(event, **options)
        except ValueError:
            # NaN or circular reference in user data
            payload = dict(event['payload'])

            for key, value in payload.items():
                try:
                    json.dumps(value, **options)
                except ValueError:
                    payload[key] = {'value': repr(value)}

            return json.dumps({**event, 'payload': payload}, **options)

    def send(self, event: Union[BaseException, str, None] = None, context=None, user=None):
        """
        Method for manually send error to Hawk
        :param event: exception or text message, the exception being handled by default
        :param context: additional context to send with error
        :param user: user information who faced with that event
        """

        _, current, current_tb = sys.exc_info()

        if event is None:
            event = current

        if event is None:
            return

        tb = event.__traceback__ or current_tb if isinstance(event, BaseException) else None

        self.handler(type(event), event, tb, context, user)

    @staticmethod
    def flush(timeout: float = 5) -> bool:
        """
        Wait until all queued events are sent
        :param timeout: max seconds to wait
        :return: False if some events are still not sent
        """
        return transport.flush(timeout)

    def _set_addons(self) -> Union[Addons, None]:
        """
        Set framework addons to send with error
        """
        return None

    def _set_user(self, request) -> Union[User, None]:
        """
        Set user information by set_user callback
        """
        if self.params.get('set_user') is None:
            return None

        return self._call_safely(self.params['set_user'], request)

    @staticmethod
    def _call_safely(func, *args):
        try:
            return func(*args)
        except Exception as e:
            logger.warning('[Hawk] Event data is incomplete: %r', e)
            return None

    @staticmethod
    def _get_title(exc: BaseException) -> str:
        lines = traceback.format_exception_only(type(exc), exc)

        # Indented lines of SyntaxError go before the message, notes go after it
        return next(line for line in lines if not line.startswith(' ')).strip()

    @staticmethod
    def _get_causes(exc: BaseException) -> list:
        """
        Return exceptions that led to this one (raise ... from), the closest first
        """
        causes = []
        seen = {id(exc)}

        while True:
            if exc.__cause__ is not None or exc.__suppress_context__:
                exc = exc.__cause__
            else:
                exc = exc.__context__

            if exc is None or id(exc) in seen:
                return causes

            seen.add(id(exc))
            frames = traceback.extract_tb(exc.__traceback__)[-MAX_BACKTRACE_FRAMES:]
            causes.append({
                'title': Hawk._get_title(exc),
                'backtrace': [f'{frame.filename}:{frame.lineno} {frame.name}' for frame in reversed(frames)]
            })

    @staticmethod
    def parse_traceback(tb):
        """
        Return frames with source code, the latest call first
        """
        backtrace = []

        for frame, line in list(traceback.walk_tb(tb))[-MAX_BACKTRACE_FRAMES:]:
            filename = frame.f_code.co_filename

            backtrace.append({
                'file': filename if filename.startswith('<') else os.path.abspath(filename),
                'line': line,
                'function': frame.f_code.co_name,
                'sourceCode': Hawk.get_near_filelines(filename, line, module_globals=frame.f_globals)
            })

        return tuple(reversed(backtrace))

    @staticmethod
    def get_collector_endpoint(token):
        try:
            decoded_string = b64decode(token)
            token_data = json.loads(decoded_string)
            integration_id = token_data.get('integrationId')

            if integration_id is None:
                raise InvalidHawkToken()
        except Exception:
            raise InvalidHawkToken()

        return f'https://{integration_id}.k1.hawk.so'

    @staticmethod
    def get_near_filelines(filepath, line, margin=10, module_globals=None):
        """
        Return part of file near the string with error

        :param filepath: path to file
        :param line: error line
        :param margin: get that number of strings above and below error
        :param module_globals: globals of the module, to read sources from archives
        :return: list of lines, empty if the source is not available
        """
        linecache.checkcache(filepath)
        content = [x.rstrip() for x in linecache.getlines(filepath, module_globals)]

        if line is None:
            return []

        # Calculate upper and lower strings for code fragment

        # Error in 7th line in file <=> 6th element in array
        error_line_in_array = line - 1

        # Start and end are being counted for lines array
        # Start from 0 or error_line_in_array - margin
        start = max(0, error_line_in_array - margin)

        #  file | array
        #  line | key
        #     1 |  0
        # /¯¯ 2 |  1 ¯¯¯¯¯¯¯¯¯¯¯¯¯¯¯¯¯¯\ # start from 1
        # |   3 |  2                   |
        # |   4 |  3                   |
        # |   5 |  4                   |
        # |   6 |  5                   |
        # | [ 7 |  6  raise Error()  ] |
        # |   8 |  7                   |
        # |   9 |  8                   |
        # |  10 |  9                   |
        # |  11 | 10                   |
        # \_ 12 | 11 __________________/ # end is 12 because python doesn't get element on the right side of range
        #    13 | 12
        #    14 | 13
        #
        # End is the last line of code fragment in array plus 1
        # or the number of code lines in file
        end = min(len(content), error_line_in_array + margin + 1)

        # Get cut of original file
        lines = content[start:end]

        return [
            {
                # +1 because lines in array start from 0
                'line': array_line + 1,
                # Get item from lines array
                'content': lines[array_line - start]
            } for array_line in range(start, end)
        ]
