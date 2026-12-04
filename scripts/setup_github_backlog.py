"""Load docs/requirements/backlog.csv into GitHub: labels, milestones, issues and a Projects (v2) board.

Usage (PowerShell, from the repo root):
    $env:GH_TOKEN = "<classic token with scopes: repo, project>"
    python scripts/setup_github_backlog.py --dry-run     # show what would happen
    python scripts/setup_github_backlog.py               # do it

Safe to re-run: existing labels, milestones, issues (matched by title) and the project are reused.
Issues whose CSV status is "Done" are closed. GitHub records the close date as the import date,
not the date the work was finished; each issue body says so.
The token is read from the environment only and is never printed.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = os.environ.get("GH_REPO", "nypucjiam-create/ScamShield")
PROJECT_TITLE = "ScamShield KZ"
ROOT = Path(__file__).resolve().parent.parent
BACKLOG = ROOT / "docs" / "requirements" / "backlog.csv"

MILESTONES = {
    "M1": "M1 Foundation",
    "M2": "M2 Core security MVP",
    "M3": "M3 Extended functionality",
    "M4": "M4 Commercial SaaS",
    "M5": "M5 Quality and deployment",
    "Post-MVP": "Post-MVP",
}
STATUS_TO_BOARD = {"Done": "Done", "In progress": "In Progress", "To do": "Todo"}
LABEL_COLORS = {"type": "5319e7", "priority": "d93f0b", "area": "0e8a16", "status": "fbca04"}


class GitHub:
    def __init__(self, token: str, dry_run: bool) -> None:
        self.token = token
        self.dry = dry_run

    def _req(self, method: str, url: str, body: object | None = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "scamshield-backlog-setup",
            },
        )
        try:
            with urllib.request.urlopen(req) as r:
                raw = r.read()
                return r.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raw = e.read()
            return e.code, json.loads(raw) if raw else None

    def rest(self, method: str, path: str, body: object | None = None):
        if self.dry and method != "GET":
            print(f"  [dry-run] {method} {path}")
            return 200, {"number": 0, "node_id": "DRY", "id": 0}
        status, data = self._req(method, f"https://api.github.com{path}", body)
        if status >= 400:
            sys.exit(f"GitHub API error {status} on {method} {path}: {data}")
        if method != "GET":
            time.sleep(0.4)  # stay below the secondary rate limit for content creation
        return status, data

    def graphql(self, query: str, variables: dict | None = None, mutation: bool = False):
        if self.dry and mutation:
            print("  [dry-run] GraphQL mutation")
            return {}
        status, data = self._req("POST", "https://api.github.com/graphql", {"query": query, "variables": variables or {}})
        if status >= 400 or (data and data.get("errors")):
            sys.exit(f"GraphQL error {status}: {data}")
        return data["data"]

    def paged(self, path: str) -> list[dict]:
        items, page = [], 1
        while True:
            sep = "&" if "?" in path else "?"
            _, data = self.rest("GET", f"{path}{sep}per_page=100&page={page}")
            items += data
            if len(data) < 100:
                return items
            page += 1


def read_backlog() -> list[dict]:
    with BACKLOG.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def labels_for(row: dict) -> list[str]:
    out = [f"type: {row['Type'].lower()}", f"priority: {row['Priority'].lower()}"]
    out += [f"area: {a.strip()}" for a in row["Labels"].split(";") if a.strip()]
    if row["Status"] == "In progress":
        out.append("status: in progress")
    return out


def issue_body(row: dict) -> str:
    return (
        f"**Milestone:** {MILESTONES[row['Milestone']]}  \n"
        f"**Priority (MoSCoW):** {row['Priority']}  \n"
        f"**Estimate:** {row['Estimate (points)']} story points  \n"
        f"**Status at import:** {row['Status']}\n\n"
        "Imported from `docs/requirements/backlog.csv` by `scripts/setup_github_backlog.py`. "
        "For items imported as Done, the GitHub close date is the import date, not the date the work was finished."
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="print planned changes without writing")
    ap.add_argument("--no-project", action="store_true", help="skip the Projects board")
    args = ap.parse_args()

    token = os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("Set GH_TOKEN first (classic token with scopes: repo, project).")
    gh = GitHub(token, args.dry_run)
    rows = read_backlog()

    _, repo = gh.rest("GET", f"/repos/{REPO}")
    if not repo.get("permissions", {}).get("push"):
        sys.exit(f"The token has no write access to {REPO}.")
    print(f"Repository {REPO} (private={repo['private']}), {len(rows)} backlog rows")

    existing = {lab["name"] for lab in gh.paged(f"/repos/{REPO}/labels")}
    for name in sorted({lab for r in rows for lab in labels_for(r)}):
        if name not in existing:
            print(f"label + {name}")
            gh.rest("POST", f"/repos/{REPO}/labels", {"name": name, "color": LABEL_COLORS[name.split(":")[0]]})

    ms = {m["title"]: m["number"] for m in gh.paged(f"/repos/{REPO}/milestones?state=all")}
    for key, title in MILESTONES.items():
        if title not in ms:
            print(f"milestone + {title}")
            _, m = gh.rest("POST", f"/repos/{REPO}/milestones", {"title": title, "description": f"Backlog milestone {key}"})
            ms[title] = m["number"]

    issues = {i["title"]: i for i in gh.paged(f"/repos/{REPO}/issues?state=all") if "pull_request" not in i}
    created: list[tuple[dict, dict]] = []
    for row in rows:
        title = row["Title"]
        issue = issues.get(title)
        if issue is None:
            print(f"issue + {title}")
            _, issue = gh.rest(
                "POST",
                f"/repos/{REPO}/issues",
                {"title": title, "body": issue_body(row), "labels": labels_for(row), "milestone": ms[MILESTONES[row["Milestone"]]]},
            )
        if row["Status"] == "Done" and issue.get("state") != "closed":
            print(f"close  {title}")
            gh.rest("PATCH", f"/repos/{REPO}/issues/{issue['number']}", {"state": "closed", "state_reason": "completed"})
        created.append((row, issue))

    if args.no_project:
        print("Done (project skipped).")
        return

    viewer = gh.graphql("query { viewer { id login projectsV2(first: 50) { nodes { id title number url } } } }")["viewer"]
    project = next((p for p in viewer["projectsV2"]["nodes"] if p["title"] == PROJECT_TITLE), None)
    if project is None:
        print(f"project + {PROJECT_TITLE}")
        res = gh.graphql(
            "mutation($o: ID!, $t: String!) { createProjectV2(input: {ownerId: $o, title: $t}) { projectV2 { id number url } } }",
            {"o": viewer["id"], "t": PROJECT_TITLE},
            mutation=True,
        )
        if args.dry_run:
            print("Dry run finished.")
            return
        project = res["createProjectV2"]["projectV2"]
        gh.graphql(
            "mutation($p: ID!, $r: ID!) { linkProjectV2ToRepository(input: {projectId: $p, repositoryId: $r}) { clientMutationId } }",
            {"p": project["id"], "r": repo["node_id"]},
            mutation=True,
        )

    node = gh.graphql(
        """query($p: ID!) { node(id: $p) { ... on ProjectV2 {
             field(name: "Status") { ... on ProjectV2SingleSelectField { id options { id name } } }
             items(first: 100) { nodes { content { ... on Issue { id } } } } } } }""",
        {"p": project["id"]},
    )["node"]
    options = {o["name"]: o["id"] for o in node["field"]["options"]}
    on_board = {n["content"]["id"] for n in node["items"]["nodes"] if n.get("content")}

    for row, issue in created:
        if issue["node_id"] in on_board:
            continue
        item = gh.graphql(
            "mutation($p: ID!, $c: ID!) { addProjectV2ItemById(input: {projectId: $p, contentId: $c}) { item { id } } }",
            {"p": project["id"], "c": issue["node_id"]},
            mutation=True,
        )
        option = options.get(STATUS_TO_BOARD[row["Status"]])
        if item and option:
            gh.graphql(
                """mutation($p: ID!, $i: ID!, $f: ID!, $o: String!) { updateProjectV2ItemFieldValue(input: {
                     projectId: $p, itemId: $i, fieldId: $f, value: {singleSelectOptionId: $o}}) { clientMutationId } }""",
                {"p": project["id"], "i": item["addProjectV2ItemById"]["item"]["id"], "f": node["field"]["id"], "o": option},
                mutation=True,
            )
        print(f"board  {row['Status']:<11} {row['Title']}")

    print(f"Done. Board: {project.get('url', '(see Projects tab)')}")


if __name__ == "__main__":
    main()
