"""Turn short job ids (printed by research/jh_new.py) back into the JSON the apply scripts need, so the ids are all
that goes into a command. Usage:
  python3 research/jh_urls.py nk  111226016421 111226018914   -> [["https://www.naukri.com/job-listings-<slug>","18"], ...]  (__nkQueue)
  python3 research/jh_urls.py slugs 111226016421 ...           -> ["<slug>", ...]  (__extSlugs / nk_jd_quick)
  python3 research/jh_urls.py hr  1689079 ...                  -> ["<hirist slug>", ...]  (__hrQueue)
Example: node research/pw.js research/nk_batch.gen.js --var "__nkQueue=$(python3 research/jh_urls.py nk 111226016421)" """
import json, sys
slugs = json.load(open('/tmp/jh/slugs.json'))
kind, ids = sys.argv[1], sys.argv[2:]
s = [slugs[i] for i in ids]
print(json.dumps([['https://www.naukri.com/job-listings-' + x, '18'] for x in s] if kind == 'nk' else s))
