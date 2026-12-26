# Flask integration

This extension adds support for the [Flask](http://flask.pocoo.org/) web framework.

## Installation

```bash
pip install hawk-python-sdk[flask]
```

import Catcher module to your project.

```python
from hawk_python_sdk.modules.flask import HawkFlask
```

```python
hawk = HawkFlask(
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJwcm9qZWN0SWQiOiI1ZTZmNWM3NzAzOWI0MDAwMjNmZDViODAiLCJpYXQiOjE1ODQzNTY0NzF9.t-5Gelx3MgHVBrxTsoMyPQAdQ6ufVbPsts9zZLW3gM8")
```

Now all global flask errors would be sent to Hawk.

### Try-except

If you want to catch errors in try-except blocks see [this](../README.md#try-except)

## Manual sending

You can send any error to Hawk. See [this](../README.md#manual-sending)

### Event context

See [this](../README.md#event-context)

### Affected user

See [this](../README.md#affected-user)

### Addons

With `with_addons: True` Flask Catcher adds request data to the event. It can contain secrets, use `before_send` to remove them.

| name      | type | description       |
| --------- | ---- | ----------------- |
| `url`     | str  | Request URL       |
| `method`  | str  | Request method    |
| `headers` | dict | Request headers   |
| `cookies` | dict | Request cookies   |
| `params`  | dict | Request params    |
| `form`    | dict | Request form      |
| `json`    | dict | Request json data |

## Init params

To init Hawk Catcher just pass a project token.

```python
hawk = HawkFlask('1234567-abcd-8901-efgh-123456789012')
```

### Additional params

If you need to use custom Hawk server then pass a dictionary with params.

```python
hawk = HawkFlask({
    'token': '1234567-abcd-8901-efgh-123456789012',
    'collector_endpoint': 'https://<id>.k1.hawk.so',
})
```

Parameters:

| name                 | type                             | required     | description                                                                               |
| -------------------- | -------------------------------- | ------------ | ----------------------------------------------------------------------------------------- |
| `token`              | str                              | **required** | Your project's Integration Token                                                          |
| `release`            | str                              | optional     | Release name for Suspected Commits feature                                                |
| `collector_endpoint` | string                           | optional     | Collector endpoint for sending event to                                                   |
| `context`            | dict                             | optional     | Additional context to be send with every event                                            |
| `before_send`        | Callable[[dict], Optional[bool]] | optional     | Filters event data before sending. Change the event in place or return `False` to drop it. `user` and nested `context` values are not copied: replace them, don't modify |
| `set_user`           | Callable[[Request], User]        | optional     | This Method allows you to set user for every request by flask request object              |
| `with_addons`        | bool                             | optional     | Add request data to the event. Disabled by default                                        |

## Requirements

See [this](../README.md#requirements)

And for flask you need:

- Flask
- blinker
