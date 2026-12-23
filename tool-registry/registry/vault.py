import time
import uuid

# The server's trust boundary: who is calling, and which credentials they have.
# Nothing in this file is ever sent to the LLM.

# opaque session token -> user_id
# The client only ever holds the token. The user_id is decided HERE, on the server.
SESSION_TOKENS: dict[str, str] = {
    "tok_alice_secret": "user_a",
    "tok_bob_secret": "user_b",
}

# (user_id, toolkit) -> that user's credentials for that toolkit
# all this would have been saved into the database
#   alice: github (EXPIRED), slack, jira   -> no gmail on purpose
#   bob:   github, gmail
CONNECTED_ACCOUNTS: dict[tuple[str, str], dict] = {
    ("user_a", "github"): {
        "access_token": "gho_alice_old",
        "refresh_token": "ghr_alice",
        "scope": "read, write",
        "expires_at": time.time() - 60,  # expired 60s ago
    },
    ("user_a", "slack"): {
        "access_token": "xoxp_alice_slack",
        "refresh_token": "xoxe_alice",
        "scope": "read, write",
        "expires_at": time.time() + 600,  # expires in 600s
    },
    ("user_a", "jira"): {
        "access_token": "jira_alice_valid",
        "refresh_token": "jirar_alice",
        "scope": "read, write",
        "expires_at": time.time() + 600,  # expires in 600s
    },
    ("user_b", "github"): {
        "access_token": "gho_bob_valid",
        "refresh_token": "ghr_bob",
        "scope": "read, write",
        "expires_at": time.time() + 600,  # expires in 600s
    },
    ("user_b", "gmail"): {
        "access_token": "ya29_bob_gmail",
        "refresh_token": "1//bob_gmail",
        "scope": "read, write",
        "expires_at": time.time() + 600,  # expires in 600s
    },
}


# The caller is not who they say they are (missing / malformed / unknown token).
# In the MCP server this becomes a 401-style error.
class AuthError(Exception):
    pass


# The caller is fine, but has not connected this app yet.
# Not a crash: the agent shows connect_url to the user ("connect Gmail here: ...").
class ConnectionRequiredError(Exception):
    def __init__(self, user_id: str, toolkit: str, connect_url: str):
        super().__init__(f"{toolkit} is not connected. Connect it here: {connect_url}")
        self.user_id = user_id
        self.toolkit = toolkit
        self.connect_url = connect_url


# Turn the HTTP Authorization header into a user_id.
# Example:
#   derive_user_id("Bearer tok_alice_secret") -> "user_a"
#   derive_user_id("Bearer tok_forged")       -> AuthError (unknown token)
#   derive_user_id("Basic abc")               -> AuthError (not a Bearer header)
#   derive_user_id(None)                      -> AuthError (no header at all)
def derive_user_id(auth_header: str | None) -> str:
    if auth_header is None:
        raise AuthError("Missing Authorization header")

    if not auth_header.startswith("Bearer "):
        raise AuthError("Authorization header must look like 'Bearer <token>'")

    token = auth_header[len("Bearer "):].strip()  # "Bearer tok_alice_secret" -> "tok_alice_secret"
    if token == "":
        raise AuthError("Empty bearer token")

    user_id = SESSION_TOKENS.get(token)  # None if the token is unknown
    if user_id is None:
        raise AuthError("Unknown session token")  # never put the token itself in the message
    return user_id


# Find this user's token for this toolkit, refreshing it if it has expired.
# Returns (access_token, was_refreshed).
# Example:
#   resolve_oauth_token("user_a", "github") -> ("gho_3f9a1c2b", True)   expired, so refreshed
#   resolve_oauth_token("user_a", "github") -> ("gho_3f9a1c2b", False)  same token, still valid
#   resolve_oauth_token("user_a", "gmail")  -> ConnectionRequiredError  alice never connected gmail
def resolve_oauth_token(user_id: str, toolkit: str) -> tuple[str, bool]:
    record = CONNECTED_ACCOUNTS.get((user_id, toolkit))  # the key is a tuple
    if record is None:
        # Random one-time "state" instead of the user_id: URLs end up in browser history and logs.
        # A real server would remember state -> user_id until the OAuth callback comes back.
        state = uuid.uuid4().hex[:8]
        connect_url = f"https://registry.local/connect/{toolkit}?state={state}"
        raise ConnectionRequiredError(user_id, toolkit, connect_url)

    if record["expires_at"] < time.time():
        # "Refresh": a real server would send record["refresh_token"] to GitHub's token endpoint.
        # record is the SAME dict that sits inside CONNECTED_ACCOUNTS (a reference, not a copy),
        # so these two lines change the stored account. That's why the next call is not refreshed.
        record["access_token"] = f"gho_{uuid.uuid4().hex[:8]}"
        record["expires_at"] = time.time() + 3600  # valid for another hour
        return record["access_token"], True

    return record["access_token"], False


# Pretend to call the real API (GitHub, Slack, ...) with the user's token.
# The server log sees a MASKED token; the returned dict (which goes back to the LLM) has NO token.
# Example:
#   execute_downstream_api("user_a", "github", "GITHUB_STAR_REPO", {"owner": "ComposioHQ", "repo": "composio"}, "gho_3f9a1c2b", True)
#   prints:  [AUDIT] user=user_a tool=GITHUB_STAR_REPO token=gho_3f9a1c... refreshed=True
#   returns: {"status": "success", "executed_as_user": "user_a", "tool": "GITHUB_STAR_REPO", ...}
def execute_downstream_api(
    user_id: str,
    toolkit: str,
    tool_name: str,
    arguments: dict,
    oauth_token: str,
    was_refreshed: bool,
) -> dict:
    masked_token = oauth_token[:10] + "..."
    print(f"[AUDIT] user={user_id} tool={tool_name} token={masked_token} refreshed={was_refreshed}")
    return {
        "status": "success",
        "executed_as_user": user_id,
        "toolkit": toolkit,
        "tool": tool_name,
        "arguments": arguments,
        "result": f"{tool_name} completed (simulated)",
    }


if __name__ == "__main__":
    # 1. identity: header -> user_id
    print(derive_user_id("Bearer tok_alice_secret"))  # user_a
    for bad_header in ["Bearer tok_forged", None, "Basic abc", "Bearer "]:
        try:
            derive_user_id(bad_header)
            print(f"FAIL: {bad_header!r} was accepted")
        except AuthError as e:
            print(f"OK, rejected {bad_header!r}: {e}")

    # 2. credentials: refresh once, then reuse
    token, refreshed = resolve_oauth_token("user_a", "github")
    print(f"alice github: {token} refreshed={refreshed}")  # new gho_xxxxxxxx, True
    token, refreshed = resolve_oauth_token("user_a", "github")
    print(f"alice github: {token} refreshed={refreshed}")  # same token, False

    # 3. not connected -> connect link
    try:
        resolve_oauth_token("user_a", "gmail")
        print("FAIL: alice has no gmail, but got a token")
    except ConnectionRequiredError as e:
        print(f"OK, alice gmail: {e}")

    # 4. bob has gmail, so the refusal above is per-user, not a gmail block
    print(f"bob gmail: {resolve_oauth_token('user_b', 'gmail')}")  # ('ya29_bob_gmail', False)

    # 5. the result that goes back to the LLM must not contain the token
    result = execute_downstream_api(
        "user_a", "github", "GITHUB_STAR_REPO", {"owner": "ComposioHQ", "repo": "composio"}, token, refreshed
    )
    print(result)
    print("token leaked into result!" if token in str(result) else "OK, no token in result")
