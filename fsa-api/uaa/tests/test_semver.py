#!/usr/bin/env python3
import importlib.util, pathlib, sys, unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("uaa_semver",ROOT/"lib"/"semver.py")
semver=importlib.util.module_from_spec(spec); sys.modules[spec.name]=semver; spec.loader.exec_module(semver)
class SemVerTests(unittest.TestCase):
    def test_strict_syntax(self):
        self.assertEqual(semver.parse("1.2.3-alpha.1+build.7").text,"1.2.3-alpha.1+build.7")
        for bad in ("01.2.3","1.02.3","1.2.03","1.2","v1.2.3","1.2.3-01","1.2.3-","1.2.3+"):
            with self.subTest(bad=bad), self.assertRaises(semver.SemVerError): semver.parse(bad)
    def test_precedence_chain(self):
        chain=["1.0.0-alpha","1.0.0-alpha.1","1.0.0-alpha.beta","1.0.0-beta","1.0.0-beta.2","1.0.0-beta.11","1.0.0-rc.1","1.0.0"]
        for a,b in zip(chain,chain[1:]): self.assertLess(semver.compare(semver.parse(a),semver.parse(b)),0)
    def test_build_ignored(self): self.assertEqual(semver.compare(semver.parse("1.2.3+one"),semver.parse("1.2.3+two")),0)
    def test_numeric_pre_lower_than_text(self): self.assertLess(semver.compare(semver.parse("1.0.0-1"),semver.parse("1.0.0-alpha")),0)
    def test_increments_clear_metadata(self):
        self.assertEqual(semver.increment(semver.parse("1.2.3-rc.1+build"),"major").text,"2.0.0")
        self.assertEqual(semver.increment(semver.parse("1.2.3"),"minor").text,"1.3.0")
        self.assertEqual(semver.increment(semver.parse("1.2.3"),"patch").text,"1.2.4")
    def test_constraints(self):
        v=semver.parse("1.5.2")
        for c in (">=1.2.0 <2.0.0","^1.2.0","~1.5.0","1.x || >=2.0.0"): self.assertTrue(semver.satisfies(v,c),c)
        self.assertFalse(semver.satisfies(v,"<1.0.0"))
        with self.assertRaises(semver.SemVerError): semver.satisfies(v,"1.2.3 - 2.0.0")
    def test_sort(self):
        out=semver.execute({"operation":"sort","versions":["2.0.0","1.0.0","1.0.0-rc.1"]})
        self.assertEqual(out["versions"],["1.0.0-rc.1","1.0.0","2.0.0"])
    def test_stable_parse(self):
        d={"operation":"parse","version":"1.2.3+meta"}
        self.assertEqual(semver.execute(d),semver.execute({"operation":"parse","version":semver.execute(d)["version"]}))
if __name__=="__main__": unittest.main()
