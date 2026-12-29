"""Corruption must be caught before a package is extracted or run."""
from io import BytesIO
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import BadZipFile

import package_check as packages
from package_check import archive, verify
from release_policy import digest, portable, review, text_check, REVIEWED, TEMPLATES
from rehearse_upgrade import frozen, move


class ArchiveTests(unittest.TestCase):
    def test_exact_content(self):
        expected = {"skill/SKILL.md":b"skill","skill/scripts/entry.py":b"source"}
        content = archive(expected)
        verify(BytesIO(content),expected)
        self.assertEqual(archive(dict(reversed(list(expected.items())))),content)
        for bad in (content[:-12],archive({}),archive(dict(expected,extra=b"extra")),
                    archive({**expected,"skill/SKILL.md":b"changed"}),
                    archive({**expected,"../outside":b"bad"})):
            with self.assertRaises((ValueError,BadZipFile)):
                verify(BytesIO(bad),expected)


    def test_inventory_rejects_personal_or_missing_entries(self):
        for name in ("notes.md","tests/field/forms/people.xlsx","session.json","voice.wav",
                     "models/weights","node_modules/app/index.js","image.bin","credentials.txt"):
            with self.subTest(path=name), self.assertRaisesRegex(ValueError,"inventory"):
                review(dict.fromkeys([*REVIEWED,name],b""),packages.SKILL)
        with self.assertRaisesRegex(ValueError,"inventory"):
            review(dict.fromkeys(REVIEWED-{"LICENSE"},b""),packages.SKILL)
        for name in ("folder/../extra","node_modules/a","a//b","aux.txt","file:stream",
                     "/absolute",".env/secret","folder\\x","output.",".git/config"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                portable(name)

    def test_text_scan_redacts_match(self):
        user="test_person"
        for private in ["X:"+"/"+user, "Y:"+chr(92)+user, "/home"+"/"+user,
                        "file:"+"/"+user, chr(92)*2+"host"+chr(92)+user,
                        user+"@"+"example.org",user+"\0"]:
            with self.assertRaises(ValueError) as err:
                text_check("guide.md",private.encode())
            self.assertNotIn(user,str(err.exception))
        text_check("guide.md","../models/face.onnx https://example.org/a".encode())

    def test_only_reviewed_readme_illustration(self):
        image="docs/images/persian-video-editor.webp"
        self.assertIn(image,REVIEWED)
        with patch("release_policy.REVIEWED",{image}):
            with self.assertRaisesRegex(ValueError,"Unreviewed README illustration"):
                review({image:b"unreviewed replacement"},packages.SKILL)
        with self.assertRaisesRegex(ValueError,"inventory"):
            review(dict.fromkeys([*REVIEWED,"docs/images/extra.webp"],b""),packages.SKILL)

    def test_only_reviewed_workbooks(self):
        for name,expected in TEMPLATES.items():
            body=(Path(__file__).parent/"field"/"templates"/name).read_bytes()
            self.assertEqual(digest(body),expected)
            path="tests/field/templates/"+name
            with patch("release_policy.REVIEWED",{path}),self.assertRaisesRegex(ValueError,"blank"):
                review({path:body+b"filled"},packages.SKILL)

    def test_rehearsal_never_merges_or_replaces(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            project=root/"baseline"
            project.mkdir()
            marker=project/"local-note"
            marker.write_bytes(b"old")
            (root/"existing").mkdir()
            for dest in (root/"existing",root.parent/"not-in-rehearsal"):
                with self.assertRaises(ValueError):
                    move(root,project,dest)
                self.assertEqual(marker.read_bytes(),b"old")
            with self.assertRaisesRegex(ValueError,"fingerprint"):
                frozen(marker,"0"*64)

    def test_prepared_release_must_be_exact(self):
        # Exercise re-verification even when running from the installed ZIP without Git.
        docs={"skills/"+packages.NAME+"/test.txt":b"hello"}
        for template in TEMPLATES:
            docs["tests/field/templates/"+template]=b"fixture"
        for name in ("field.py","measure.py","START.md"):
            docs["tests/field/"+name]=b"fixture"
        def fake_git(*args):
            return b"" if args[0]=="status" else b"a"*40
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(StringIO()), patch.object(packages,"git",side_effect=fake_git), \
             patch.object(packages,"snapshot",return_value=docs), \
             patch.object(packages,"validate",return_value="test"),patch.object(packages,"inventory",return_value={}):
            out=Path(tmp)/"candidate"
            result=packages.build(out)
            self.assertEqual(result,packages.build(out,verify_only=True))
            for file in [*result.values(),out/"release-manifest.json",out/"SHA256SUMS"]:
                content=file.read_bytes()
                file.write_bytes(content+b"\n")
                with self.assertRaises(ValueError):
                    packages.build(out,verify_only=True)
                file.write_bytes(content)
            (out/"unreviewed").write_bytes(b"unexpected")
            with self.assertRaises(ValueError):
                packages.build(out,verify_only=True)
