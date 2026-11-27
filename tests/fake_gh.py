#!/usr/bin/env python3
"""A pretend gh: the few REST paths barnraise uses, backed by a JSON file."""
import base64, hashlib, json, os, re, sys, time
from urllib.parse import parse_qs, urlsplit

path_db = os.environ["FAKE_DB"]
with open(path_db) as f:
    db = json.load(f)
args = sys.argv[1:]
if args[:2] == ["api", "graphql"]:
    fields = dict(a.split("=", 1) for f, a in zip(args, args[1:]) if f in ("-f", "-F"))
    db["log"].append({"method": "QUERY", "path": "graphql", "body": json.dumps(fields), "host": os.environ.get("GH_HOST")})
    route = f"repos/{fields['owner']}/{fields['name']}/issues/{fields['number']}/comments"
    nodes = []
    for c in db["comments"].get(route, []):
        if c.get("history") == "missing":
            continue
        edited = c.get("updated_at") != c.get("created_at")
        version = {"editedAt": c.get("created_at"), "deletedAt": None, "diff": c.get("original", c["body"])}
        if c.get("history") == "deleted":
            version.update(deletedAt=c.get("updated_at"), diff=None)
        if c.get("history") == "truncated":
            version["editedAt"] = c.get("updated_at")
        nodes.append({"url": c["html_url"], "createdAt": c.get("created_at"),
                      "lastEditedAt": c.get("updated_at") if edited else None,
                      "userContentEdits": {"nodes": [version] if edited else []}})
    start = int(fields.get("after", "0"))
    out = {"data": {"repository": {"issue": {"comments": {
        "pageInfo": {"hasNextPage": start + 100 < len(nodes), "endCursor": str(start + 100)},
        "nodes": nodes[start:start + 100]}}}}}
    if db.get("graphql") == "error":
        out = {"errors": [{"message": "no"}], "data": None}
    if db.get("graphql") == "partial":          # errors beside plausible data
        out["errors"] = [{"message": "some of this is missing"}]
    with open(path_db, "w") as f:
        json.dump(db, f)
    print(json.dumps(out))
    sys.exit(0)
assert args[0] == "api" and args[1] == "--method", args
method, url = args[2], urlsplit(args[3])
route, query = url.path, parse_qs(url.query)
body = sys.stdin.read() if "--input" in args else ""
db["log"].append({"method": method, "path": args[3], "body": body, "host": os.environ.get("GH_HOST")})


def done(out=None, code=0, err=""):
    with open(path_db, "w") as f:
        json.dump(db, f)
    if err:
        print(err, file=sys.stderr)
    if out is not None:
        sys.stdout.write(out if isinstance(out, str) else json.dumps(out))
    sys.exit(code)


def page(items):
    n, size = int(query.get("page", ["1"])[0]), int(query.get("per_page", ["30"])[0])
    done(items[(n - 1) * size:n * size])


mode = db.get("post_mode", "ok")
if method == "POST":
    if mode == "refused":
        done(code=1, err="gh: Forbidden (HTTP 403)")
    if mode == "lost":                       # failed and nothing was created
        done(code=1, err="error connecting to api.github.com")
    data = json.loads(body)
    items = db["comments"].setdefault(route, [])
    url_ = f"https://github.test/{route}/{len(items) + 1}"
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    item = {"body": data["body"], "html_url": url_, "user": {"login": db["me"]},
            "created_at": stamp, "updated_at": stamp}
    if "title" in data:
        item["labels"] = [{"name": n} for n in data["labels"]] if mode != "nolabel" else []
    # another donor's claim lands just before ours
    if rival := db.pop("rival", None):
        items.append(rival)
    items.append(item)
    if mode == "timeout_after":              # created, but the answer was lost
        done(code=1, err="error connecting to api.github.com")
    done(item)

if route == "user":
    done({"login": db["me"], "type": "User"})
if m := re.fullmatch(r"repos/[^/]+/[^/]+/issues/\d+/comments", route):
    page(db["comments"].get(route, []))
if re.fullmatch(r"repos/[^/]+/[^/]+/issues", route):
    page(db["comments"].get(route, []))
if route == "search/issues":
    user = re.search(r"user:([A-Za-z0-9-]+)", query["q"][0]).group(1)
    done(db.get("search", {}).get(user, {"total_count": 0, "incomplete_results": False, "items": []}))
if route in db["get"]:
    value = db["get"][route]
    if "--jq" in args:
        assert args[args.index("--jq") + 1] == ".content"
        done(value["content"] + "\n")
    done(value)
done(code=1, err="gh: Not Found (HTTP 404)")
