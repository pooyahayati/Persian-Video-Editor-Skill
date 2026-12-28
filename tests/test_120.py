"""Contract, form-to-timeline behavior, proof gate and local transport."""
from argparse import Namespace
from copy import deepcopy
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from test_direction import draft
import brief
from direction import direct_project,resolve_project
from intake import Handler,Session
from looks import BOOK
from timeline import build_timeline


def settings(**overrides):
    return brief.validate(dict(brief.DEFAULTS,**overrides))


class Brief(unittest.TestCase):
    def test_display_defaults_and_old_project(self):
        info=dict(width=1920,height=1080,rotation=90)
        self.assertEqual(brief.defaults(info)["orientation"],"portrait")
        info.update(rotation=0)
        self.assertEqual(brief.defaults(info)["speaker_position"],"right")
        old=brief.defaults(info,dict(style="workshop",orientation="portrait"))
        self.assertEqual((old["style"],old["composition"],old["speaker_percent"]),("workshop","single",None))

    def test_strict_contract(self):
        for changes in (dict(orientation="wide"),dict(phrases=["متن"]),dict(direction="restricted"),
                        dict(speaker_percent=61),dict(speaker_percent=39),dict(speaker_percent=50.0),
                        dict(composition="single"),dict(speaker_position="left"),dict(approval="yes"),
                        dict(notes="a"*361),dict(notes=chr(0)),dict(allow_zoom=1),dict(style="match"),
                        dict(notes=chr(0x202e)),dict(captions=None),dict(sound_effects="false"),
                        dict(duration_policy="target",target_seconds=3),dict(target_seconds=True),
                        dict(direction="restricted",phrases=["كلمه","کلمه."]),dict(video="wrong")):
            with self.subTest(changed=list(changes)),self.assertRaises(ValueError):
                settings(**changes)
        for raw in (b'{"settings":1,"settings":2}',b"[]"*brief.LIMIT,b"{",bytes([255])):
            with self.assertRaises(ValueError):
                brief.decode(raw)
        with self.assertRaises(ValueError):
            brief.validate({})

    def test_version_identity_and_storage(self):
        key="a"*64
        doc=brief.document(settings(notes=" <script> "),key)
        for bad in (dict(doc,schema="v0"),dict(doc,source_sha256="b"*64),dict(doc,source="other"),None):
            with self.assertRaises(ValueError):
                brief.unpack(bad,key)
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            file=root/"edit-brief.json"
            data=dict(source=dict(sha256=key),settings=doc["settings"])
            with self.assertRaises(ValueError):
                brief.current(root,data)
            brief.atomic_save(file,doc)
            self.assertEqual(brief.current(root,data)["notes"],"<script>")
            self.assertEqual(brief.fingerprint(doc),brief.fingerprint(brief.load(file)))
            for name in ("../proof","abc-12345","fake-aaaaaaaa/../x","/",""):
                with self.assertRaises(ValueError):
                    brief.verify_preview(root,name,key)

    def test_project_path_alias_keeps_brief_and_preview_bound_to_original(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            sub=root/"nested"
            sub.mkdir()
            alias=sub/".."
            key="a"*64
            doc=brief.document(settings(),key)
            brief.atomic_save(root/"edit-brief.json",doc)
            self.assertEqual(brief.current(alias,dict(source=dict(sha256=key))),doc["settings"])
            preview=root/"preview"/"minimal-12345678"
            preview.mkdir(parents=True)
            (preview/"video.mp4").write_bytes(b"fixture")
            from media_tools import file_id
            brief.atomic_save(preview/"approval.json",dict(key=key,video=file_id(preview/"video.mp4")))
            brief.verify_preview(alias,preview.name,key)
            with self.assertRaises(ValueError):
                brief.verify_preview(alias,"../"+preview.name,key)
            with self.assertRaises(ValueError):
                brief.verify_preview(alias,preview.name,"b"*64)

    def test_full_style_and_geometry_matrix(self):
        for goal,style in brief.GOALS.items():
            self.assertEqual(brief.options(settings(goal=goal))["style"],style)
        for look in BOOK:
            for shape,sides in (("portrait",["top","bottom"]),("landscape",["left","right","top","bottom"])):
                for side in sides:
                    for n in (40,51,60):
                        x=settings(style=look,orientation=shape,speaker_position=side,speaker_percent=n)
                        data=brief.apply(draft("واژه درست است."),x)
                        plan=build_timeline(data)
                        self.assertEqual(brief.audit(plan,x)["style"],look)

    def test_reference_scopes_and_audience(self):
        data=draft("واژه درست است.",reference=dict(cue_spacing=7,accent="#123456",motion="lift"),
                   reference_aspect=16/9,fit="crop")
        data["source"].update(width=360,height=640)
        baseline=brief.apply(data,settings())
        pace=brief.apply(data,settings(reference_intent="pace"))
        color=brief.apply(data,settings(reference_intent="captions"))
        self.assertEqual((pace["cue_spacing"],pace["accent"]),(7,baseline["accent"]))
        self.assertEqual((color["motion"],color["accent"],color["cue_spacing"]),
                         ("lift","#123456",baseline["cue_spacing"]))
        self.assertEqual(brief.apply(data,settings(reference_intent="framing"))["fit"],"contain")
        self.assertGreater(brief.apply(data,settings(viewer="basic",destination="course"))["cue_spacing"],
                           brief.apply(data,settings(viewer="advanced"))["cue_spacing"])
        with self.assertRaises(ValueError):
            brief.apply(draft("واژه درست است."),settings(reference_intent="captions"))

    def test_quiet_target_and_restoration(self):
        data=draft("سلام دوستان")
        data["source"]["duration"]=6
        data["words"][1].update(start=5,end=5.8)
        data["cuts"]=[dict(start=1,end=4,reason="quiet gap",enabled=False)]
        original=deepcopy(data)
        def shortened(target):
            return brief.apply(data,settings(duration_policy="target",preserve_pauses=False,target_seconds=target))
        short=shortened(4)
        self.assertEqual(build_timeline(short)["frames"],120)
        self.assertEqual(build_timeline(brief.apply(short,settings()))["frames"],180)
        self.assertEqual(build_timeline(brief.apply(short,settings(duration_policy="trim",preserve_pauses=False)))["frames"],90)
        self.assertEqual(data,original)
        for target in (2,7):
            with self.assertRaises(ValueError):
                shortened(target)
        data["cuts"][0].update(start=0,end=3)
        with self.assertRaises(ValueError):
            shortened(3)
        data["cuts"][0].update(reason="manual",enabled=True)
        with self.assertRaises(ValueError):
            brief.apply(data,settings())

    def test_manual_effect_constraints(self):
        source=draft("اول از همه پرونده را باز کن.",
                     events=[dict(kind="keyword",anchor="w1",title="نمونه",sound="pop"),
                             dict(kind="zoom",anchor="w1",duration=1)])
        x=settings(sound_effects=False,allow_zoom=False,embedded_captions="present",captions="simple")
        plan=build_timeline(brief.apply(source,x))
        summary=brief.audit(plan,x)
        self.assertEqual((plan["position"],summary["sound_count"],summary["zoom_count"]),("top",0,0))
        self.assertEqual(len(plan["events"]),1)
        self.assertEqual(source["events"][0]["sound"],"pop")
        plan["events"][0]["sound"]="pop"
        with self.assertRaises(ValueError):
            brief.audit(plan,x)

    def test_corrected_literal_phrases_and_unresolved_request(self):
        base=draft("خام را از این قسمت انتخاب کن.",corrections=[dict(ids=["w1"],text="فایل")])
        x=settings(direction="restricted",phrases=["فایل را"])
        data=direct_project(brief.apply(base,x),"auto")
        _,plan=resolve_project(data)
        self.assertEqual(plan["events"][0]["title"],"فایل را")
        brief.audit(plan,x)
        missing=settings(direction="restricted",phrases=["فایل دیگر"])
        _,plan=resolve_project(direct_project(brief.apply(base,missing),"auto"))
        brief.audit(plan,missing,preview=True)
        self.assertTrue(any("فایل دیگر" in w for w in plan["warnings"]))
        with self.assertRaises(ValueError):
            brief.audit(plan,missing)

    def test_several_phrases_keep_full_context(self):
        x=settings(direction="restricted",phrases=["پنجره","پرونده"])
        for last,count in (("ببینید.",2),("نبینید.",0)):
            base=draft("پنجره را باز کنید و در سمت راست این قسمت پرونده را "+last)
            data=direct_project(brief.apply(base,x),"auto",spacing=2)
            self.assertEqual(len(data["events"]),count)
        unverified=draft("پنجره را باز کن.",transcript_source="model")
        self.assertFalse(direct_project(brief.apply(unverified,x),"auto")["events"])

    def test_trim_without_silence_warns(self):
        data=brief.apply(draft("سلام دوستان."),settings(duration_policy="trim",preserve_pauses=False))
        _,plan=resolve_project(direct_project(data,"auto"))
        self.assertTrue(any("مکث امن" in message for message in plan["warnings"]))


class Loopback(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)/"project"
        args=Namespace(command="plan",project=self.root,source_key="a"*64,brief=None,
                       has_reference=False,has_framing=False)
        self.session=Session(args,None,lambda options:self.root.mkdir(),None)
        self.server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        self.server.session=self.session
        self.server.host="127.0.0.1:"+str(self.server.server_port)
        self.addCleanup(self.server.server_close)
        thread=threading.Thread(target=self.server.serve_forever,args=(.01,),daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def post(self,body,route="/session",headers=None):
        auth={"X-PVE-Session":self.session.token,"Content-Type":"application/json",
              "Origin":"http://"+self.server.host}
        conn=HTTPConnection(self.server.host,timeout=4)
        try:
            conn.request("POST",route,json.dumps(body),{**auth,**(headers or {})})
            response=conn.getresponse()
            raw=response.read()
            self.assertEqual(response.getheader("Cache-Control"),"no-store")
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            return response.status,raw
        finally:
            conn.close()

    def test_access_and_busy(self):
        body=dict(action="load")
        for key in ("Host","Origin","X-PVE-Session"):
            self.assertEqual(self.post(body,headers={key:"invalid"})[0],403)
        self.assertEqual(self.post(body,"/other")[0],403)
        self.assertEqual(self.post(body,headers={"Content-Type":"text/plain"})[0],400)
        self.assertEqual(self.post("a"*brief.LIMIT)[0],400)
        with self.session.lock:
            self.assertEqual(self.post(body)[0],409)
        self.session.expires=time.monotonic()-1
        self.assertEqual(self.post(body)[0],410)
        self.assertFalse(self.root.exists())

    def test_plan_and_cancel(self):
        status,raw=self.post(dict(action="load"))
        self.assertEqual(status,200)
        with self.assertRaises(ValueError):
            self.session.submit(dict(action="load"))
        body=dict(action="apply",settings=settings(),nonce=json.loads(raw)["nonce"])
        with self.assertRaises(ValueError):
            self.session.submit(dict(body,video="other"))
        with self.assertRaises(ValueError):
            self.session.submit(dict(body,settings=settings(reference_intent="pace")))
        self.assertEqual(json.loads(self.post(body)[1])["state"],"done")
        self.assertTrue(self.root.is_dir())
        self.assertTrue(self.session.end.wait(timeout=1))
        self.assertEqual(self.post(body)[0],410)

    def test_cancel_before_plan(self):
        self.assertEqual(self.post(dict(action="cancel",nonce=self.session.nonce))[0],200)
        self.assertTrue(self.session.end.is_set())
        self.assertFalse(self.root.exists())

    def test_proof_delivery_nonce_and_external_edit(self):
        s=self.session
        s.args.command="edit"
        def compose(options):
            dest=self.root/"preview"/"test-aaaaaaaa"
            dest.mkdir(parents=True)
            (dest/"video.mp4").write_bytes(b"fixture")
            (dest/"checks.json").write_text(json.dumps(dict(applied_settings={},warnings=[],review_queue=[])))
            return dest
        s.export=compose
        first=dict(action="apply",settings=settings(),nonce=s.nonce)
        proof=s.submit(first)
        self.assertEqual(proof["state"],"preview")
        approve=dict(action="approve",nonce=s.nonce)
        for stale in (first,approve,dict(approve,nonce=first["nonce"])):
            with self.assertRaises(ValueError):
                s.submit(stale)
        self.assertEqual(self.post(dict(nonce=s.nonce),"/preview"),(200,b"fixture"))
        (self.root/"edit.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"پروژه تغییر"):
            s.submit(approve)
        self.assertFalse((self.root/"renders").exists())
