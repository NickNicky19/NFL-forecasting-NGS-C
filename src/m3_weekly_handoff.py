"""Resolve the two established asynchronous owner routes for a registered M3 run."""
from pathlib import Path
import re
from m3_reception_delivery_window import canonical, instant, require, sha


REPOS={"B":"NickNicky19/NFL-forecasting-V2","website":"NickNicky19/nicks-expert-nfl-picks"}


def routes(work, binding, state):
    """Read retained owner bytes committed by the active account; no lookup or attendance poll."""
    spec=binding["handoff"]
    require(spec["mode"]=="PUBLISHED_OWNER_ROUTES_V1" and set(spec["owners"])==set(REPOS)
            and sha(canonical(spec))==state["owner_route_sha256"],"Unbound recipient routes")
    for owner,repo in REPOS.items():
        record=spec["owners"][owner]
        require(record["account"] and record["product"]==binding["product"] and
                instant(record["valid_until_UTC"])>=instant(binding["cohort"]["issue_by"]),
                "Recipient account scope or period unavailable")
        url=r"https://github\.com/"+re.escape(repo)+r"/blob/[a-f0-9]{40}/[a-zA-Z0-9_./-]+"
        require(re.fullmatch(url,record["immutable_owner_source"]) is not None,
                "Expected immutable recipient-owned contract")
        base=Path(work).resolve()
        path=(base/record["wire_file"]).resolve()
        require(path.is_relative_to(base) and path.is_file() and path.stat().st_size==record["bytes"] and
                sha(path.read_bytes())==record["wire_sha256"],"Recipient evidence bytes unavailable")
    # Pre-issue model and source admission still uses actual website-verified bodies after the fit.
    return spec["owners"]
