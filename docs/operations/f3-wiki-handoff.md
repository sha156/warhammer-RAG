# Replay the F3 wiki handoff

Run from a checkout containing `wiki_engine.f3_handoff`. Use the original `b3915e8f7` wiki, the standalone installed F3 database verified in #119, and the `data_refined` copy used for that lint run. Use a fresh scratch directory for the archive and generated output. The database SHA-256 is `d676a56611e195e1b7075000e3b38ea3781fe136414c8d1a92057b0f3cda662b`.

```powershell
git archive --format=zip --output="$scratch/baseline.zip" b3915e8f7 wiki
& $projectPython -B -X utf8 -m zipfile -e "$scratch/baseline.zip" "$scratch/base"
& $projectPython -B -X utf8 -m wiki_engine.f3_handoff `
  --wiki "$scratch/base/wiki" --db "$scratch/f3.sqlite" `
  --refined "$scratch/refined" --out "$scratch/replay"
& $projectPython -B -X utf8 -m wiki_engine lint `
  --wiki "$scratch/replay" --refined "$scratch/refined"
```

The replay checks the exact input wiki and database bytes. The existing entity generator and crosslink pass supply the reviewed canonical pages and redirects. The replay attaches each original rule body to its redirect after checking both original entity identities and their registered hashes. The World Eaters pages come from faction generation and the unit crosslink pass. The standard index and lint builders then produce the reports from the scoped wiki. The complete output must match the reviewed handoff digest before the command publishes it to the scratch destination. Repeating the replay with the same destination verifies the digest and preserves the existing files.

Set the three F3 test inputs to those copied assets and run the focused suite with JUnit XML output.

```powershell
$env:F3_WIKI_BASELINE = "$scratch/base/wiki"
$env:F3_WIKI_DB = "$scratch/f3.sqlite"
$env:F3_WIKI_REFINED = "$scratch/refined"
& $projectPython -B -X utf8 -m pytest -q -p no:cacheprovider `
  --basetemp "$scratch/pytest-green-temp" --junitxml "$scratch/pytest-green.xml" `
  tests/test_f3_wiki_handoff.py tests/test_wiki_io.py tests/test_f55_language_and_wiki.py `
  tests/test_wiki_entity_pages.py tests/test_wiki_from_db.py tests/test_wiki_build_outputs.py `
  tests/test_wiki_lint.py tests/test_wiki_crosslinks.py tests/test_web_api_wiki_route.py `
  tests/test_web_api_wiki_browse.py
```
