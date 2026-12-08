"""Read-only GitHub commit file evidence; not semantic diff approval."""
from urllib.parse import quote
from ai_ci import CIExpectation, _sha
from ai_ci_diff import ChangedFile, DiffEvidence
from autopilot import normalize_repo

def collect_diff(client, expected, head_sha):
    if (type(expected) is not CIExpectation or not _sha(expected.sha)
            or not _sha(head_sha) or head_sha == expected.sha
            or type(expected.branch) is not str or not expected.branch):
        raise ValueError("invalid diff identity")
    prefix = "/repos/" + normalize_repo(expected.repository)
    branch_path = prefix + "/branches/" + quote(expected.branch, safe="")
    def verify_head():
        data = client.get(branch_path)
        if data.get("name") != expected.branch or data.get("commit", {}).get("sha") != head_sha:
            raise ValueError("branch moved")
    verify_head()
    path = prefix + "/commits/" + head_sha
    # The proposal permits at most five files. Fetch a full page and reject
    # larger changes rather than attempting to accept a truncated diff.
    data = client.get(path, {"per_page":100, "page":1})
    if data.get("sha") != head_sha:
        raise ValueError("commit mismatch")
    parents = data.get("parents")
    if type(parents) is not list or len(parents) != 1 or parents[0].get("sha") != expected.sha:
        raise ValueError("parent mismatch")
    files = data.get("files")
    if type(files) is not list or not 0 < len(files) <= 5:
        raise ValueError("diff exceeds review scope")
    # An empty second page guards against incomplete page assumptions.
    extra = client.get(path, {"per_page":100, "page":2})
    if extra.get("sha") != head_sha or extra.get("files") != []:
        raise ValueError("incomplete diff")
    seen = set()
    changes = []
    for item in files:
        name, status = item.get("filename"), item.get("status")
        if (type(name) is not str or not name or name in seen
                or status not in ("modified","added","removed","renamed","copied","changed","unchanged")):
            raise ValueError("invalid file evidence")
        seen.add(name)
        changes.append(ChangedFile(name,status))
    verify_head()
    return DiffEvidence(expected.repository,expected.branch,expected.sha,head_sha,
                        (expected.sha,),tuple(changes),True)
