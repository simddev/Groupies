"""Minimal Marionette client: start a headless browser with a fresh profile,
send commands, run privileged scripts."""

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time


class MarionetteError(Exception):
    pass


class NoAnswer(MarionetteError):
    """The browser hangs or is gone."""


# In seconds. A script has a shorter time limit of its own.
ANSWER_WAIT = 90


def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


class Browser:
    def __init__(self, binary, prefs=None, headless=True):
        self.port = free_port()
        self.profile = tempfile.mkdtemp(prefix='groupies-profile-')
        base = {
            'marionette.port': self.port,
            'browser.shell.checkDefaultBrowser': False,
            'browser.startup.homepage_override.mstone': 'ignore',
            'browser.startup.page': 0,
            'browser.aboutwelcome.enabled': False,
            'browser.tabs.warnOnClose': False,
            'browser.warnOnQuit': False,
            'browser.sessionstore.resume_from_crash': False,
            'datareporting.policy.dataSubmissionEnabled': False,
            'extensions.autoDisableScopes': 0,
            # Under remote control, Firefox only simulates the focus. Then a
            # popup can lose it again in ways that never happen to a user.
            'focusmanager.testmode': False,
        }
        base.update(prefs or {})
        with open(os.path.join(self.profile, 'user.js'), 'w') as f:
            for k, v in base.items():
                f.write(f'user_pref({json.dumps(k)}, {json.dumps(v)});\n')
        args = [binary, '--marionette', '--no-remote', '--profile', self.profile]
        if headless:
            args.insert(1, '--headless')
        if sys.platform == 'win32':
            # Or this process would only start another one and exit.
            args.append('--wait-for-browser')
        self.log = open(os.path.join(self.profile, 'browser.log'), 'w')
        env = dict(os.environ, MOZ_REMOTE_ALLOW_SYSTEM_ACCESS='1')
        self.proc = subprocess.Popen(args, stdout=self.log, stderr=subprocess.STDOUT, env=env)
        self.sock = None
        self.msg_id = 0
        try:
            self._connect()
        except Exception:
            self.quit()
            raise

    def _connect(self, timeout=60):
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                self.sock = socket.create_connection(('127.0.0.1', self.port), timeout=5)
                self.sock.settimeout(ANSWER_WAIT)
                self._recv()  # greeting
                self.command('WebDriver:NewSession', {'capabilities': {}})
                return
            except (NoAnswer, OSError):
                if self.proc.poll() is not None:
                    raise NoAnswer('the browser exited early:\n' + self._last_words())
                time.sleep(0.3)
        raise NoAnswer('could not connect to Marionette:\n' + self._last_words())

    def _last_words(self):
        with open(self.log.name, encoding='utf-8', errors='replace') as f:
            return ''.join(f.readlines()[-10:])

    def _recv(self):
        length = b''
        while not length.endswith(b':'):
            chunk = self.sock.recv(1)
            if not chunk:
                raise NoAnswer('the browser closed the connection')
            length += chunk
        size = int(length[:-1])
        data = b''
        while len(data) < size:
            chunk = self.sock.recv(size - len(data))
            if not chunk:
                raise NoAnswer('the browser closed the connection')
            data += chunk
        return json.loads(data)

    def command(self, name, params=None):
        self.msg_id += 1
        body = json.dumps([0, self.msg_id, name, params or {}]).encode()
        try:
            self.sock.sendall(str(len(body)).encode() + b':' + body)
            while True:
                reply = self._recv()
                if reply[0] == 1 and reply[1] == self.msg_id:
                    break
        except OSError as e:
            raise NoAnswer(f'no answer from the browser: {e}\n' + self._last_words())
        _, _, error, result = reply
        if error:
            raise MarionetteError(f"{error.get('error')}: {error.get('message')}\n{error.get('stacktrace', '')}")
        return result

    def context(self, name):
        self.command('Marionette:SetContext', {'value': name})

    def execute(self, script, args=None, timeout_ms=60000):
        """Run a script as the body of an async function and return its result."""
        self.command('WebDriver:SetTimeouts', {'script': timeout_ms})
        wrapped = 'return (async (...args) => {\n' + script + '\n})(...arguments);'
        result = self.command('WebDriver:ExecuteScript', {'script': wrapped, 'args': args or []})
        return result.get('value') if isinstance(result, dict) else result

    def install_addon(self, path):
        return self.command('Addon:Install', {'path': path, 'temporary': True, 'allowPrivateBrowsing': True})

    def quit(self):
        try:
            self.sock.settimeout(10)
            self.command('Marionette:Quit', {'flags': ['eForceQuit']})
        except Exception:
            pass
        try:
            self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.log.close()
        shutil.rmtree(self.profile, ignore_errors=True)
