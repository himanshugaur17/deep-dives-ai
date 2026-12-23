import json
from typing import Any

import tiktoken

from registry.bm25 import BM25, tokenize


def make_schema(
    name: str,
    toolkit: str,
    description: str,
    properties: dict[str, Any],
    required: list[str],
) -> dict[str, Any]:
    return {
        "name": name,
        "toolkit": toolkit,
        "description": description,
        "parameters": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
    }


def build_tool_catalog() -> list[dict[str, Any]]:
    # Hand-written "hero" tools: the ones our demo prompt actually needs.
    tools: list[dict[str, Any]] = [
        make_schema(
            name="GITHUB_STAR_REPO",
            toolkit="github",
            description="Star a GitHub repository on behalf of the authenticated user.",
            properties={
                "owner": {"type": "string", "description": "Owner of the repository"},
                "repo": {"type": "string", "description": "Name of the repository to star"},
            },
            required=["owner", "repo"],
        ),
        make_schema(
            name="GITHUB_CREATE_ISSUE",
            toolkit="github",
            description="Create a new issue in a GitHub repository with optional labels.",
            properties={
                "owner": {"type": "string", "description": "Owner of the repository"},
                "repo": {"type": "string", "description": "Name of the repository"},
                "title": {"type": "string", "description": "Title of the issue"},
                "body": {"type": "string", "description": "Markdown body of the issue"},
                "labels": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Labels to add to the issue",
                },
            },
            required=["owner", "repo", "title"],
        ),
        make_schema(
            name="SLACK_SEND_MESSAGE",
            toolkit="slack",
            description="Send a message to a Slack channel.",
            properties={
                "channel": {"type": "string", "description": "Channel name (e.g. #engineering) or channel ID"},
                "message": {"type": "string", "description": "Message to send"},
            },
            required=["channel", "message"],
        ),
        make_schema(
            name="JIRA_CREATE_ISSUE",
            toolkit="jira",
            description="Create a new Jira ticket (Bug, Task or Story) in a Jira project.",
            properties={
                "project_key": {"type": "string", "description": "Jira project key, e.g. ENG"},
                "summary": {"type": "string", "description": "Short summary of the ticket"},
                "issue_type": {
                    "type": "string",
                    "enum": ["Bug", "Task", "Story"],
                    "description": "Type of the ticket",
                },
                "priority": {
                    "type": "string",
                    "enum": ["Low", "Medium", "High", "Critical"],
                    "description": "Priority of the ticket",
                },
            },
            required=["project_key", "summary", "issue_type"],
        ),
        make_schema(
            name="GMAIL_SEND_EMAIL",
            toolkit="gmail",
            description="Send an email from the authenticated user's Gmail account.",
            properties={
                "to": {"type": "string", "description": "Recipient email address"},
                "subject": {"type": "string", "description": "Subject of the email"},
                "body": {"type": "string", "description": "Plain text or HTML body of the email"},
            },
            required=["to", "subject", "body"],
        ),
    ]

    # Generated CRUD tools: 8 toolkits x 6 resources x 5 verbs = 240 more,
    # so the catalog looks like a real registry (and costs like one).
    blueprints = {
        "github": ["pull_request", "branch", "release", "workflow", "webhook", "gist"],
        "slack": ["channel", "usergroup", "reminder", "bookmark", "reaction", "file_upload"],
        "jira": ["sprint", "board", "comment", "epic", "filter", "worklog"],
        "linear": ["issue", "cycle", "project", "roadmap", "label", "team_view"],
        "notion": ["page", "database", "block", "comment", "template", "workspace_user"],
        "stripe": ["customer", "invoice", "subscription", "refund", "payment_link", "coupon"],
        "gmail": ["draft", "label", "thread", "filter", "attachment", "signature"],
        "aws_s3": ["bucket", "object", "lifecycle_rule", "bucket_policy", "presigned_url", "tag_set"],
    }
    verbs = [
        ("CREATE", "Create a new {res} resource in {tk} with metadata and optional tags."),
        ("GET", "Fetch full details and current status of an existing {res} in {tk}."),
        ("LIST", "List and paginate {res} records in {tk} with optional status and date filters."),
        ("UPDATE", "Update configuration, ownership, or mutable fields on a {res} in {tk}."),
        ("DELETE", "Permanently delete or archive a {res} in {tk} by its unique identifier."),
    ]

    existing_names = {t["name"] for t in tools}

    for toolkit, resources in blueprints.items():
        for res in resources:
            for verb, desc_tpl in verbs:
                name = f"{toolkit.upper()}_{verb}_{res.upper()}"
                if name in existing_names:
                    continue
                existing_names.add(name)

                description = desc_tpl.format(res=res.replace("_", " "), tk=toolkit.title())
                required = ["workspace"] if verb == "LIST" else ["resource_id", "workspace"]

                tools.append(
                    make_schema(
                        name=name,
                        toolkit=toolkit,
                        description=description,
                        properties={
                            "resource_id": {"type": "string", "description": f"Unique ID of the {res} in {toolkit}"},
                            "workspace": {"type": "string", "description": f"Target {toolkit} workspace, org or namespace"},
                            "payload": {"type": "object", "description": f"Key-value attributes for the {verb.lower()} {res} operation"},
                            "dry_run": {"type": "boolean", "description": "If true, validate inputs without making changes"},
                        },
                        required=required,
                    )
                )

    return tools


# The search index behind search_tools: each tool becomes one BM25 "document".
# Example: GITHUB_STAR_REPO becomes the document
#   "GITHUB_STAR_REPO github Star a GitHub repository on behalf of the authenticated user."
#   -> ["github", "star", "repo", "github", "star", "a", "github", "repository", "on", ...]
class ToolIndex:
    def __init__(self, tools: list[dict[str, Any]]):
        self.tools = tools
        self.by_name = {t["name"]: t for t in tools}
        docs = [tokenize(f"{t['name']} {t['toolkit']} {t['description']}") for t in tools]
        self.bm25 = BM25(docs)

    # Example: search("star github repository", 2) -> [GITHUB_STAR_REPO schema, ...]
    def search(self, query: str, limit: int = 5) -> list[dict[str, Any]]:
        top_indexes = self.bm25.top_k(tokenize(query), limit)
        return [self.tools[i] for i in top_indexes]

    # Example: get("GITHUB_STAR_REPO") -> its schema;  get("NOT_A_TOOL") -> None
    def get(self, tool_name: str) -> dict[str, Any] | None:
        return self.by_name.get(tool_name)


if __name__ == "__main__":
    catalog = build_tool_catalog()
    print(f"Total tools: {len(catalog)}")

    # Count how many tokens each schema costs when it's sent to the LLM as JSON.
    enc = tiktoken.get_encoding("o200k_base")
    token_counts = [len(enc.encode(json.dumps(t))) for t in catalog]

    hero_counts = token_counts[:5]
    generated_counts = token_counts[5:]

    print(f"Hero tools:      min {min(hero_counts)}, avg {sum(hero_counts) / len(hero_counts):.1f}, max {max(hero_counts)} tokens")
    print(f"Generated tools: min {min(generated_counts)}, avg {sum(generated_counts) / len(generated_counts):.1f}, max {max(generated_counts)} tokens")
    print(f"All tools:       avg {sum(token_counts) / len(token_counts):.1f} tokens per schema")
    print(f"Whole catalog:   {sum(token_counts):,} tokens")

    # M2: search the catalog, and compare our BM25 ranking with the rank_bm25 library.
    from rank_bm25 import BM25Okapi

    index = ToolIndex(catalog)
    lib = BM25Okapi(index.bm25.docs)
    queries = [
        "star github repository",
        "send slack message",
        "create issue",
        "notify the team that the build is broken",
    ]
    for query in queries:
        ours = [t["name"] for t in index.search(query, 5)]
        lib_scores = lib.get_scores(tokenize(query))
        lib_top = sorted(range(len(catalog)), key=lambda i: lib_scores[i], reverse=True)[:5]
        theirs = [catalog[i]["name"] for i in lib_top]
        print(f"\nQuery: {query!r}")
        print(f"  ours:      {ours}")
        print(f"  rank_bm25: {theirs}  ({'same' if ours == theirs else 'DIFFERENT'})")
