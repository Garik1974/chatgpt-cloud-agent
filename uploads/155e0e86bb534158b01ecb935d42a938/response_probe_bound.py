"""INERT: observe one public SDK capabilities response without changing its validation."""
import contextlib, hashlib, inspect, json, os, re, time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
JOB_ID = '155e0e86bb534158b01ecb935d42a938'
DATA_SOURCE_SHA256 = "d7c16313a56d8da030eed69c201303288036c38af77c31bb74c311b7332e4de1"
CAP_SOURCE_SHA256 = "56e71b3b82ed9300143fd3fe832b89cad5a269e164fb0419a6baeaf95470e86f"
class Stop(Exception): pass
class Quiet:
    def write(self, value): return len(value)
    def flush(self): pass
def require(value, code):
    if not value: raise Stop(code)
def run():
    started, out, owner, descriptor = time.monotonic(), None, None, None
    report = {"schema":"ap008-sdk-safe-response-observation/v1", "job_id":JOB_ID,
              "status":"started", "sdk_calls":0, "observations":[], "errors":[],
              "descriptor_replaced":False, "descriptor_restored":False,
              "database_requests":0, "site_writes":0, "secret_values_returned":0,
              "business_posts":0, "synthetic_cases":0, "pdf_gets":0, "retries":0}
    try:
        require(re.fullmatch(r"[0-9a-f]{32}",JOB_ID) is not None,"UNBOUND")
        for name, expected in {"CLOUD_AGENT_JOB_ID":JOB_ID,"CLOUD_AGENT_STREAM_ID":"stream_224b355297",
                "CLOUD_AGENT_REPOSITORY":"Garik1974/chatgpt-cloud-agent","CLOUD_AGENT_BRANCH":"main"}.items():
            require(os.environ.get(name)==expected,"SCOPE_MISMATCH")
        site=urlsplit(os.environ.get("CLOUD_AGENT_SITE_URL",""))
        require(site.scheme=="https" and site.netloc=="cc131013.tw1.ru" and site.path in ("","/")
                and not site.query and not site.fragment,"SITE_MISMATCH")
        root=Path(os.environ["CLOUD_AGENT_OUTPUT_DIR"])
        require(root.is_absolute() and root.is_dir() and not root.is_symlink(),"OUTPUT_ROOT")
        out=root/("sdk_response_probe_"+JOB_ID);out.mkdir(exist_ok=False)
        with contextlib.redirect_stdout(Quiet()),contextlib.redirect_stderr(Quiet()): import sbx
        api=sbx.files_v2;owner=type(api)
        descriptor=inspect.getattr_static(owner,"_data")
        require(type(descriptor) is staticmethod,"STATICMETHOD_REQUIRED")
        original=descriptor.__func__
        require(hashlib.sha256(inspect.getsource(original).encode()).hexdigest()==DATA_SOURCE_SHA256,"DATA_CONTRACT_CHANGED")
        require(hashlib.sha256(inspect.getsource(inspect.getattr_static(owner,"capabilities")).encode()).hexdigest()==CAP_SOURCE_SHA256,"CAP_CONTRACT_CHANGED")
        def observing(response):
            try:
                meta={"response_is_dict":type(response) is dict,"http_status":None,"content_type":"unknown",
                      "json_object":False,"body_ok":None,"fs_object":False}
                if type(response) is dict:
                    status=response.get("status")
                    if type(status) is int and 100<=status<=599:meta["http_status"]=status
                    body=response.get("json");meta["json_object"]=type(body) is dict
                    if type(body) is dict:
                        ok=body.get("ok");meta["body_ok"]=ok if type(ok) is bool else None
                        meta["fs_object"]=type(body.get("fs")) is dict
                    headers=response.get("headers")
                    if type(headers) is dict:
                        ct=headers.get("Content-Type",headers.get("content-type"))
                        if type(ct) is str:
                            media=ct[:160].split(";",1)[0].strip().lower()
                            meta["content_type"]={"application/json":"json","text/json":"json","text/html":"html","text/plain":"text"}.get(media,"other")
                report["observations"].append(meta)
            except BaseException:
                report["observations"].append({"observer_metadata_error":True})
            return original(response)
        setattr(owner,"_data",staticmethod(observing));report["descriptor_replaced"]=True
        require(time.monotonic()-started<30,"DEADLINE")
        report["sdk_calls"]=1
        with contextlib.redirect_stdout(Quiet()),contextlib.redirect_stderr(Quiet()):
            result=api.capabilities()
        report["public_capabilities_returned_dict"]=type(result) is dict
        del result
        report["status"]="CAPABILITIES_RETURNED_WITH_ORIGINAL_VALIDATION"
    except BaseException as exc:
        report["status"]="STOPPED_AFTER_SINGLE_OBSERVATION" if report["sdk_calls"] else "STOPPED_BEFORE_SDK"
        allowed={"SbxError","SbxFileNotFoundError","BrokerError","_BrokerError","HTTPError","URLError",
                 "TimeoutError","ConnectionRefusedError","ConnectionResetError","PermissionError","OSError","Stop"}
        name=type(exc).__name__
        error={"class":name if name in allowed else "OTHER","code":str(exc) if isinstance(exc,Stop) else "DETAILS_SUPPRESSED"}
        cause=exc.__cause__;error["cause_class"]=type(cause).__name__ if cause is not None and type(cause).__name__ in allowed else ("OTHER" if cause is not None else None)
        report["errors"].append(error)
    finally:
        if report["descriptor_replaced"]:
            setattr(owner,"_data",descriptor)
            report["descriptor_restored"]=inspect.getattr_static(owner,"_data") is descriptor
        report["finished_at_utc"]=datetime.now(timezone.utc).isoformat()
        report["elapsed_seconds"]=round(time.monotonic()-started,3)
        report["limitations"]=["Only one public capabilities request; original _data invoked unchanged once with the same response and its result/exception propagated.",
            "HTTP status, fixed media enum and boolean response shape only; no raw body, message, error_code, headers, URL, key or config values returned.",
            "No result causes an automatic retry or alternative request; absent response metadata leaves the HTTP cause unknown.",
            "SDK transport/internal logging is outside top-level call counts; this does not prove private-profile key readiness or DB inventory."]
        data=(json.dumps(report,ensure_ascii=False,indent=2)+"\n").encode();require(len(data)<=16384,"REPORT_LIMIT")
        if out is not None:(out/"SDK_RESPONSE_OBSERVATION.json").write_bytes(data)
        print(json.dumps({"job_id":JOB_ID,"status":report["status"],"sdk_calls":report["sdk_calls"],"response_observations":len(report["observations"])}))
    return 0 if report["status"]=="CAPABILITIES_RETURNED_WITH_ORIGINAL_VALIDATION" else 2
if __name__=="__main__":raise SystemExit(run())
