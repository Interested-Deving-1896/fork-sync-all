import hashlib,json,subprocess,sys
from pathlib import Path
SCRIPT=Path(__file__).parents[1]/"scripts"/"provider-metadata-receipt.py"
SHA="a"*40
def receipt(provider="github"):
    if provider=="github":
        repo="https://github.com/acme/widget"; url="https://api.github.com/repos/acme/widget/commits/main"; body={"sha":SHA,"commit":{"message":"fixture"}}
    else:
        repo="https://gitlab.com/acme/widget"; url="https://gitlab.com/api/v4/projects/acme%2Fwidget/repository/commits/main"; body={"id":SHA,"message":"fixture"}
    raw=json.dumps(body,separators=(",",":"))
    return {"schema_version":"1.0","provider":provider,"repository_url":repo,"observed_ref":"refs/heads/main","expected_commit":SHA,"request_url":url,"response_status":200,"content_type":"application/json; charset=utf-8","observed_at":"2026-12-28T12:00:00Z","tls_verified":True,"response_body_raw":raw,"response_body_sha256":"sha256:"+hashlib.sha256(raw.encode()).hexdigest()}
def run(tmp_path,doc):
    p=tmp_path/"receipt.json"; p.write_text(json.dumps(doc),encoding="utf-8")
    return subprocess.run([sys.executable,str(SCRIPT),str(p)],capture_output=True,text=True)
def test_accepts_github_receipt_without_network(tmp_path):
    r=run(tmp_path,receipt()); assert r.returncode==0,r.stderr
    out=json.loads(r.stdout); assert out["metadata_response_digest_verified"] is True and out["provider_commit_identity_matches"] is True and out["network_accessed_by_validator"] is False and out["provenance_authenticated"] is False
def test_accepts_gitlab_receipt_without_network(tmp_path):
    r=run(tmp_path,receipt("gitlab")); assert r.returncode==0,r.stderr
def test_rejects_raw_body_digest_mismatch(tmp_path):
    d=receipt(); d["response_body_raw"]+=" "; r=run(tmp_path,d); assert r.returncode==1 and "does not match" in r.stderr
def test_rejects_provider_commit_mismatch(tmp_path):
    d=receipt(); d["response_body_raw"]=json.dumps({"sha":"b"*40}); d["response_body_sha256"]="sha256:"+hashlib.sha256(d["response_body_raw"].encode()).hexdigest()
    r=run(tmp_path,d); assert r.returncode==1 and "does not match expected_commit" in r.stderr
def test_rejects_request_for_different_repository(tmp_path):
    d=receipt(); d["request_url"]="https://api.github.com/repos/other/widget/commits/main"; r=run(tmp_path,d); assert r.returncode==1 and "does not identify" in r.stderr
def test_rejects_unverified_tls_claim(tmp_path):
    d=receipt(); d["tls_verified"]=False; r=run(tmp_path,d); assert r.returncode==1 and "tls_verified" in r.stderr
def test_rejects_non_success_status(tmp_path):
    d=receipt(); d["response_status"]=302; r=run(tmp_path,d); assert r.returncode==1 and "HTTP 200" in r.stderr
def test_rejects_unknown_fields(tmp_path):
    d=receipt(); d["token"]="forbidden"; r=run(tmp_path,d); assert r.returncode==1 and "unknown receipt fields" in r.stderr
