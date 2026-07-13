#!/usr/bin/env python3
"""Locate and summarize a named local Agent Skill without executing it."""

from __future__ import annotations
import argparse, difflib, json, os, re, sys
from pathlib import Path

SKIP={".git",".hg",".svn",".venv","venv","node_modules","__pycache__","dist","build"}
NAME_RE=re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

def parse_frontmatter(text):
    text=text.replace("\r\n","\n");m=re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)",text,re.S)
    if not m:return {},text
    data={};lines=m.group(1).splitlines();i=0
    while i<len(lines):
        f=re.match(r"^([\w-]+):\s*(.*)$",lines[i])
        if not f:i+=1;continue
        key,value=f.group(1),f.group(2).strip()
        if value in {">","|",">-","|-"}:
            parts=[];i+=1
            while i<len(lines) and (not lines[i].strip() or lines[i][:1].isspace()):parts.append(lines[i].strip());i+=1
            data[key]=" ".join(filter(None,parts));continue
        if len(value)>1 and value[0]==value[-1] and value[0] in "\"'":value=value[1:-1]
        data[key]=value;i+=1
    return data,text[m.end():]

def default_roots():
    out=[Path(x) for x in os.getenv("SKILL_PATHS","").split(os.pathsep) if x]
    if os.getenv("CODEX_HOME"):out.append(Path(os.environ["CODEX_HOME"])/"skills")
    h=Path.home();out += [h/".codex"/"skills",h/".claude"/"skills",h/".agents"/"skills"]
    return out

def resolve_roots(values):
    items=[Path(os.path.expandvars(x)).expanduser() for x in values] if values else default_roots();out=[];seen=set()
    for item in items:
        try:r=item.resolve(strict=True)
        except OSError:continue
        key=os.path.normcase(str(r))
        if r.is_dir() and key not in seen:out.append(r);seen.add(key)
    return out

def find_files(roots,max_depth=8):
    found={};visited=set()
    def walk(d,depth):
        if depth>max_depth:return
        try:
            key=os.path.normcase(str(d.resolve()))
            if key in visited:return
            visited.add(key);entries=list(d.iterdir())
        except OSError:return
        f=d/"SKILL.md"
        if f.is_file():found[os.path.normcase(str(f.resolve()))]=f;return
        for e in entries:
            try:
                if e.name not in SKIP and e.is_dir():walk(e,depth+1)
            except OSError:pass
    for root in roots:walk(root,0)
    return sorted(found.values(),key=lambda p:str(p).lower())

def sections(body):
    matches=list(re.finditer(r"^(#{1,3})\s+(.+?)\s*$",body,re.M));out={}
    for i,m in enumerate(matches):out[m.group(2).strip()]=body[m.end():matches[i+1].start() if i+1<len(matches) else len(body)].strip()
    return out

def resources(root):
    real=root.resolve();out={};errors=[]
    for folder_name in ("scripts","references","assets"):
        folder=root/folder_name;items=[]
        if folder.is_dir():
            for child in sorted(folder.rglob("*")):
                if not child.is_file():continue
                if any(part in SKIP for part in child.relative_to(root).parts):continue
                try:child.resolve().relative_to(real)
                except (OSError,ValueError):errors.append({"code":"E_REFERENCE_ESCAPE","message":str(child)});continue
                items.append(child.relative_to(root).as_posix())
        out[folder_name]=items
    return out,errors

def inspect(name,path_values,show_files):
    roots=resolve_roots(path_values);records=[];warnings=[]
    for f in find_files(roots):
        try:meta,body=parse_frontmatter(f.read_text(encoding="utf-8-sig"));records.append((f,meta,body))
        except (OSError,UnicodeError) as e:warnings.append(f"{f}: {e}")
    matches=[r for r in records if r[1].get("name")==name]
    if len(matches)>1:return {"status":"error","name":name,"searched_sources":[str(x) for x in roots],"results":[],"warnings":warnings,"errors":[{"code":"E_AMBIGUOUS_NAME","message":"Multiple exact matches","paths":[str(x[0].resolve()) for x in matches]}]}
    if not matches:
        names=sorted({r[1].get("name","") for r in records if r[1].get("name")});suggestions=difflib.get_close_matches(name,names,n=5,cutoff=.35)
        return {"status":"error","name":name,"searched_sources":[str(x) for x in roots],"results":[],"suggestions":suggestions,"warnings":warnings,"errors":[{"code":"E_SKILL_NOT_FOUND","message":name}]}
    f,meta,body=matches[0];validation=[]
    if not NAME_RE.fullmatch(name):validation.append("invalid name")
    if f.parent.name!=name:validation.append("name does not match parent directory")
    if not meta.get("description"):validation.append("missing description")
    resource_map,resource_errors=resources(f.parent)
    result={"status":"ok","name":name,"description":meta.get("description",""),"path":str(f.resolve()),"valid":not validation,"validation_warnings":validation,"sections":sections(body),"headings":re.findall(r"^#{1,3}\s+(.+)$",body,re.M),"searched_sources":[str(x) for x in roots],"warnings":warnings,"errors":resource_errors}
    if show_files:result["resources"]=resource_map
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument("-n","--name",required=True);p.add_argument("-path","--path",action="append",dest="paths");p.add_argument("--show-files",action="store_true");p.add_argument("--json",action="store_true");a=p.parse_args();result=inspect(a.name,a.paths,a.show_files)
    if a.json:print(json.dumps(result,ensure_ascii=False,indent=2))
    elif result["status"]=="ok":
        print(f"Skill: {result['name']}\nPurpose: {result['description']}\nPath: {result['path']}")
        for heading,content in result["sections"].items():print(f"\n## {heading}\n{content}")
    else:
        for e in result["errors"]:print(f"{e['code']}: {e['message']}",file=sys.stderr)
        for x in result.get("suggestions",[]):print(f"Suggestion: {x}")
    return 0 if result["status"]=="ok" else 2
if __name__=="__main__":raise SystemExit(main())
