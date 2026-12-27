"""Field form and decision tests only. No human or field scores are supplied by these fixtures."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent/"field"))
import field
import measure as m


def inputs(root):
    field.init(root)
    forms=m.load_forms(root)
    for i,c in enumerate(m.IDS):
        def fill(book,name,values):
            row=m.pick(forms[book][name],c)
            row[len(row)-len(values):]=values
        fill("master","ضبط‌ها",["P"+str(i%4),"بله","LICENSE","بله","OP"])
        fill("reference","گفتار",["REF","بله"," ".join(str(j) for j in range(1,11)),"۱۰ نفر","ندارد"])
        marks=[r for r in forms["reference"]["مرزها"] if r[0]==c]
        for j,row in enumerate(marks):
            row[1:]=[str(j//2+1),str(j//2+1),("آغاز","پایان")[j%2],str(j*1000),""]
        fill("master","تدوین",["3.5","2","1","0","","ندارد","خیر","خیر"])
        fill("master","شنیدن",["HEAR","بله","سالم","سالم","سالم","نامرتبط",""])
        fill("master","گوشی",["VIEW","Device","بله","سالم","سالم","سالم","سالم",""])
        if c.startswith("M"):
            fill("master","حرکت",["SEE",*(["سالم"]*7),""])
        for suffix in ("a","b"):
            fill("votes-"+suffix,"فرصت‌ها",["R"+suffix,"0",""])
    for row in forms["master"]["عبارت‌ها"]:
        row[2:]=["READ","device","سالم","سالم","سالم",""]
    for suffix in ("a","b"):
        forms["novice-"+suffix]["نصب"][0][1:]=["N"+suffix,*(["بله"]*5),"6",""]
        for i,row in enumerate(forms["votes-"+suffix]["انتخاب‌ها"][:30]):
            row[1:]=["R"+suffix,m.IDS[i//3]+"-w"+str(i%3+1),"مفید" if i<24 else "خنثی",""]
    return forms


def records(root,forms):
    """Controlled fake ledgers live only inside a single unittest TemporaryDirectory."""
    for i,c in enumerate(m.IDS):
        ref=m.reference(forms,c,30)
        raw=[dict(text=str(j+1),start=2*j+.05,end=2*j+1.05) for j in range(10)]
        f=root/"media"/(c+".mp4")
        f.write_bytes(c.encode())
        base=dict(reference=m.fingerprint(ref),timing=m.measure(ref,raw),words=m.fingerprint(raw),
                  duration=30,track=0,environment=dict(version=m.VERSION),media=m.file_id(f),plan_seconds=2)
        field.write(root/"records"/(c+".baseline.json"),base)
        path=root/"projects"/c/"renders"/"mock"
        path.mkdir(parents=True)
        (path/"video.mp4").write_bytes(b"synthetic test result")
        field.write(path/"edit.json",dict(words=raw))
        plan={"events":[dict(kind="step",anchor="w"+str(j+1),origin="director",basis="test",start=j)
                        for j in range(3 if i<10 else 0)]}
        field.write(path/"timeline.json",plan)
        field.write(path/"checks.json",{})
        field.write(root/"records"/(c+".json"),
                    dict(base=m.fingerprint(base),snapshot=field.snapshot_id(path),seconds=3,choices=field.automatic(c,plan),output="mock",
                         sha256=m.file_id(path/"video.mp4"),warnings=0,phone_flags=0,experimental=[]))
    field.write(root/"sealed.json",field.seal_data(root))


class TrialTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/"batch"

    def test_empty_workbooks_and_holdout(self):
        field.init(self.root)
        forms=m.load_forms(self.root)
        for book in forms.values():
            for page,rows in book.items():
                fixed={"ضبط‌ها":3,"عبارت‌ها":2}.get(page,1)
                self.assertFalse(any(any(r[fixed:]) for r in rows),page)
        self.assertEqual(len(forms["reference"]["مرزها"]),240)
        self.assertEqual(len(forms["master"]["عبارت‌ها"]),40)
        with self.assertRaises(ValueError):
            field.access(self.root,"F04")
        with self.assertRaises(ValueError):
            m.reference(forms,"E01",50)
        p=subprocess.run([sys.executable,"-B",field.HERE/"field.py","report",self.root],capture_output=True)
        self.assertEqual(p.returncode,2,p.stderr)
        summary=json.loads(p.stdout)
        self.assertEqual(summary["status"],"pending")
        self.assertIsNone(summary["p95_ms"])
        self.assertNotIn("M04",summary["clips"])
        self.assertEqual(summary["boundaries"],0)

    def test_aggregate_and_privacy(self):
        forms=inputs(self.root)
        records(self.root,forms)
        self.assertEqual(field.assess(self.root,forms)["recordings"],8)
        out=field.assess(self.root,forms,True)
        self.assertEqual((out["status"],out["boundaries"],out["speakers"],out["p95_ms"]),
                         ("field-criteria-met",240,4,50))
        self.assertEqual(out["ratings"]["useful"],24)
        for text in ("LICENSE","P01","REF","HEAR","Device","synthetic",str(self.root)):
            self.assertNotIn(text,json.dumps(out))
        with self.assertRaises(ValueError):
            field.access(self.root,"E01")
        (self.root/"records/E01.json").write_bytes(b"{}")
        with self.assertRaises(ValueError):
            field.access(self.root,"M04")

    def test_bad_evidence_never_averaged_away(self):
        forms=inputs(self.root)
        records(self.root,forms)
        changes=[("master","شنیدن",0,3,"خطا"),("master","گوشی",3,3,"خیر"),
                 ("master","حرکت",11,7,"خطا"),("master","تدوین",9,7,"بله"),
                 ("master","عبارت‌ها",37,4,"خطا"),("master","ضبط‌ها",0,4,"خیر"),
                 ("reference","گفتار",0,1,"OP"),("reference","مرزها",1,3,"آغاز"),
                 ("novice-b","نصب",0,1,"Na"),("novice-b","نصب",0,6,"خیر"),
                 ("votes-b","انتخاب‌ها",0,3,"خنثی"),("votes-a","انتخاب‌ها",29,3,"گمراه‌کننده"),
                 ("votes-a","انتخاب‌ها",0,2,"E01-w2"),("votes-b","انتخاب‌ها",0,1,"Ra"),
                 ("votes-a","فرصت‌ها",0,2,"")]
        for book,page,row,col,value in changes:
            data=copy.deepcopy(forms)
            data[book][page][row][col]=value
            with self.subTest(page=page,value=value):
                self.assertEqual(field.assess(self.root,data,True)["status"],"needs-review")
        ref=m.reference(forms,"E01",30)
        self.assertEqual(m.p95([0]*18+[150,300]),150)
        self.assertGreater(m.p95([0]*18+[151,300]),150)
        self.assertEqual(m.measure(ref,[dict(text="1",start=.1,end=1)])["measured"],2)
        original=field.validate_record
        def delayed(*args):
            base,item,ref=original(*args)
            if args[-1]=="M03":
                base["timing"]["errors_ms"][-2:]=[151,151]
            return base,item,ref
        with patch("field.validate_record",side_effect=delayed):
            out=field.assess(self.root,forms,True)
            self.assertEqual((out["status"],out["p95_ms"]),("needs-review",50))

    def test_damaged_and_missing_inputs(self):
        forms=inputs(self.root)
        records(self.root,forms)
        (self.root/"media/M03.mp4").write_bytes(b"changed")
        self.assertEqual(field.assess(self.root,forms,True)["status"],"needs-review")
        forms["reference"]["مرزها"][0][1]=""
        with self.assertRaises(ValueError):
            m.reference(forms,"E01",30)
        forms["reference"]["مرزها"][0][1]="1"
        forms["reference"]["مرزها"][0][2]="−1"
        with self.assertRaises(ValueError):
            m.reference(forms,"E01",30)
        with self.assertRaises(ValueError):
            m.decimal("nan")

    def test_motion_coverage_and_independence(self):
        forms=inputs(self.root)
        records(self.root,forms)
        for row in forms["master"]["حرکت"][-4:]:
            row[2]=m.NA
        self.assertEqual(field.assess(self.root,forms,True)["status"],"needs-review")
        forms["master"]["حرکت"][-1][2]=m.GOOD
        for row in forms["votes-a"]["انتخاب‌ها"][:30]+forms["votes-a"]["فرصت‌ها"]:
            row[1]="op"
        self.assertEqual(field.assess(self.root,forms,True)["status"],"needs-review")
        (self.root/"projects/E01/renders/mock/checks.json").write_bytes(b"[]")
        with self.assertRaises(ValueError):
            field.validate_record(self.root,forms,"E01")

    def test_signed_decimal_word_alignment(self):
        ref=dict(tokens=["دما","−۳٫۵","درجه"],marks=[[1,0,500],[2,1,1000]])
        raw=[dict(text="دما",start=0,end=.2),dict(text="3.5",start=.5,end=.7),
             dict(text="درجه",start=.7,end=1)]
        out=m.measure(ref,raw)
        self.assertEqual((out["unmatched"],out["word_edits"]),([2],1))
        raw[1]["text"]="-3.5"
        self.assertEqual(m.measure(ref,raw)["word_edits"],0)
