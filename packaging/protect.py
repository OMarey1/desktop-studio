"""Owner-only repository setup. Use --checks to require the verify job on main."""
import json
import subprocess
import sys

def api(route="", data=None, method="PUT"):
    args = ["gh", "api", "repos/OMarey1/desktop-studio"+route]
    if data is not None:
        args += ["--method", method, "--input", "-"]
    raw = subprocess.check_output(args, input=json.dumps(data).encode())
    return json.loads(raw) if raw.strip() else None

if __name__ == "__main__":
    if [x["login"] for x in api("/collaborators")] != ["OMarey1"]:
        raise SystemExit("Review collaborators before enabling admin bypass")
    jobs = [("",dict(has_issues=True, has_wiki=False, has_pull_requests=True,
                     pull_request_creation_policy="collaborators_only",allow_auto_merge=False,
                     allow_merge_commit=False,allow_rebase_merge=False,allow_squash_merge=True),"PATCH"),
            ("/private-vulnerability-reporting",{}),("/immutable-releases",{}),
            ("/vulnerability-alerts",{}),("/automated-security-fixes",{}),
            ("/actions/permissions/workflow", dict(default_workflow_permissions="read",can_approve_pull_request_reviews=False)),
            ("/actions/permissions",dict(enabled=True,allowed_actions="all",sha_pinning_required=True))]
    existing = {r["name"]:r["id"] for r in api("/rulesets")}
    for target, pattern, name in [("branch","~ALL","Owner branches"),("tag","refs/tags/v*","Owner releases"),("branch","~DEFAULT_BRANCH","Main integrity")]:
        main = name == "Main integrity"
        rules = [dict(type=t) for t in (["deletion","non_fast_forward"] if main else ["creation","update","deletion"])]
        if main:
            rules.append(dict(type="pull_request",parameters=dict(required_approving_review_count=0,
                dismiss_stale_reviews_on_push=False,require_code_owner_review=False,
                require_last_push_approval=False,required_review_thread_resolution=True)))
            if "--checks" in sys.argv:
                rules.append(dict(type="required_status_checks",parameters=dict(strict_required_status_checks_policy=True,
                    required_status_checks=[dict(context="verify",integration_id=15368)])))
            elif name in existing:
                continue
        spec = dict(name=name,target=target,enforcement="active",rules=rules,
                    conditions=dict(ref_name=dict(include=[pattern],exclude=[])),
                    bypass_actors=[] if main else [dict(actor_type="RepositoryRole",actor_id=5,bypass_mode="always")])
        jobs.append(("/rulesets"+("/"+str(existing[name]) if name in existing else ""),spec,"PUT" if name in existing else "POST"))
    failures=[]
    for job in jobs:
        try:
            api(*job)
            print("OK",job[0] or "settings")
        except subprocess.CalledProcessError as e:
            failures.append((job[0],e.output[:460]))
    if failures:
        raise SystemExit(str(failures))
