"""Short-lived loopback form. Only the CLI supplies file locations and execution options."""
from argparse import Namespace
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import shutil
import sys
import threading
import time
import webbrowser

import brief
from media_tools import file_id
from looks import BOOK
from timeline import require


STATIC = Path(__file__).resolve().parents[1]/"assets"
FILES = {"/":("intake.html","text/html; charset=utf-8"),
         "/form.css":("intake.css","text/css; charset=utf-8"),
         "/form.js":("intake.js","text/javascript; charset=utf-8"),
         "/lesson.js":("lesson.js","text/javascript; charset=utf-8"),
         "/lesson.css":("lesson.css","text/css; charset=utf-8"),
         "/font":("Vazirmatn-VF.woff2","font/woff2")}
EXPIRES = 15*60


class Session:
    def __init__(self,args,saved,prepare,export):
        self.args=args
        self.prepare=prepare
        self.export=export
        self.root=args.project.resolve()
        self.token=secrets.token_urlsafe(32)
        self.nonce=secrets.token_urlsafe(20)
        self.state="form"
        self.attached=False
        self.catalog=[dict(id=w["id"],text=w["text"],at=w["start"],until=w["end"])
                      for w in getattr(args,"initial_words",[])]
        if args.command=="render" and (self.root/"edit.json").is_file():
            from excerpt import choices
            from timeline import build_timeline
            prior=json.loads((self.root/"edit.json").read_text(encoding="utf-8-sig"))
            self.catalog=list(choices(build_timeline(dict(prior,events=[]))))
        self.settings=saved or dict(brief.DEFAULTS)
        self.created=args.command=="render"
        self.saved=self.revision()
        self.movie=None
        self.delivered=False
        self.lock=threading.Lock()
        self.end=threading.Event()
        self.expires=time.monotonic()+EXPIRES

    def revision(self):
        if not self.created:
            return None
        return tuple(file_id(self.root/name) if (self.root/name).is_file() else None
                     for name in ("edit.json","edit-brief.json","assets.json"))

    def info(self):
        info=dict(state=self.state,nonce=self.nonce,settings=self.settings,source_sha256=self.args.source_key,
                  prefilled=bool(self.args.brief),has_reference=self.args.has_reference,has_framing=self.args.has_framing,command=self.args.command)
        info["styles"]=BOOK
        info["source"]=getattr(self.args,"source_info",{})
        info["manual_panels"]=getattr(self.args,"manual_panels",False)
        if self.movie:
            checks=json.loads((self.movie.parent/"checks.json").read_text(encoding="utf8"))
            timeline=self.movie.parent/"timeline.json"
            if self.state=="preview" and timeline.is_file():
                from excerpt import choices
                plan=json.loads(timeline.read_text(encoding="utf8"))
                self.catalog=list(choices(plan))
                if plan.get("questions"):
                    info["questions"]=plan["questions"]
            info.update(folder=self.movie.parent.name,applied=checks["applied_settings"],
                        warnings=checks["warnings"][:10],pending=len(checks["review_queue"]))
        if self.state in ("form","preview"):
            info["words"]=self.catalog
        return info

    def submit(self,params):
        require(isinstance(params,dict),"درخواست نامعتبر است.")
        action=params.get("action")
        if action=="load":
            require(set(params)=={"action"},"درخواست نامعتبر است.")
            require(not self.attached and self.state=="form","این نشست پیش‌تر باز شده است.")
            self.attached=True
            return self.info()
        expected={"action","nonce","settings"} if action=="apply" else {"action","nonce"}
        require(set(params)==expected and params["nonce"]==self.nonce,"درخواست قدیمی یا تکراری است.")
        if action=="cancel":
            require(self.state in ("form","preview"),"مرحلهٔ فعلی تغییر کرده است.")
            self.state="closed"
            self.end.set()
        elif action=="revise":
            require(self.state=="preview","پیش‌نمایش فعالی وجود ندارد.")
            self.state,self.movie,self.delivered="form",None,False
        elif action in ("apply","approve"):
            require(self.revision()==self.saved,"پروژه تغییر کرده است. آن را دوباره باز کنید.")
            options=Namespace(**vars(self.args))
            if action=="approve":
                require(self.state=="preview" and self.delivered,"ابتدا نمونهٔ واقعی را ببینید.")
                options.approve_preview=self.movie.parent.name
            else:
                require(self.state=="form","ابتدا به تنظیمات برگردید.")
                x=brief.validate(params["settings"])
                require(x["reference_intent"]=="none" or options.has_reference,"ویدیوی مرجع در دسترس نیست.")
                require(x["reference_intent"]!="framing" or options.has_framing,"قاب‌بندی به خود ویدیوی مرجع نیاز دارد.")
                self.settings=x
            options.settings=self.settings
            if not self.created:
                self.prepare(options)
                self.created=True
                self.saved=self.revision()
            if options.command=="plan":
                self.state="done"
            else:
                output=self.export(options)
                self.saved=self.revision()
                self.movie=output/"video.mp4"
                self.delivered=False
                self.state="preview" if output.parent.name=="preview" else "done"
        else:
            raise ValueError("عملیات ناشناخته است.")
        self.nonce=secrets.token_urlsafe(20)
        return self.info()


class Handler(BaseHTTPRequestHandler):
    def log_message(self,*_):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def headers_for(self,status,mime,size):
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(size))
        self.send_header("Cache-Control","no-store")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "font-src 'self'; connect-src 'self'; media-src blob:; frame-ancestors 'none'; "
                         "base-uri 'none'; form-action 'none'")
        self.end_headers()

    def reply(self,status,**obj):
        body=json.dumps(obj,ensure_ascii=False,allow_nan=False).encode("utf8")
        self.headers_for(status,"application/json; charset=utf-8",len(body))
        self.wfile.write(body)

    def local(self):
        return self.headers.get_all("Host")==[self.server.host]

    def do_GET(self):
        if not self.local() or self.path not in FILES:
            return self.reply(404,error="یافت نشد.")
        name,mime=FILES[self.path]
        payload=(STATIC/name).read_bytes()
        self.headers_for(200,mime,len(payload))
        self.wfile.write(payload)

    def do_POST(self):
        session=self.server.session
        if not (self.local() and self.headers.get_all("Origin")==["http://"+self.server.host]
                and hmac.compare_digest(self.headers.get("X-PVE-Session","").encode("latin1"),session.token.encode())
                and self.path in ("/session","/preview")):
            return self.reply(403,error="نشست معتبر نیست.")
        lengths=self.headers.get_all("Content-Length",[])
        if (len(lengths)!=1 or not lengths[0].isascii() or not lengths[0].isdigit()
                or len(lengths[0])>6 or int(lengths[0])>brief.LIMIT
                or self.headers.get_content_type()!="application/json" or "Transfer-Encoding" in self.headers):
            return self.reply(400,error="درخواست نامعتبر است.")
        if not session.lock.acquire(False):
            return self.reply(409,error="در حال پردازش درخواست قبلی هستیم.")
        try:
            if session.end.is_set() or time.monotonic()>=session.expires:
                return self.reply(410,error="نشست پایان یافته است.")
            params=brief.decode(self.rfile.read(int(lengths[0])))
            if self.path=="/preview":
                require(session.state=="preview" and params==dict(nonce=session.nonce),"این نمونه دیگر فعال نیست.")
                with session.movie.open("rb") as stream:
                    self.headers_for(200,"video/mp4",session.movie.stat().st_size)
                    shutil.copyfileobj(stream,self.wfile)
                session.delivered=True
                return
            result=session.submit(params)
            self.reply(200,**result)
            if result["state"]=="done":
                session.end.set()
        except (BrokenPipeError,ConnectionResetError):
            return
        except ValueError as exc:
            message=str(exc)
            print("Intake:",message,file=sys.stderr,flush=True)
            if "No learning visual" in message:
                message="انتخاب تصویر هنوز کامل نیست. عامل باید موارد بازبینی یا دلیل حفظ نمای گوینده را ثبت کند."
            elif not any("آ"<=c<="ی" for c in message) or "/" in message or chr(92) in message:
                message="ورودی یا تنظیمات پذیرفته نشد. جزئیات را در گزارش محلی بررسی کنید."
            self.reply(422,error=message[:480].translate(str.maketrans("0123456789","۰۱۲۳۴۵۶۷۸۹")))
        except Exception as exc:
            print("Intake:",exc,file=sys.stderr,flush=True)
            self.reply(500,error="ساخت خروجی متوقف شد. فایل‌ها و گزارش محلی را بررسی کنید.")
        finally:
            session.expires=time.monotonic()+EXPIRES
            session.lock.release()


def check_assets():
    names=[name for name,_ in FILES.values()]
    for name in names+["lesson.html","OFL.txt","../LICENSE"]:
        file=STATIC/name
        require(file.is_file() and file.stat().st_size>0,"دارایی صفحهٔ تدوین پیدا نشد — "+name)


def run(args,saved,prepare,export):
    check_assets()
    session=Session(args,saved,prepare,export)
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as server:
        server.session=session
        server.host="127.0.0.1:"+str(server.server_port)
        url="http://"+server.host+"/#"+session.token
        print(url,flush=True)
        if not args.no_browser:
            webbrowser.open(url,new=2)
        server.timeout=.35
        while not session.end.is_set() and (session.lock.locked() or time.monotonic()<session.expires):
            server.handle_request()
    if not session.end.is_set():
        raise ValueError("مهلت فرم پایان یافت. خروجی نهایی تأیید نشد.")
    if session.state=="closed":
        print("درخواست لغو شد.",file=sys.stderr)
