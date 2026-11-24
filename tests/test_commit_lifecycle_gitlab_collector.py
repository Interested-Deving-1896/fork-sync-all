"""Mocked tests for the read-only GitLab commit evidence collector."""
import json
from email.message import Message
import pytest
from scripts.collect_gitlab_commit_evidence import CollectionError, _validate_url, collect
SHA="a"*40
ROOT="https://gitlab.com/api/v4"
class Response:
    def __init__(self,payload,next_page=""):
        self.body=json.dumps(payload).encode(); self.headers=Message()
        if next_page: self.headers["X-Next-Page"]=next_page
    def __enter__(self): return self
    def __exit__(self,*args): return False
    def read(self): return self.body
def make_opener(responses):
    seen=[]
    def opener(request,timeout=30):
        seen.append(request)
        if request.full_url not in responses: raise AssertionError(f"unexpected request: {request.full_url}")
        return responses[request.full_url]
    opener.seen=seen
    return opener
def test_collects_paginated_latest_statuses():
    first=f"{ROOT}/projects/group%2Fproject/repository/commits/{SHA}/statuses?all=true&per_page=100&page=1"
    second=first.rsplit("page=",1)[0]+"page=2"
    opener=make_opener({first:Response([{"name":"ci","status":"pending","created_at":"2026-01-01T00:00:00Z"}],"2"),
                        second:Response([{"name":"ci","status":"success","created_at":"2026-01-02T00:00:00Z","target_url":"https://ci.example/job/1"},
                                         {"name":"lint","status":"failed","created_at":"2026-01-02T00:00:00Z"}])})
    result=collect("group/project",SHA,opener=opener)
    assert result["collection_complete"] is True
    assert result["check_runs"] == []
    assert [(x["context"],x["state"]) for x in result["commit_statuses"]]==[("ci","success"),("lint","failed")]
    assert all(r.get_method()=="GET" for r in opener.seen)
def test_rejects_pagination_that_escapes_project():
    unsafe=f"{ROOT}/projects/other/repository/commits/{SHA}/statuses?page=2"
    with pytest.raises(CollectionError,match="escapes"):
        _validate_url(unsafe,ROOT,"group/project")

def test_collects_nested_namespace_project_path():
    url=f"{ROOT}/projects/group%2Fsubgroup%2Fproject/repository/commits/{SHA}/statuses?all=true&per_page=100&page=1"
    opener=make_opener({url:Response([{"name":"pipeline","status":"success","created_at":"2026-01-02T00:00:00Z"}])})
    result=collect("group/subgroup/project",SHA,opener=opener)
    assert result["collection_complete"] is True
    assert result["repository"] == "group/subgroup/project"
    assert opener.seen[0].full_url == url
\ndef test_same_timestamp_conflicting_states_fail_closed():
    url=f"{ROOT}/projects/group%2Fproject/repository/commits/{SHA}/statuses?all=true&per_page=100&page=1"
    opener=make_opener({url:Response([{"name":"ci","status":"success","created_at":"2026-01-01T00:00:00Z"},
                                     {"name":"ci","status":"failed","created_at":"2026-01-01T00:00:00Z"}])})
    result=collect("group/project",SHA,opener=opener)
    assert result["collection_complete"] is False
    assert any("conflicting states" in e for e in result["errors"])
def test_invalid_identity_rejected_before_request():
    with pytest.raises(ValueError): collect("group/project","bad",opener=lambda *a,**k:pytest.fail("network call"))
    with pytest.raises(ValueError): collect("../project",SHA,opener=lambda *a,**k:pytest.fail("network call"))
    with pytest.raises(ValueError): collect("group/../project",SHA,opener=lambda *a,**k:pytest.fail("network call"))
def test_unexpected_payload_shape_fails_closed():
    url=f"{ROOT}/projects/group%2Fproject/repository/commits/{SHA}/statuses?all=true&per_page=100&page=1"
    result=collect("group/project",SHA,opener=make_opener({url:Response({"statuses":[]})}))
    assert result["collection_complete"] is False
    assert "unexpected shape" in result["errors"][0]
