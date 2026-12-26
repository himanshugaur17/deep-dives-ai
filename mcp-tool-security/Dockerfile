FROM python:3.13-slim

# The company proxy re-signs TLS, so pip needs the corporate CA to reach PyPI.
# It's mounted only for this one command: it's not copied into the image or the repo.
RUN --mount=type=secret,id=corp_ca,target=/tmp/corp-ca.pem \
    PIP_CERT=/tmp/corp-ca.pem pip install --no-cache-dir fastmcp==4.2.11

# a normal user instead of root, so the uid is no longer mine (501) or root's (0)
RUN useradd --create-home app
USER app
WORKDIR /app

# copy ONLY the server code: `COPY . .` would bake victim_home and .venv into the image.
# --chown: my files are -rw-r----- (no "others" read), so without it the app user can't read them.
COPY --chown=app:app server/ server/
CMD ["python", "-m", "server.issue_server"]
