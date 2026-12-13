#!/usr/bin/env python3
"""
API keys for the requests that change data.

Each person has their own key, so one can be revoked without changing
everybody else's. The keys come from the API_KEYS environment variable,
never from code:

    API_KEYS='joseph:KEY1,jason:KEY2'

To make a key for each person, and the line that configures them:

    python -m security.api_keys joseph jason
"""
import hmac
import os
import re
import secrets
import sys

API_KEYS_VAR = 'API_KEYS'
ENTRY_SEP = ','
NAME_SEP = ':'
KEY_BYTES = 32
VALID_NAME = re.compile(r'[A-Za-z0-9_-]+')


class KeysNotConfigured(Exception):
    """
    Raised when API_KEYS is missing or malformed.

    An error rather than an empty set of keys, so that a deployment
    that forgot the setting is visibly misconfigured. The message never
    includes the variable's contents, which are secret.
    """


def load_keys():
    """
    Return the configured keys as a dict of name to key.

    Read on every call, so there is no cached copy to go stale.
    """
    entries = [entry.strip()
               for entry in os.environ.get(API_KEYS_VAR, '').split(ENTRY_SEP)
               if entry.strip()]
    if not entries:
        raise KeysNotConfigured(f'{API_KEYS_VAR} is not set.')
    pairs = [[part.strip() for part in entry.split(NAME_SEP, 1)]
             for entry in entries]
    for position, pair in enumerate(pairs, start=1):
        if len(pair) != 2 or not all(pair):
            raise KeysNotConfigured(
                f'Entry {position} of {API_KEYS_VAR} is not name:key.')
    keys = dict(pairs)
    if len(keys) != len(pairs):
        raise KeysNotConfigured(f'{API_KEYS_VAR} repeats a name.')
    return keys


def key_owner(candidate):
    """
    Return the name `candidate` belongs to, or None if it is not a key.

    compare_digest takes the same time wherever two keys first differ,
    so response times do not help anyone guess a key. It is given bytes
    because it rejects text that is not ASCII.

    Raises:
        KeysNotConfigured: If there are no usable keys to check against.
    """
    keys = load_keys()
    if not candidate:
        return None
    offered = candidate.encode()
    for name, key in keys.items():
        if hmac.compare_digest(offered, key.encode()):
            return name
    return None


def generate_keys(names):
    """
    Return a dict giving each name a new random key.

    Raises:
        ValueError: If there are no names, or one is repeated or
            contains a character API_KEYS could not hold.
    """
    if not names:
        raise ValueError('Give at least one name.')
    if len(set(names)) != len(names):
        raise ValueError('Each name must be different.')
    for name in names:
        if not VALID_NAME.fullmatch(name):
            raise ValueError(f'{name!r} may only use letters, digits, '
                             '- and _.')
    return {name: secrets.token_urlsafe(KEY_BYTES) for name in names}


def format_keys(keys):
    """Return `keys` in the form load_keys() reads."""
    return ENTRY_SEP.join(f'{name}{NAME_SEP}{key}'
                          for name, key in keys.items())


def main(names):
    try:
        keys = generate_keys(names)
    except ValueError as err:
        print(f'{err}\nUsage: python -m security.api_keys NAME [NAME ...]',
              file=sys.stderr)
        return 1
    print('Add this line to the PythonAnywhere WSGI file:\n')
    print(f"os.environ['{API_KEYS_VAR}'] = '{format_keys(keys)}'\n")
    print('Then send each person only their own key, privately:\n')
    for name, key in keys.items():
        print(f'  {name}: {key}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
