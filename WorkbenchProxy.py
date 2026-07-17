#!/usr/bin/env python3
"""
Workbench local server
  • Serves all static files from the same directory
  • Proxies /atl-proxy/* → https://clovity-demos.atlassian.net/*
  • Proxies /rovo-proxy/* → https://mcp.atlassian.com/*
    Both solve browser CORS restrictions on Atlassian endpoints.

Credentials passed via X-Atl-Email / X-Atl-Token request headers.

SECURITY: Jira domain locked to clovity-demos.atlassian.net.
Rovo MCP routes to mcp.atlassian.com (Atlassian's cloud MCP endpoint — not enterprise instance).
"""
import base64
import json
import os
import sys
import urllib.error
import urllib.request
import http.server

PORT       = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
ATL_DOMAIN = 'clovity-demos.atlassian.net'   # ← locked; never change to enterprise domain
ROVO_DOMAIN = 'mcp.atlassian.com'            # Atlassian cloud MCP (Rovo)
BASE_DIR   = os.path.dirname(os.path.abspath(__file__))
CREDS_FILE = os.path.join(BASE_DIR, '.atl_creds.json')
# CREDS_FILE is the source of truth for Atlassian credentials. Browser IndexedDB/
# localStorage are scoped per *origin*, and this app is reachable from two different
# origins (http://localhost:8765 via the launcher, and file:// if someone double-clicks
# the HTML directly) — each origin has its own empty storage bucket, which is what makes
# credentials "disappear" even though the dual-persistence client code is correct.
# A flat file next to the script has no origin and survives regardless of how the page
# was opened or how the browser partitions storage.


class WorkbenchHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    # ── CORS pre-flight ──────────────────────────────────
    def do_OPTIONS(self):
        self.send_response(200)
        self._cors()
        self.end_headers()

    # ── GET: proxy, creds, or static ──────────────────────
    def do_GET(self):
        if self.path.startswith('/atl-proxy/'):
            self._atl_proxy('GET')
        elif self.path.startswith('/rovo-proxy/'):
            self._rovo_proxy('GET')
        elif self.path == '/atl-creds':
            self._creds_get()
        else:
            super().do_GET()

    # ── POST: proxy or creds ──────────────────────────────
    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        body   = self.rfile.read(length) if length else None
        if self.path.startswith('/atl-proxy/'):
            self._atl_proxy('POST', body)
        elif self.path.startswith('/rovo-proxy/'):
            self._rovo_proxy('POST', body)
        elif self.path == '/atl-creds':
            self._creds_post(body)
        else:
            self.send_error(405)

    # ── Atlassian REST proxy (/atl-proxy/* → clovity-demos.atlassian.net) ──
    def _atl_proxy(self, method, body=None):
        atl_path = self.path[len('/atl-proxy'):]
        url      = f'https://{ATL_DOMAIN}{atl_path}'

        email = self.headers.get('X-Atl-Email', '').strip()
        token = self.headers.get('X-Atl-Token', '').strip()

        if not email or not token:
            self._json_error(401, 'Missing X-Atl-Email or X-Atl-Token header')
            return

        creds = base64.b64encode(f'{email}:{token}'.encode()).decode()
        req   = urllib.request.Request(
            url, data=body, method=method,
            headers={
                'Authorization': f'Basic {creds}',
                'Accept':        'application/json',
                'Content-Type':  'application/json',
            }
        )
        self._do_proxy(req, 'atl-proxy')

    # ── Rovo MCP proxy (/rovo-proxy/* → mcp.atlassian.com) ──
    def _rovo_proxy(self, method, body=None):
        rovo_path = self.path[len('/rovo-proxy'):]
        url       = f'https://{ROVO_DOMAIN}{rovo_path}'

        email = self.headers.get('X-Atl-Email', '').strip()
        token = self.headers.get('X-Atl-Token', '').strip()

        if not email or not token:
            self._json_error(401, 'Missing X-Atl-Email or X-Atl-Token header')
            return

        creds = base64.b64encode(f'{email}:{token}'.encode()).decode()
        req   = urllib.request.Request(
            url, data=body, method=method,
            headers={
                'Authorization': f'Basic {creds}',
                'Accept':        'application/json, text/event-stream',
                'Content-Type':  'application/json',
            }
        )
        self._do_proxy(req, 'rovo-proxy')

    def _proxy(self, method, body=None):
        """Legacy alias — routes to _atl_proxy."""
        self._atl_proxy(method, body)

    # ── Credential file store (/atl-creds) ───────────────
    # Origin-independent persistence: works no matter how TheWorkbench.html was
    # opened (http://localhost:8765 or file://). Browser storage (IDB/localStorage)
    # stays as a fast in-session cache; this file is the durable source of truth.
    def _creds_get(self):
        try:
            if os.path.exists(CREDS_FILE):
                with open(CREDS_FILE, 'r') as f:
                    data = f.read()
            else:
                data = '{}'
            self.send_response(200)
            self._cors()
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(data.encode())
        except Exception as e:
            self._json_error(500, str(e))

    def _creds_post(self, body):
        try:
            payload = json.loads(body or b'{}')
            if not isinstance(payload, dict):
                raise ValueError('payload must be a JSON object')
            tmp = CREDS_FILE + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(payload, f)
            os.replace(tmp, CREDS_FILE)  # atomic — never leaves a half-written file
            try:
                os.chmod(CREDS_FILE, 0o600)  # local secrets file — owner read/write only
            except OSError:
                pass
            self.send_response(200)
            self._cors()
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'ok': True}).encode())
        except Exception as e:
            self._json_error(400, str(e))

    def _do_proxy(self, req, label):

        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = resp.read()
                self.send_response(resp.status)
                self._cors()
                self.send_header('Content-Type',
                                 resp.headers.get('Content-Type', 'application/json'))
                self.end_headers()
                self.wfile.write(data)

        except urllib.error.HTTPError as e:
            data = e.read()
            self.send_response(e.code)
            self._cors()
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(data)

        except Exception as e:
            self._json_error(502, str(e))

    # ── Disable browser caching ──────────────────────────
    # http.server.SimpleHTTPRequestHandler sends Last-Modified but no
    # Cache-Control, so browsers apply heuristic caching and a plain
    # refresh (Cmd+R) can serve a stale TheWorkbench.html instead of
    # re-fetching it — every edit session before a hard-refresh looked
    # like nothing had changed. end_headers() runs for every response
    # (static files and the proxy/creds endpoints alike), so this forces
    # revalidation on every single load.
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store, no-cache, must-revalidate, max-age=0')
        self.send_header('Pragma', 'no-cache')
        super().end_headers()

    # ── Helpers ──────────────────────────────────────────
    def _cors(self):
        self.send_header('Access-Control-Allow-Origin',  '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers',
                         'Content-Type, X-Atl-Email, X-Atl-Token')

    def _json_error(self, code, msg):
        self.send_response(code)
        self._cors()
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({'error': msg}).encode())

    def log_message(self, fmt, *args):
        code = args[1] if len(args) > 1 else ''
        path = args[0] if args else ''
        if '/atl-proxy/' in path or '/rovo-proxy/' in path:
            status = '✓' if str(code).startswith('2') else '✗'
            print(f'  [proxy] {status} {args[0][:80]}  →  {code}')


if __name__ == '__main__':
    with http.server.ThreadingHTTPServer(('127.0.0.1', PORT), WorkbenchHandler) as httpd:
        print(f'  ◌ Workbench server  →  http://127.0.0.1:{PORT}')
        print(f'  ◌ Atlassian REST    →  /atl-proxy/* → {ATL_DOMAIN}')
        print(f'  ◌ Rovo MCP          →  /rovo-proxy/* → {ROVO_DOMAIN}')
        print(f'  ◌ Cred store        →  /atl-creds → {CREDS_FILE}')
        httpd.serve_forever()
