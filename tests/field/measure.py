"""Offline Persian field protocol. Read only form values, never macros or cached input formulas."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
SKILL = HERE/"persian-video-editor"
if not SKILL.is_dir():
    SKILL = HERE.parents[1]/"skills/persian-video-editor"
sys.path.insert(0,str(SKILL/"scripts"))
from timing import reference_key
from timeline import require
from media_tools import file_id

VERSION = json.loads((SKILL/"package.json").read_text(encoding="utf8"))["version"]
IDS = tuple(f"{k}{i:02}" for k in "EFM" for i in range(1,5))
FINAL = {"E04","F04","M03","M04"}
DEV = tuple(k for k in IDS if k not in FINAL)
FORMS = {"master":"master","reference":"reference",
         "votes-a":"votes","votes-b":"votes","novice-a":"novice","novice-b":"novice"}
YES, GOOD, NA = "بله", "سالم", "نامرتبط"


def fingerprint(data):
    return hashlib.sha256(json.dumps(data,ensure_ascii=False,allow_nan=False,
                                     sort_keys=True,separators=(",",":")).encode()).hexdigest()


def read_book(path):
    """The supplied flat tables start on row 6. Handle shared and inline Excel strings."""
    with ZipFile(path) as book:
        require(sum(x.file_size for x in book.infolist())<=16_000_000,"حجم فرم غیرعادی است.")
        def xml(name):
            body = book.read(name)
            require(b"<!DOCTYPE" not in body.upper(),"ساختار فرم نامعتبر است.")
            return ET.fromstring(body)
        def string(node):
            return "".join(x.text or "" for x in node.iterfind(".//{*}t"))
        strings = [string(x) for x in xml("xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in book.namelist() else []
        links = {e.get("Id"):e.get("Target") for e in xml("xl/_rels/workbook.xml.rels")}
        result = {}
        for sheet in xml("xl/workbook.xml").find("{*}sheets"):
            name = sheet.get("name")
            rel = next(v for k,v in sheet.attrib.items() if k.endswith("}id"))
            part = posixpath.normpath(posixpath.join("xl",links[rel])).lstrip("/")
            require(part.startswith("xl/worksheets/"),"نوع برگه نامعتبر است.")
            rows = {}
            for row in xml(part).find("{*}sheetData"):
                idx = int(row.get("r"))
                if idx<5:
                    continue
                cells = {}
                for cell in row.findall("{*}c"):
                    addr = cell.get("r")
                    require(cell.find("{*}f") is None,f"{name} {addr} مقدار ثابت لازم است.")
                    kind = cell.get("t")
                    v = cell.findtext("{*}v","")
                    if kind=="s":
                        v = strings[int(v)]
                    elif kind=="inlineStr":
                        v = string(cell)
                    if v and v.strip():
                        require(kind!="e" and re.fullmatch("[A-Z][0-9]+",addr),f"{name} {addr}")
                        cells[ord(addr[0])-65] = v.strip()
                if cells:
                    rows[idx] = cells
            width = len(rows[5])
            require(1<=width<=20 and max(rows)<=5000, "ابعاد فرم نامعتبر است.")
            result[name] = [[row.get(c,"") for c in range(width)] for _,row in sorted(rows.items())]
        return result


def load_forms(root):
    data = {}
    for key,template in FORMS.items():
        tables = read_book(root/"forms"/(key+".xlsx"))
        expected = read_book(HERE/"templates"/(template+".xlsx"))
        require(set(tables)==set(expected),f"{key} نام برگه‌ها تغییر کرده است.")
        for name,rows in tables.items():
            baseline = expected[name]
            require(rows.pop(0)==baseline[0],f"{key} ستون‌های {name} تغییر کرده‌اند.")
            fixed = 3 if name=="ضبط‌ها" else 2 if name=="عبارت‌ها" else 1
            if name=="مرزها":
                counts=Counter(r[0] for r in rows)
                require(set(counts)==set(IDS) and min(counts.values())>=20,
                        "هر ضبط دست‌کم ۲۰ ردیف مرز لازم دارد.")
                continue
            if name=="انتخاب‌ها" and len(rows)>len(baseline)-1:
                require(sorted(count(row[0]) for row in rows)==list(range(1,len(rows)+1)),
                        "شمارهٔ ردیف رأی باید یکتا و پیاپی باشد.")
                continue
            require(Counter(tuple(x[:fixed]) for x in rows)==Counter(tuple(x[:fixed]) for x in baseline[1:]),
                    f"{key} شناسه‌های ثابت {name} تغییر کرده‌اند.")
        data[key] = tables
    return data


def pick(rows, code):
    return next(row for row in rows if row[0]==code)


def decimal(text):
    value = float(str(text).replace("٫","."))
    require(math.isfinite(value) and value>=0,"عدد منفی یا نامعتبر است.")
    return value


def count(text):
    n = decimal(text)
    require(n.is_integer(),"شمارش باید صحیح باشد.")
    return int(n)


def ident(s):
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}",s))


def reference(forms, code, duration):
    _,_,_,speaker,permission,proof,independent,editor = pick(forms["master"]["ضبط‌ها"],code)
    require(permission==independent==YES and ident(proof) and ident(speaker) and ident(editor),
            "ثبت ضبط مستقل، کد مجوز، گوینده و تدوینگر را کامل کنید.")
    ref = forms["reference"]
    _,reviewer,independent,text,quantities,pauses = pick(ref["گفتار"],code)
    require(ident(reviewer) and reviewer.casefold()!=editor.casefold() and independent==YES,
            "بازبین مرجع باید مستقل از تدوینگر باشد.")
    require(text and quantities and pauses,"متن، عدد و واحد و مکث عمدی را ثبت کنید.")
    if code.startswith("E"):
        require(quantities not in (NA,"ندارد","-"),"نمونهٔ آموزشی باید عدد و واحد داشته باشد.")
    tokens = text.split()
    marks = {}
    for cid,idx,label,edge,t,_ in ref["مرزها"]:
        if cid!=code:
            continue
        pos = count(idx)-1
        require(0<=pos<len(tokens) and reference_key(label) and reference_key(label)==reference_key(tokens[pos]),
                "شماره و متن واژهٔ مرجع هم‌خوان نیست.")
        require(edge in ("آغاز","پایان"),"نوع مرز را مشخص کنید.")
        key = (pos,0 if edge=="آغاز" else 1)
        require(key not in marks,"مرز تکراری ثبت شده است.")
        marks[key] = decimal(t)
    keys = sorted(marks)
    require(len(keys)>=20 and all(0<=marks[k]<=duration*1000 for k in keys),"۲۰ مرز داخل ضبط لازم است.")
    for a,b in zip(keys,keys[1:]):
        require(marks[a]<=marks[b] and (marks[a]<marks[b] or (a[1]==1 and b[1]==0)),
                "ترتیب زمان‌های مرجع معتبر نیست.")
    return dict(tokens=tokens,marks=[[i,j,marks[i,j]] for i,j in keys],quantities=quantities,
                pauses=pauses,reviewer=reviewer.casefold(),speaker=speaker.casefold(),
                editor=editor.casefold(),proof=proof)


def alignment(reference, words):
    """Minimum word-edit distance. Only exact aligned tokens can provide measured edges."""
    left = [reference_key(t) for t in reference]
    right = [reference_key(w["text"]) for w in words]
    m,n = len(left),len(right)
    require(0<m<=1200 and 0<n<=1200,"تعداد واژه‌ها نامعتبر است.")
    dp = [list(range(n+1))]
    for i,a in enumerate(left,1):
        row = [i]
        for j,b in enumerate(right,1):
            row.append(min(row[-1]+1, dp[-1][j]+1, dp[-1][j-1]+int(a!=b)))
        dp.append(row)
    i,j = m,n
    matched = {}
    while i and j:
        if dp[i][j]==dp[i-1][j-1]+int(left[i-1]!=right[j-1]):
            if left[i-1] and left[i-1]==right[j-1]:
                matched[i-1]=j-1
            i,j=i-1,j-1
        elif dp[i][j]==dp[i-1][j]+1:
            i-=1
        else:
            j-=1
    return dp[m][n],matched


def p95(values):
    return sorted(map(abs,values))[math.ceil(.95*len(values))-1] if values else None


def measure(ref, words):
    edits,match = alignment(ref["tokens"],words)
    errors,missing = [],[]
    for idx,edge,ms in ref["marks"]:
        if idx not in match:
            missing.append(idx+1)
            continue
        delta = words[match[idx]][("start","end")[edge]]*1000-ms
        require(math.isfinite(delta),"زمان غیرعددی در خروجی مدل است.")
        errors.append(round(delta,4))
    return dict(reference_words=len(ref["tokens"]),word_edits=edits,word_error_rate=edits/len(ref["tokens"]),
                measured=len(errors),unmatched=missing,errors_ms=errors,p95_ms=p95(errors))


def checks(forms, code, motion=False):
    """Independent observations. No blank is equivalent to a pass."""
    tables = forms["master"]
    _,minutes,changes,repeats,stops,why,errors,meaning,claim = pick(tables["تدوین"],code)
    require(errors and (not count(stops) or why),"خطاها و علت توقف را ثبت کنید.")
    require(meaning==claim=="خیر","معنی یا ادعای نادرست را بررسی کنید.")
    _,listener,heard,track,whole,voice,pause,_ = pick(tables["شنیدن"],code)
    require(ident(listener) and heard==YES and track==whole==voice==GOOD and pause in (NA,GOOD),
            "بازبینی شنیداری کامل و سالم لازم است.")
    if pick(forms["reference"]["گفتار"],code)[5] not in ("ندارد",NA,"-"):
        require(pause==GOOD,"مکث عمدی باید شنیده شود.")
    _,viewer,device,physical,letters,edges,numbers,readable,_ = pick(tables["گوشی"],code)
    require(ident(viewer) and device and physical==YES and letters==edges==numbers==readable==GOOD,
            "تطابق زیرنویس روی گوشی واقعی تأیید نشده است.")
    if motion or code.startswith("M") or any(pick(tables["حرکت"],code)[1:]):
        _,reviewer,*flags,_note = pick(tables["حرکت"],code)
        require(ident(reviewer) and all(f in (GOOD,NA) for f in flags) and GOOD in flags
                and (flags[-2]==GOOD or flags[-1]==GOOD),"سوژه یا توضیح تخته نیاز به بررسی دارد.")
    return dict(minutes_to_delivery=decimal(minutes),corrections=count(changes),
                retries=count(repeats),stops=count(stops))


def motion_coverage(forms):
    labels=("hair","hands","crossing","cuts","second_person","subject","board")
    coverage={key:sum(row[i]==GOOD for row in forms["master"]["حرکت"] if row[0].startswith("M"))
              for i,key in enumerate(labels,2)}
    return coverage


def judge(forms, expected):
    votes, people, missed = [],set(),[]
    for suffix in ("a","b"):
        ballot = forms["votes-"+suffix]
        reviewers = set()
        scores = {}
        for _,who,uid,score,note in ballot["انتخاب‌ها"]:
            if not any((who,uid,score,note)):
                continue
            require(ident(who) and uid in expected and uid not in scores,"شناسهٔ رأی ناشناخته یا تکراری است.")
            require(score in ("مفید","خنثی","گمراه‌کننده"),"رأی ناقص است.")
            scores[uid]=score
            reviewers.add(who.casefold())
        total=0
        for cid,who,n,why in ballot["فرصت‌ها"]:
            require(ident(who) and (count(n)==0 or why),"فرصت‌های ازدست‌رفته را جدا ثبت کنید.")
            reviewers.add(who.casefold())
            total+=count(n)
        editors={r[-1].casefold() for r in forms["master"]["ضبط‌ها"]}
        require(len(reviewers)==1 and not reviewers & (people|editors),"دو رأی مستقل از تدوینگر لازم است.")
        require(set(scores)==set(expected),"دو بازبین باید همان انتخاب‌ها را بررسی کنند.")
        people.update(reviewers)
        missed.append(total)
        votes.append(scores)
    size=len(expected)
    useful=sum(all(row[k]=="مفید" for row in votes) for k in expected)
    misleading=sum(any(row[k]=="گمراه‌کننده" for row in votes) for k in expected)
    return dict(choices=size,useful=useful,misleading=misleading,missed=missed,
                disagreements=sum(votes[0][k]!=votes[1][k] for k in expected),
                passed=size>=30 and useful*5>=size*4 and not misleading)


def novice(forms):
    people = set()
    minutes = []
    for key in ("novice-a","novice-b"):
        _,person,*answers,t,_note = forms[key]["نصب"][0]
        require(ident(person) and person.casefold() not in people and all(s==YES for s in answers),
                "دو کاربر تازه‌کار باید نصب و نمونه را بدون تغییر کد کامل کنند.")
        people.add(person.casefold())
        minutes.append(decimal(t))
    return minutes


def phone_count(forms):
    rows = forms["master"]["عبارت‌ها"]
    done=set()
    for case,_,person,device,*checks,_note in rows:
        if not any([person,device,*checks,_note]):
            continue
        require(ident(person) and device and checks==[GOOD]*3,"یک نمونهٔ گوشی ناقص یا معیوب است.")
        done.add(count(case))
    require({37,38,39,40}<=done,"چهار نمونهٔ پایانی عدد و نفی را هم بررسی کنید.")
    return len(done)
