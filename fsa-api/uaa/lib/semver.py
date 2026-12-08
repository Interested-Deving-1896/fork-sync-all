#!/usr/bin/env python3
"""Strict, deterministic SemVer 2.0.0 primitives for UAAPI (standard library only)."""
from __future__ import annotations
import argparse, json, re, sys
from dataclasses import dataclass
from functools import total_ordering
from typing import Any

_PATTERN = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?$")
class SemVerError(ValueError): pass

@dataclass(frozen=True)
class Version:
    major: int
    minor: int
    patch: int
    prerelease: tuple[str, ...] = ()
    build: tuple[str, ...] = ()
    @property
    def text(self):
        value=f"{self.major}.{self.minor}.{self.patch}"
        if self.prerelease: value += "-"+".".join(self.prerelease)
        if self.build: value += "+"+".".join(self.build)
        return value
    @property
    def core(self): return self.major,self.minor,self.patch

def parse(value: str) -> Version:
    if not isinstance(value,str): raise SemVerError("version must be a string")
    m=_PATTERN.fullmatch(value)
    if not m: raise SemVerError("version is not strict SemVer 2.0.0")
    major,minor,patch,pre,build=m.groups()
    prerelease=tuple(pre.split(".")) if pre else ()
    for item in prerelease:
        if item.isdigit() and len(item)>1 and item.startswith("0"):
            raise SemVerError("numeric prerelease identifiers must not contain leading zeroes")
    return Version(int(major),int(minor),int(patch),prerelease,tuple(build.split(".")) if build else ())

def compare(a: Version,b: Version) -> int:
    if a.core!=b.core: return (a.core>b.core)-(a.core<b.core)
    x,y=a.prerelease,b.prerelease
    if not x and not y: return 0
    if not x: return 1
    if not y: return -1
    for left,right in zip(x,y):
        if left==right: continue
        ln,rn=left.isdigit(),right.isdigit()
        if ln and rn: return (int(left)>int(right))-(int(left)<int(right))
        if ln!=rn: return -1 if ln else 1
        return (left>right)-(left<right)
    return (len(x)>len(y))-(len(x)<len(y))

@total_ordering
@dataclass(frozen=True)
class _Order:
    value: Version
    def __lt__(self,other): return compare(self.value,other.value)<0
    def __eq__(self,other): return isinstance(other,_Order) and compare(self.value,other.value)==0

def increment(v: Version,part: str) -> Version:
    if part=="major": return Version(v.major+1,0,0)
    if part=="minor": return Version(v.major,v.minor+1,0)
    if part=="patch": return Version(v.major,v.minor,v.patch+1)
    raise SemVerError(f"unsupported increment: {part}")

def _token(token: str):
    if token.startswith(("^","~")):
        op,raw=token[0],token[1:]; v=parse(raw)
        upper=(Version(v.major+1,0,0) if v.major else Version(0,v.minor+1,0) if v.minor else Version(0,0,v.patch+1)) if op=="^" else Version(v.major,v.minor+1,0)
        return [(">=",v),("<",upper)]
    m=re.fullmatch(r"(>=|<=|>|<|=)?(.+)",token)
    if not m: raise SemVerError(f"unsupported constraint: {token}")
    op,raw=m.group(1) or "=",m.group(2)
    if "x" in raw.lower() or "*" in raw:
        bits=raw.lower().split(".")
        if bits in (["x"],["*"]): return []
        if len(bits)==2 and bits[0].isdigit() and bits[1] in ("x","*"):
            low,high=Version(int(bits[0]),0,0),Version(int(bits[0])+1,0,0)
        elif len(bits)==3 and bits[0].isdigit() and bits[1].isdigit() and bits[2] in ("x","*"):
            low,high=Version(int(bits[0]),int(bits[1]),0),Version(int(bits[0]),int(bits[1])+1,0)
        else: raise SemVerError(f"unsupported wildcard constraint: {token}")
        return [(">=",low),("<",high)]
    return [(op,parse(raw))]

def satisfies(v: Version,expression: str) -> bool:
    if not isinstance(expression,str) or not expression.strip(): raise SemVerError("constraint must be non-empty")
    for group in expression.split("||"):
        tokens=[t for t in re.split(r"[,\s]+",group.strip()) if t]
        if not tokens: raise SemVerError("empty OR constraint group")
        checks=[]
        for op,target in (item for t in tokens for item in _token(t)):
            c=compare(v,target)
            checks.append({"=":c==0,">":c>0,">=":c>=0,"<":c<0,"<=":c<=0}[op])
        if all(checks): return True
    return False

def execute(d: dict[str,Any]) -> dict[str,Any]:
    if not isinstance(d,dict): raise SemVerError("request must be an object")
    op=d.get("operation")
    if op in ("parse","validate"):
        v=parse(d.get("version"))
        return {"status":"ok","valid":True,"version":v.text,"major":v.major,"minor":v.minor,"patch":v.patch,"prerelease":list(v.prerelease),"build":list(v.build)}
    if op=="compare":
        c=compare(parse(d.get("left")),parse(d.get("right")))
        return {"status":"ok","comparison":c,"precedence":"less" if c<0 else "greater" if c>0 else "equal"}
    if op=="sort":
        values=d.get("versions")
        if not isinstance(values,list): raise SemVerError("versions must be an array")
        parsed=[parse(x) for x in values]
        return {"status":"ok","versions":[v.text for v in sorted(parsed,key=_Order)]}
    if op=="increment":
        return {"status":"ok","version":increment(parse(d.get("version")),d.get("part")).text}
    if op=="satisfies":
        v=parse(d.get("version")); constraint=d.get("constraint")
        return {"status":"ok","version":v.text,"constraint":constraint,"satisfies":satisfies(v,constraint)}
    raise SemVerError(f"unsupported operation: {op!r}")

def main():
    p=argparse.ArgumentParser(description="UAAPI strict SemVer 2.0.0")
    p.add_argument("--json",action="store_true")
    p.add_argument("--operation",choices=("parse","validate","compare","sort","increment","satisfies"))
    p.add_argument("--version"); p.add_argument("--left"); p.add_argument("--right")
    p.add_argument("--versions",nargs="*"); p.add_argument("--part",choices=("major","minor","patch")); p.add_argument("--constraint")
    a=p.parse_args()
    try:
        d=json.load(sys.stdin) if a.json else {k:v for k,v in {"operation":a.operation,"version":a.version,"left":a.left,"right":a.right,"versions":a.versions,"part":a.part,"constraint":a.constraint}.items() if v is not None}
        print(json.dumps(execute(d),sort_keys=True,separators=(",",":"))); return 0
    except (SemVerError,json.JSONDecodeError,TypeError) as e:
        print(json.dumps({"status":"error","error":{"code":"invalid_request","message":str(e)}},sort_keys=True,separators=(",",":"))); return 2
if __name__=="__main__": raise SystemExit(main())
