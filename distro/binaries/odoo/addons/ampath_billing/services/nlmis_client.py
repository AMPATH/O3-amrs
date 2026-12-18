# -*- coding: utf-8 -*-
"""HTTP client for NLMIS staging.

The bearer token is read from the environment first, then from
``ir.config_parameter``. It is never written into the addon.
"""
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request

_logger = logging.getLogger(__name__)

DEFAULT_BASE_URL = 'https://dataexchange-layer.apeiro-digital.com/exchange'
ENV_BASE_URL = 'AMPATH_NLMIS_BASE_URL'
ENV_TOKEN = 'AMPATH_NLMIS_TOKEN'
ENV_SOURCE = 'AMPATH_NLMIS_SOURCE_APPLICATION'
ENV_CALLBACK = 'AMPATH_NLMIS_CALLBACK_TOKEN'
PARAM_BASE_URL = 'ampath_nlmis.base_url'
PARAM_TOKEN = 'ampath_nlmis.token'
PARAM_SOURCE = 'ampath_nlmis.source_application'
PARAM_CALLBACK = 'ampath_nlmis.callback_token'
PARAM_REQUIRE_COUNTY = 'ampath_nlmis.require_county_approval'


class NlmisError(Exception):
    def __init__(self, status, body):
        self.status = status
        self.body = body
        super().__init__('NLMIS HTTP %s: %s' % (status, (body or '')[:500]))


def _param(env, key):
    return (env['ir.config_parameter'].sudo().get_param(key, '') or '').strip()


def _env_or_param(env, env_name, param_name, default=''):
    value = (os.environ.get(env_name) or '').strip()
    if value:
        return value
    if env is not None:
        value = _param(env, param_name)
        if value:
            return value
    return default


def base_url(env):
    return _env_or_param(env, ENV_BASE_URL, PARAM_BASE_URL, DEFAULT_BASE_URL).rstrip('/')


def token(env):
    return _env_or_param(env, ENV_TOKEN, PARAM_TOKEN, '')


def source_application(env):
    return _env_or_param(env, ENV_SOURCE, PARAM_SOURCE, 'AMRS')


def callback_token(env):
    return _env_or_param(env, ENV_CALLBACK, PARAM_CALLBACK, '')


def require_county_approval(env):
    """Odoo county step is off by default; county approval happens in NLMIS.

    Escape hatch: set ``ampath_nlmis.require_county_approval`` to ``1``/``true``.
    """
    raw = _env_or_param(env, '', PARAM_REQUIRE_COUNTY, '0').lower()
    return raw in ('1', 'true', 'yes')


def _request(method, url, bearer, payload=None, timeout=60):
    headers = {
        'Accept': 'application/json',
        'User-Agent': 'ampath-nlmis',
    }
    data = None
    if bearer:
        headers['Authorization'] = 'Bearer %s' % bearer
    if payload is not None:
        data = json.dumps(payload).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read().decode('utf-8')
            parsed = json.loads(raw) if raw else None
            return response.status, parsed, raw
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode('utf-8', 'replace')
        raise NlmisError(exc.code, raw) from exc


def get_json(env, path, query=None):
    bearer = token(env)
    if not bearer:
        raise NlmisError(0, 'AMPATH_NLMIS_TOKEN is not set')
    url = base_url(env) + path
    if query:
        url = '%s?%s' % (url, urllib.parse.urlencode(query))
    status, parsed, raw = _request('GET', url, bearer)
    return status, parsed, raw


def post_json(env, path, payload):
    bearer = token(env)
    if not bearer:
        raise NlmisError(0, 'AMPATH_NLMIS_TOKEN is not set')
    url = base_url(env) + path
    status, parsed, raw = _request('POST', url, bearer, payload=payload)
    return status, parsed, raw


def fetch_all_pages(env, path, page_size=50):
    """Programs come back as a list. Periods come back as a 0-based Spring page.

    Page 1 with the default size is past the only page, so it is empty even
    when totalElements is greater than zero.
    """
    page = 0
    collected = []
    while page < 100:
        _status, parsed, _raw = get_json(env, path, {'page': page, 'size': page_size})
        if isinstance(parsed, list):
            return parsed
        parsed = parsed or {}
        content = parsed.get('content') or []
        # A 1-based server answers page 0 with an empty page and more pages after it.
        if page == 0 and not content and (parsed.get('totalElements') or 0) and not parsed.get('last'):
            page = 1
            continue
        collected.extend(content)
        total_pages = parsed.get('totalPages') or 0
        if not content or parsed.get('last') or page + 1 >= total_pages:
            break
        page += 1
    return collected
