"""Every endpoint needs a login unless it is on the public list; /api/admin/* needs the admin role.

Guards against a new endpoint that forgets `CurrentUser` (the repository is public, the server is not)."""

from fastapi.routing import APIRoute

from app.main import create_app

PUBLIC = {
    ("GET", "/api/health"),
    ("GET", "/api/auth/config"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/register"),
    ("POST", "/api/auth/logout"),
    # home page status panel (shown before login): no user data
    ("GET", "/api/system/status"),
    ("GET", "/api/system/llm"),
    ("POST", "/api/system/worker-check"),
    ("GET", "/api/jobs/{job_id}"),  # diagnostic 'ping' jobs only
}


def _routes(routes):
    for r in routes:
        if isinstance(r, APIRoute):
            yield r
        elif hasattr(r, "original_router"):  # FastAPI >= 0.16x includes routers lazily
            yield from _routes(r.original_router.routes)


def _deps(dependant, acc):
    for sub in dependant.dependencies:
        acc.add(getattr(sub.call, "__name__", ""))
        _deps(sub, acc)
    return acc


def _table():
    out = {}
    for r in _routes(create_app().routes):
        names = _deps(r.dependant, set())
        for m in r.methods:
            out[(m, r.path)] = names
    return out


def test_route_walker_sees_the_whole_api():
    assert len(_table()) > 40


def test_only_listed_endpoints_are_public():
    public = {k for k, deps in _table().items() if "current_user" not in deps}
    assert public == PUBLIC


def test_admin_endpoints_require_the_admin_role():
    admin = {k: deps for k, deps in _table().items() if k[1].startswith("/api/admin")}
    assert admin and all("admin_user" in deps for deps in admin.values())
