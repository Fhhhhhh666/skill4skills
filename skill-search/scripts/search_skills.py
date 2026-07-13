#!/usr/bin/env python3
"""Discover and lexically rank local Agent Skills using only the standard library."""

from __future__ import annotations
import argparse, json, os, re, sys
from pathlib import Path

SKIP={".git",".hg",".svn",".venv","venv","node_modules","__pycache__","dist","build"}
NAME_RE=re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
TOKEN_RE=re.compile(r"[a-z0-9]+|[\u3400-\u9fff]",re.I)

def parse_frontmatter(text):
    text=text.replace("\r\n","\n"); m=re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)",text,re.S)
    if not m:return {},text
    data={}; lines=m.group(1).splitlines(); i=0
    while i<len(lines):
        f=re.match(r"^([\w-]+):\s*(.*)$",lines[i])
        if not f:i+=1;continue
        k,v=f.group(1),f.group(2).strip()
        if v in {">","|",">-","|-"}:
            parts=[];i+=1
            while i<len(lines) and (not lines[i].strip() or lines[i][:1].isspace()):parts.append(lines[i].strip());i+=1
            data[k]=" ".join(filter(None,parts));continue
        if len(v)>1 and v[0]==v[-1] and v[0] in "\"'":v=v[1:-1]
        data[k]=v;i+=1
    return data,text[m.end():]

def validate(path,meta):
    w=[];name=meta.get("name","");desc=meta.get("description","")
    if not name:w.append("missing name")
    elif not NAME_RE.fullmatch(name):w.append("invalid name")
    elif name!=path.parent.name:w.append("name does not match parent directory")
    if not desc:w.append("missing description")
    elif len(desc)>1024:w.append("description exceeds 1024 characters")
    return w

def toks(value):return {x.lower() for x in TOKEN_RE.findall(value)}
def score(task,name,desc,body,valid):
    q=toks(task)
    if not q:return 0.0
    overlap=lambda value:len(q&toks(value))/len(q)
    value=overlap(name.replace("-"," "))*30+overlap(desc)*40+overlap(body[:12000])*20+(10 if valid else 0)
    phrase=" ".join(task.lower().split())
    if len(phrase)>=4 and phrase in f"{name} {desc} {body[:12000]}".lower():value+=10
    return round(min(value,100),1)

def default_roots():
    roots=[Path(x) for x in os.getenv("SKILL_PATHS","").split(os.pathsep) if x]
    if os.getenv("CODEX_HOME"):roots.append(Path(os.environ["CODEX_HOME"])/"skills")
    h=Path.home();roots += [h/".codex"/"skills",h/".claude"/"skills",h/".agents"/"skills"]
    return roots

def roots(values):
    requested=[Path(os.path.expandvars(x)).expanduser() for x in values] if values else default_roots()
    out=[];errors=[];seen=set()
    for root in requested:
        try:r=root.resolve(strict=True)
        except FileNotFoundError:
            if values:errors.append({"code":"E_PATH_NOT_FOUND","message":str(root)})
            continue
        except OSError as e:errors.append({"code":"E_PATH_DENIED","message":f"{root}: {e}"});continue
        key=os.path.normcase(str(r))
        if r.is_dir() and key not in seen:out.append(r);seen.add(key)
    return out,errors

def find_files(search_roots,max_depth=8):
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
    for root in search_roots:walk(root,0)
    return sorted(found.values(),key=lambda p:str(p).lower())

def candidate(source,text,task,parent=None):
    meta,body=parse_frontmatter(text);name=meta.get("name",parent or "");desc=meta.get("description","")
    fake=Path(source) if parent is None else Path(parent)/"SKILL.md";warnings=validate(fake,meta)
    return {"name":name,"description":desc,"source":source,"lexical_score":score(task,name,desc,body,not warnings),"valid":not warnings,"warnings":warnings,"headings":re.findall(r"^#{1,3}\s+(.+)$",body,re.M)[:12]}

def search_local(task,path_values,k):
    search_roots,errors=roots(path_values);results=[];warnings=[]
    for f in find_files(search_roots):
        try:results.append(candidate(str(f.resolve()),f.read_text(encoding="utf-8-sig"),task))
        except (OSError,UnicodeError) as e:warnings.append(f"{f}: {e}")
    results.sort(key=lambda x:(-x["lexical_score"],x["name"]))
    if not results and not errors:errors.append({"code":"E_NO_SKILLS","message":"No SKILL.md files found"})
    return {"status":"ok" if results else "error","query":task,"mode":"local","searched_sources":[str(x) for x in search_roots],"discovered_count":len(results),"results":results[:k],"warnings":warnings,"errors":errors}

def main():
    p=argparse.ArgumentParser();p.add_argument("task",nargs="+");p.add_argument("-path","--path",action="append",dest="paths");p.add_argument("-k",type=int,default=5,choices=range(1,21));p.add_argument("--json",action="store_true");a=p.parse_args()
    result=search_local(" ".join(a.task),a.paths,a.k)
    if a.json:print(json.dumps(result,ensure_ascii=False,indent=2))
    else:
        for i,x in enumerate(result["results"],1):print(f"{i}. {x['name']} [{x['lexical_score']}] - {x['description']}\n   {x['source']}")
        for e in result["errors"]:print(f"{e['code']}: {e['message']}",file=sys.stderr)
    return 0 if result["status"]=="ok" else 2
if __name__=="__main__":raise SystemExit(main())

