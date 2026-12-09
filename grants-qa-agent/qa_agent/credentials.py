"""Apply a confirmed application password change to the selected agent account."""

import os
from pathlib import Path
import secrets
import threading

DEFAULT_SETTINGS_FILE = Path(__file__).resolve().parents[1] / 'target/qa-share/runner.env'
_settings_lock = threading.Lock()


def apply_password_change(session, email, origin, password):
    if not isinstance(password, str) or not password or any(c in password for c in '\x00\r\n'):
        raise ValueError('The new password could not be applied to the agent credentials.')
    if session.account_type not in {'configured', 'personal'}:
        raise ValueError('Select the account again before applying its new password.')
    selected = session.runner.environment()
    if (selected.get('GRANTS_EMAIL', '').strip().casefold() != email.casefold()
            or session.runner._origin(selected) != origin):
        raise ValueError('The selected account changed before its password update completed.')

    configured = session.account_type == 'configured'
    if configured:
        runner = session.default_runner
        with _settings_lock:
            settings = runner.environment()
            if (settings.get('GRANTS_EMAIL', '').strip().casefold() != email.casefold()
                    or runner._origin(settings) != origin):
                raise ValueError('The configured account changed before its password update completed.')
            path = Path(runner.base_env.get('QA_RUNNER_ENV_FILE') or DEFAULT_SETTINGS_FILE).expanduser()
            if path.exists():
                if path.stat().st_mode & 0o077:
                    raise ValueError('The configured runner settings must be readable only by their owner.')
                lines = path.read_text().splitlines()
            else:
                lines = [f'{key}={settings[key]}' for key in ('GRANTS_URL', 'GRANTS_EMAIL', 'GRANTS_TEST_CLIENT')
                         if settings.get(key)]
                path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            lines = [line for line in lines if line.partition('=')[0].strip() != 'GRANTS_PASSWORD']
            lines.append('GRANTS_PASSWORD=' + password)
            pending = path.with_name(path.name + '.' + secrets.token_hex(8) + '.tmp')
            try:
                descriptor = os.open(pending, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(descriptor, 'w') as file:
                    file.write('\n'.join(lines) + '\n')
                    file.flush()
                    os.fsync(file.fileno())
                pending.replace(path)
            finally:
                pending.unlink(missing_ok=True)
            runner.base_env['QA_RUNNER_ENV_FILE'] = str(path)
            runner.base_env = dict(runner.base_env) | {'GRANTS_PASSWORD': password}
    else:
        # A personal account's replacement credential lives only in this browser session.
        session.runner.base_env = dict(selected) | {'GRANTS_PASSWORD': password}

    with session.runner.auth_lock:
        auth = session.runner.saved_auth_path(origin)
        auth.unlink(missing_ok=True)
        auth.with_suffix('.owner').unlink(missing_ok=True)
    account_auth = session.configured_auth if configured else session.personal_auth
    if account_auth is not None:
        account_auth.verified_key = None
    worker = getattr(session.runner, 'browser_session', None)
    if worker is not None:
        worker.accept_password_change()
    return configured
