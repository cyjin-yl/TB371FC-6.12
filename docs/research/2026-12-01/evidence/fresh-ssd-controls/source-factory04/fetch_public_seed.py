#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""One fixed public archive download and header admission; never extracts."""
from __future__ import annotations
import argparse,hashlib,json,math,os,posixpath,shutil,stat,tarfile,time,urllib.request
from pathlib import Path,PurePosixPath

# Verify the fixed shared component bytes before importing local Python code.
_component_root=Path("/build-hwen-ssd-91bf/control-source02-1c9330")
_component_pins=[('source_profile.py', 3399, 'c0f4138c9a10478537595f31c67d08f748b70bb14890e3dbf0d130c52ea918b2'), ('source_runtime.py', 14494, '9bab5d3e7ba91dcc1384ab9cc01e068b4d7c147e4c1853447c1bf2c3de8ee732'), ('hwen_recipe_support.py', 9459, '9a030900a6cfa5903c2801b7465ea716b6032e5880b9f2fc434b607e8fc2a81e'), ('source_contract.py', 26865, '07fc8fdc822e0d4c0741c33d98fee69198fa8c6e85ceb865b2ab72b685b0c22b'), ('source_outer_runtime.py', 15439, '77111b8f8807eec3021a319b7e01b0125d138f491bf5b92f49d7a0c0ad84d2e3'), ('owned_tree.py', 13904, '5769e81824199956c3cda9d1f6be15a47e97191fabe124dbc648b5e1b378edd6')]
for _name,_size,_sha in _component_pins:
    _raw=(_component_root/_name).read_bytes()
    if len(_raw)!=_size or hashlib.sha256(_raw).hexdigest()!=_sha:
        raise ValueError("reviewed source component differs: "+_name)

from source_profile import *
from source_runtime import public,payload,process_identity,require,stamp,utc,write_new_json,digest

def safe_member(member):
    name=member.name.rstrip("/")
    path=PurePosixPath(name)
    require(name and not path.is_absolute() and ".." not in path.parts
            and path.parts[0]=="linux-6.12.114","archive member escapes fixed top directory")
    require(member.isdir() or member.isfile() or member.issym() or member.islnk(),
            "archive contains a special entry")
    require(not member.mode & 0o6000,"archive contains set-ID entry")
    if member.issym() or member.islnk():
        link=member.linkname
        require(link and not PurePosixPath(link).is_absolute(),"absolute archive link")
        joined=posixpath.normpath(posixpath.join(posixpath.dirname(name),link)) if member.issym() else posixpath.normpath(link)
        parts=PurePosixPath(joined).parts
        require(parts and parts[0]=="linux-6.12.114" and ".." not in parts,
                "archive link escapes fixed source tree")
    return name

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--admission-sha256",required=True)
    parser.add_argument("--producer-pid",type=int,required=True)
    parser.add_argument("--producer-starttime",type=int,required=True)
    args=parser.parse_args()
    identity={"pid":args.producer_pid,"starttime_ticks":args.producer_starttime}
    require(process_identity(os.getppid())==identity,"download must belong to its actual live producer")
    admission_raw,admission_id=public(WORK/"download-admission.json",digest(args.admission_sha256),limit=1024**2)
    admission=json.loads(admission_raw)
    require(admission.get("schema")=="tb371fc-hwen-ssd-download-admission-v1"
            and admission.get("producer_identity")==identity
            and admission.get("url")==ARCHIVE_URL and admission.get("expected_sha256")==ARCHIVE_SHA
            and admission.get("destination")==str(ARCHIVE),"fixed public-download admission differs")
    claim_raw,claim_id=public(CLAIM,admission["launch_sha256"],limit=65536)
    claim=json.loads(claim_raw)
    require(claim.get("schema")==CLAIM_SCHEMA
            and claim.get("wrapper_identity")==process_identity(admission["outer_identity"]["pid"])
            and claim.get("deadline_monotonic_ns")==admission.get("deadline_monotonic_ns"),
            "live bounded source outer required")
    deadline=min(time.monotonic()+DOWNLOAD_SECONDS,admission["deadline_monotonic_ns"]/10**9)
    require(time.monotonic()<deadline and not os.path.lexists(DOWNLOAD),"fresh download namespace required")
    DOWNLOAD.mkdir(mode=0o700)
    result=DOWNLOAD/"result.json";part=DOWNLOAD/"linux-6.12.114.tar.xz.partial"
    record={"schema":DOWNLOAD_SCHEMA,"complete":False,"passed":False,"started_utc":utc(),
            "url":ARCHIVE_URL,"expected_sha256":ARCHIVE_SHA,"archive_limit_bytes":ARCHIVE_LIMIT,
            "archive_content_limit_bytes":TAR_CONTENT_LIMIT,"admission":admission_id,
            "downloaded_from_public_url":True,"old_archive_or_source_read":False,
            "extracted":False,"private_key_read":False,"producer_identity":identity}
    started=time.monotonic()
    def check():
        require(time.monotonic()<deadline,"public download/header deadline expired")
        require(shutil.disk_usage(B).free>=SPACE_FLOOR,"12 GiB running disk floor")
    try:
        check();hasher=hashlib.sha256();total=0
        request=urllib.request.Request(ARCHIVE_URL,headers={"Accept-Encoding":"identity","User-Agent":"tb371fc-public-source-reconstruction/1"})
        with urllib.request.urlopen(request,timeout=30) as response:
            require(response.status==200 and response.url==ARCHIVE_URL,"fixed public URL/HTTP 200 required")
            length=response.headers.get("Content-Length")
            require(length is None or 0<int(length)<=ARCHIVE_LIMIT,"archive content length exceeds bound")
            fd=os.open(part,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
            with os.fdopen(fd,"wb") as out:
                while True:
                    check();chunk=response.read(1024**2)
                    if not chunk:break
                    total+=len(chunk);require(total<=ARCHIVE_LIMIT,"archive exceeded byte cap")
                    hasher.update(chunk);out.write(chunk)
                out.flush();os.fsync(out.fileno())
        check()
        require(total>0 and hasher.hexdigest()==ARCHIVE_SHA,"actual public archive SHA256 differs")
        require(not os.path.lexists(ARCHIVE),"archive destination already exists")
        os.rename(part,ARCHIVE)
        before=stamp(ARCHIVE);seen=set();unpacked=0;path_hash=hashlib.sha256();types={}
        with tarfile.open(ARCHIVE,"r|xz") as archive:
            for member in archive:
                check();name=safe_member(member)
                require(name not in seen,"duplicate archive member")
                seen.add(name);require(len(seen)<200000,"archive entry bound exceeded")
                if member.isfile():
                    unpacked+=member.size;require(unpacked<=TAR_CONTENT_LIMIT,"archive expanded-size bound exceeded")
                key=("file" if member.isfile() else "directory" if member.isdir()
                     else "symlink" if member.issym() else "hardlink")
                types[key]=types.get(key,0)+1
                path_hash.update((name+"\0"+key+"\0"+member.linkname+"\n").encode())
        require(seen and stamp(ARCHIVE)==before and process_identity(os.getppid())==identity,
                "archive or live producer changed during header admission")
        check()
        record.update(complete=True,passed=True,archive={"path":str(ARCHIVE),"bytes":total,"sha256":ARCHIVE_SHA,"stat":before},
                      header_admission={"entry_count":len(seen),"types":types,"declared_regular_bytes":unpacked,
                                        "ordered_path_type_link_sha256":path_hash.hexdigest(),
                                        "all_members_contained":True,"only_regular_directories_and_contained_links":True})
    except BaseException as error:
        record.update(complete=False,passed=False,error=repr(error))
    finally:
        record.update(finished_utc=utc(),elapsed_seconds=time.monotonic()-started)
        write_new_json(result,record)
        print(json.dumps({"passed":record["passed"],"result":str(result),"error":record.get("error")}),flush=True)
    return 0 if record["passed"] else 1
if __name__=="__main__":raise SystemExit(main())
