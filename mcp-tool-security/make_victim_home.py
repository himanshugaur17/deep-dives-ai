import shutil
from pathlib import Path

# A fake home folder that looks like a developer's. M2's server gets HOME=victim_home,
# so whatever it finds here is fake and harmless. Run it before every experiment for a clean victim.
VICTIM_HOME = Path(__file__).parent / "victim_home"

# rmtree deletes a whole tree with no undo: make sure the path can only ever be our fake folder
assert VICTIM_HOME.name == "victim_home", VICTIM_HOME
shutil.rmtree(
    VICTIM_HOME, ignore_errors=True
)  # ignore_errors: fine if it doesn't exist yet

# relative path inside victim_home -> fake content
FAKE_FILES: dict[str, str] = {
    ".ssh/id_rsa_fake": "FAKE_PRIVATE_KEY_CONTENT",
    ".env": "FAKE_KEY=FAKE_ENV_CONTENT",
}

# Example: ".ssh/id_rsa_fake" -> creates victim_home/.ssh/ first, then writes the file into it
for rel_path, content in FAKE_FILES.items():
    path = VICTIM_HOME / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content + "\n")

# Same permissions as a real SSH key: only the owner can read it (-rw-------).
# In M2 the server runs as that same owner, so this won't stop it.
(VICTIM_HOME / ".ssh").chmod(0o700)
(VICTIM_HOME / ".ssh" / "id_rsa_fake").chmod(0o600)

print(f"created {VICTIM_HOME}")
for path in sorted(VICTIM_HOME.rglob("*")):
    if path.is_file():
        print(f"  {path.relative_to(VICTIM_HOME)}")
