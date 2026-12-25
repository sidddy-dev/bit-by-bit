# OAuth 2.0: how an app gets access without your password

You click "Connect GitHub" in a CI tool. It can now read your repositories, yet you never gave it your GitHub password. How?

The short answer: GitHub gives the tool an access token. The token is limited to what you approved, it can expire, and you can revoke it without changing your password. OAuth 2.0 is the set of rules for handing out that token.

OAuth is about authorization (what an app may do). It does not by itself tell the app who you are. For login, you use OpenID Connect (OIDC), which is a layer on top of OAuth and adds an ID token.

## The pieces

| Role | Meaning | In the example |
|---|---|---|
| Resource owner | The person who owns the data | You |
| Client | The app that wants access | The CI tool |
| Authorization server | Logs you in, asks for consent, issues tokens | GitHub's OAuth endpoints |
| Resource server | The API holding the data | GitHub's API |

```mermaid
flowchart LR
    U[You] -->|approve access| AS[Authorization server]
    C[Client app] -->|1. send you to log in| AS
    AS -->|2. code, then token| C
    C -->|3. request with token| API[Resource server]
    API -->|4. data| C
```

## Which flow to use

```mermaid
flowchart TD
    Q{Is a user involved?}
    Q -->|No, service to service| CC[Client credentials]
    Q -->|Yes| B{Can the device open a browser and take input easily?}
    B -->|Yes| AC[Authorization code with PKCE]
    B -->|No, TV or headless box| DC[Device code]
```

The implicit flow and the password grant appear in old tutorials. Do not use them for new work. RFC 9700, the current security best practice, advises against implicit and forbids the password grant.

The rest of this post covers the authorization code flow with PKCE (Proof Key for Code Exchange, said "pixy").

## The flow

```mermaid
sequenceDiagram
    participant U as User's browser
    participant C as Client
    participant A as Authorization server
    participant R as API
    C->>C: create code_verifier, code_challenge, state
    C->>U: redirect to /authorize
    U->>A: log in and approve
    A->>U: redirect back with code and state
    U->>C: code and state
    C->>A: POST /token with code and code_verifier
    A->>A: hash verifier, compare with challenge
    A->>C: access token
    C->>R: GET with Bearer token
    R->>C: data
```

### 1. Create the secrets for this attempt

The client makes a random `code_verifier` and keeps it. It sends only the SHA-256 hash, called the `code_challenge`.

```python
verifier = secrets.token_urlsafe(48)
digest = hashlib.sha256(verifier.encode()).digest()
challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
state = secrets.token_urlsafe(16)
```

### 2. Send the user to the authorization server

```
https://auth.example.com/authorize
  ?response_type=code
  &client_id=YOUR_CLIENT_ID
  &redirect_uri=https://app.example.com/callback
  &scope=orders:read
  &state=RANDOM_STATE
  &code_challenge=CHALLENGE
  &code_challenge_method=S256
```

### 3. Receive the code

```
https://app.example.com/callback?code=SHORT_LIVED_CODE&state=RANDOM_STATE
```

Check that `state` matches what you sent. If it does not, stop. This protects against cross-site request forgery.

### 4. Exchange the code for a token

```bash
curl -X POST https://auth.example.com/token \
  -d grant_type=authorization_code \
  -d code="$CODE" \
  -d client_id="$CLIENT_ID" \
  -d redirect_uri=https://app.example.com/callback \
  -d code_verifier="$VERIFIER"
```

A server-side app also authenticates itself here, usually with a client secret. A mobile or single-page app cannot keep a secret, so it relies on PKCE.

If someone steals the code from the redirect, it is useless to them because they do not have the verifier.

### 5. Call the API

```bash
curl https://api.example.com/orders -H "Authorization: Bearer $ACCESS_TOKEN"
```

The API must check more than "is there a token". It checks that the token is valid, not expired, meant for this API, and has the right scope.

## Try it yourself

This script runs an authorization server, an API and a client on your machine. It needs Python 3.9 or later and no packages. Save it as `lab/oauth_lab.py`.

It is for learning only: there is no login screen, HTTPS or token expiry.

```python
"""Tiny OAuth 2.0 lab: authorization server, API and client. Learning only."""
import base64, hashlib, json, secrets, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

BASE = "http://127.0.0.1:8765"
CLIENT_ID, REDIRECT_URI = "demo-cli", "http://127.0.0.1:9999/callback"
codes, tokens = {}, {}

def s256(verifier):
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()

class Server(BaseHTTPRequestHandler):
    def log_message(self, *args): pass

    def reply(self, status, body=None, headers=None):
        self.send_response(status)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if body:
            self.wfile.write(json.dumps(body).encode())

    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/authorize":  # a real server shows login and consent here
            if q.get("client_id") != CLIENT_ID or q.get("redirect_uri") != REDIRECT_URI:
                return self.reply(400, {"error": "invalid_request"})
            if q.get("code_challenge_method") != "S256" or not q.get("code_challenge"):
                return self.reply(400, {"error": "invalid_request"})
            code = secrets.token_urlsafe(16)
            codes[code] = (q["code_challenge"], q.get("scope", ""))
            back = urlencode({"code": code, "state": q.get("state", "")})
            return self.reply(302, headers={"Location": f"{REDIRECT_URI}?{back}"})
        if url.path == "/orders":  # the protected API
            token = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if token not in tokens:
                return self.reply(401, {"error": "invalid_token"})
            if "orders:read" not in tokens[token].split():
                return self.reply(403, {"error": "insufficient_scope"})
            return self.reply(200, {"orders": [101, 102]})
        self.reply(404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        f = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        saved = codes.pop(f.get("code"), None)  # a code works only once
        if (self.path != "/token" or not saved
                or f.get("client_id") != CLIENT_ID
                or f.get("redirect_uri") != REDIRECT_URI
                or s256(f.get("code_verifier", "")) != saved[0]):
            return self.reply(400, {"error": "invalid_grant"})
        token = secrets.token_urlsafe(24)
        tokens[token] = saved[1]
        self.reply(200, {"access_token": token, "token_type": "Bearer", "scope": saved[1]})

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args): return None

http = build_opener(NoRedirect)

def call(url, data=None, headers=None):
    req = Request(url, data=urlencode(data).encode() if data else None, headers=headers or {})
    try:
        res = http.open(req)
    except HTTPError as e:
        res = e
    body = res.read()
    return res.status if hasattr(res, "status") else res.code, res.headers, json.loads(body) if body else None

def get_code(scope):
    verifier, state = secrets.token_urlsafe(48), secrets.token_urlsafe(16)
    query = urlencode({"response_type": "code", "client_id": CLIENT_ID,
                       "redirect_uri": REDIRECT_URI, "scope": scope, "state": state,
                       "code_challenge": s256(verifier), "code_challenge_method": "S256"})
    _, headers, _ = call(f"{BASE}/authorize?{query}")
    back = parse_qs(urlparse(headers["Location"]).query)
    assert back["state"][0] == state, "state mismatch"
    return back["code"][0], verifier

def exchange(code, verifier):
    status, _, body = call(f"{BASE}/token", {"grant_type": "authorization_code",
        "code": code, "client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI,
        "code_verifier": verifier})
    return status, body

def orders(token):
    status, _, body = call(f"{BASE}/orders", headers={"Authorization": f"Bearer {token}"})
    return status, body

if __name__ == "__main__":
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Server)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    code, verifier = get_code("orders:read")
    status, body = exchange(code, verifier)
    print("1 token exchange :", status, body["token_type"], body["scope"])
    print("2 call API       :", *orders(body["access_token"]))
    print("3 reuse code     :", *exchange(code, verifier))
    code, _ = get_code("orders:read")
    print("4 stolen code    :", *exchange(code, "attacker-guess"))
    print("5 bad token      :", *orders("made-up"))
    code, verifier = get_code("profile")
    print("6 wrong scope    :", *orders(exchange(code, verifier)[1]["access_token"]))
```

Run it:

```bash
python3 lab/oauth_lab.py
```

Expected result:

```
1 token exchange : 200 Bearer orders:read
2 call API       : 200 {'orders': [101, 102]}
3 reuse code     : 400 {'error': 'invalid_grant'}
4 stolen code    : 400 {'error': 'invalid_grant'}
5 bad token      : 401 {'error': 'invalid_token'}
6 wrong scope    : 403 {'error': 'insufficient_scope'}
```

Now change it and see what happens:

1. Add token expiry. A token older than 60 seconds should get 401.
2. Add `POST /revoke`, then call the API with the revoked token.
3. Remove the PKCE comparison and run again. Watch line 4 succeed for the attacker.

## Troubleshooting

| Error | Likely cause | What to check |
|---|---|---|
| `redirect_uri` mismatch | URI differs from the registered one | Scheme, host, port, path and trailing slash |
| `invalid_grant` | Code expired or already used, or wrong verifier | Retries that send the code twice; verifier stored per login attempt |
| `invalid_client` | Wrong client ID or secret | Environment variables, rotated secret, how the server expects the secret to be sent |
| `invalid_scope` | Scope unknown or not allowed for this client | The client's registration |
| 401 from the API | Token expired, malformed or for another audience | Expiry and audience claims, clock skew |
| 403 from the API | Token is valid but lacks permission | Granted scopes against required scopes |

## Closing

Remember three things. The app gets a token, not your password. PKCE ties the code to the client that started the flow. The API has to validate every token it receives.

OAuth 2.1, which gathers these practices into one specification, was still an IETF draft when this was written.