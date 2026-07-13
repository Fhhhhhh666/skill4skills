#!/usr/bin/env python3
"""Statically inspect Agent Skills in GitHub repositories or linked web pages."""

from __future__ import annotations
import argparse, html.parser, json, os, sys, urllib.error, urllib.parse, urllib.request
from pathlib import PurePosixPath
from search_skills import candidate

MAX_BYTES=1_000_000; TIMEOUT=5

class Links(html.parser.HTMLParser):
    def __init__(self):super().__init__();self.items=[]
    def handle_starttag(self,tag,attrs):
        href=dict(attrs).get("href")
        if tag.lower()=="a" and href:self.items.append(href)

def get(url,accept="application/vnd.github+json"):
    headers={"User-Agent":"skill4skills/1.0","Accept":accept};token=os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if token and "api.github.com" in urllib.parse.urlparse(url).netloc:headers["Authorization"]=f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=TIMEOUT) as response:return response.read(MAX_BYTES+1)[:MAX_BYTES]

def repo_parts(url):
    p=urllib.parse.urlparse(url)
    if p.netloc.lower() not in {"github.com","www.github.com"}:return None
    parts=[x for x in p.path.split("/") if x]
    if len(parts)<2:return None
    repo=parts[1][:-4] if parts[1].endswith(".git") else parts[1]
    return parts[0],repo

def github_repo(url,task,k):
    owner,repo=repo_parts(url);api=f"https://api.github.com/repos/{owner}/{repo}";info=json.loads(get(api));branch=info["default_branch"]
    tree=json.loads(get(f"{api}/git/trees/{urllib.parse.quote(branch)}?recursive=1"));paths=[x["path"] for x in tree.get("tree",[]) if x.get("type")=="blob" and PurePosixPath(x.get("path","")).name=="SKILL.md"]
    results=[];warnings=[]
    limit=min(max(k*2,5),20)
    for path in paths[:limit]:
        raw=f"https://raw.githubusercontent.com/{owner}/{repo}/{urllib.parse.quote(branch)}/{urllib.parse.quote(path)}"
        try:
            item=candidate(raw,get(raw,"text/plain").decode("utf-8-sig"),task,PurePosixPath(path).parent.name);item.update({"repository":f"{owner}/{repo}","branch":branch,"security":"static inspection only; not installed or executed"});results.append(item)
        except (OSError,UnicodeError,urllib.error.URLError) as e:warnings.append(f"{path}: {e}")
    results.sort(key=lambda x:(-x["lexical_score"],x["name"]));errors=[] if results else [{"code":"E_NO_SKILLS","message":"No SKILL.md files found"}]
    return {"status":"ok" if results else "error","query":task,"mode":"remote-url","searched_sources":[url],"discovered_count":len(results),"results":results[:k],"warnings":warnings,"errors":errors}

def web_page(url,task,k):
    parser=Links();parser.feed(get(url,"text/html,text/plain").decode("utf-8",errors="replace"));targets=[]
    for link in parser.items:
        absolute=urllib.parse.urljoin(url,link);p=urllib.parse.urlparse(absolute)
        if p.scheme in {"http","https"} and (PurePosixPath(p.path).name=="SKILL.md" or repo_parts(absolute)) and absolute not in targets:targets.append(absolute)
        if len(targets)>=20:break
    results=[];warnings=[]
    for target in targets:
        try:
            if repo_parts(target):results.extend(github_repo(target,task,k)["results"]);continue
            p=urllib.parse.urlparse(target);item=candidate(target,get(target,"text/plain").decode("utf-8-sig"),task,PurePosixPath(p.path).parent.name);item["security"]="unverified remote content; not installed or executed";results.append(item)
        except (OSError,UnicodeError,urllib.error.URLError) as e:warnings.append(f"{target}: {e}")
    results.sort(key=lambda x:(-x["lexical_score"],x["name"]));errors=[] if results else [{"code":"E_NO_SKILLS","message":"No linked SKILL.md or GitHub repository found"}]
    return {"status":"ok" if results else "error","query":task,"mode":"remote-url","searched_sources":[url],"discovered_count":len(results),"results":results[:k],"warnings":warnings,"errors":errors}

def code_search(task,k):
    query=urllib.parse.quote(f"filename:SKILL.md {task}");browser=f"https://github.com/search?q={query}&type=code"
    if not (os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")):
        return {"status":"error","query":task,"mode":"remote-web","searched_sources":[browser],"results":[],"warnings":["Use an available browser/search tool with this URL."],"errors":[{"code":"E_AUTH","message":"GitHub code search API requires GITHUB_TOKEN or GH_TOKEN"}]}
    data=json.loads(get(f"https://api.github.com/search/code?q={query}&per_page={min(k*4,50)}"));results=[]
    for entry in data.get("items",[]):
        raw=entry["html_url"].replace("github.com","raw.githubusercontent.com").replace("/blob/","/")
        try:
            item=candidate(entry["html_url"],get(raw,"text/plain").decode("utf-8-sig"),task,PurePosixPath(entry["path"]).parent.name);item["security"]="static inspection only; not installed or executed";results.append(item)
        except (OSError,UnicodeError,urllib.error.URLError):pass
    results.sort(key=lambda x:(-x["lexical_score"],x["name"]));return {"status":"ok" if results else "error","query":task,"mode":"remote-web","searched_sources":[],"results":results[:k],"warnings":[],"errors":[]}

def main():
    p=argparse.ArgumentParser();p.add_argument("task",nargs="+");p.add_argument("--url");p.add_argument("-k",type=int,default=5,choices=range(1,21));p.add_argument("--json",action="store_true");a=p.parse_args();task=" ".join(a.task)
    try:
        if a.url:
            parsed=urllib.parse.urlparse(a.url)
            if parsed.scheme not in {"http","https"}:result={"status":"error","query":task,"mode":"remote-url","searched_sources":[a.url],"results":[],"warnings":[],"errors":[{"code":"E_URL_UNSUPPORTED","message":a.url}]}
            else:result=github_repo(a.url,task,a.k) if repo_parts(a.url) else web_page(a.url,task,a.k)
        else:result=code_search(task,a.k)
    except urllib.error.HTTPError as e:result={"status":"error","query":task,"mode":"remote","searched_sources":[a.url] if a.url else [],"results":[],"warnings":[],"errors":[{"code":"E_AUTH" if e.code in {401,403} else "E_NETWORK","message":f"HTTP {e.code}: {e.reason}"}]}
    except (OSError,ValueError,urllib.error.URLError) as e:result={"status":"error","query":task,"mode":"remote","searched_sources":[a.url] if a.url else [],"results":[],"warnings":[],"errors":[{"code":"E_NETWORK","message":str(e)}]}
    if a.json:print(json.dumps(result,ensure_ascii=False,indent=2))
    else:
        for i,x in enumerate(result["results"],1):print(f"{i}. {x['name']} [{x['lexical_score']}] - {x['description']}\n   {x['source']}")
        for e in result["errors"]:print(f"{e['code']}: {e['message']}",file=sys.stderr)
    return 0 if result["status"]=="ok" else 2
if __name__=="__main__":raise SystemExit(main())
