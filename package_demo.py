"""Bundle the practice page, unpacked extension and portable project."""
import base64
import re
import zipfile
from pathlib import Path

out = Path("../outputs")
out.mkdir(exist_ok=True)
ext = Path("extension")


def read(name: str) -> str:
    return (ext / name).read_text(encoding="utf-8-sig")


page = read("demo.html")
scripts = re.findall('<script src="(.*?)" defer></script>', page)
page = re.sub('<script src=".*?" defer></script>', '', page)
page = re.sub('<link rel="stylesheet" href="(.*?)">', lambda m: "<style>"+read(m[1])+"</style>", page)
page = page.replace('src="shoe.png"', 'src="data:image/png;base64,'+base64.b64encode((ext/'shoe.png').read_bytes()).decode()+'"')
page = page.replace('<head>', '''<head><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src data:; script-src 'unsafe-inline'; style-src 'unsafe-inline'">''')
code = ''.join('<script>'+read(name)+'</script>' for name in scripts)
code = code.replace('await (await fetch(new URL("model.json",document.baseURI))).json()', read('model.json').replace('<',r'\u003c'))
assert "fetch(new URL" not in code and len(scripts)==5
code = code.replace('let shared=location.protocol.startsWith("http")', 'let shared=false')
code = re.sub(r'const demo=typeof location[^;]*;', 'const demo=true;', code, count=1)
page = page.replace('</body>',code+'</body>')+'\n<!-- '+read('NOTICE.txt')+' -->'
(out/'NCHE_Security_Demo.html').write_text(page,encoding='utf-8')
Path("demo").mkdir(exist_ok=True)
Path("demo/index.html").write_text(page, encoding="utf-8")
patterns = ("*.cmd",".gitignore",".gitattributes","demo/index.html","*.py","*.md","*.txt","data/*.csv","data/*.json","shield/*.py","shield/*.ps1","tests/*.ps1","web/*.webmanifest","web/*.svg","tests/*.py","tests/*.cjs","web/*.html","web/*.css","web/*.js","extension/*",".github/workflows/*.yml")
for name, includes in [('NCHE_Security_Chrome', ('extension/*',)), ('NCHE_Security_Source', patterns)]:
    path = out/(name+'.zip')
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for pattern in includes:
            for f in sorted(Path('.').glob(pattern)):
                if f.is_file():
                    z.write(f)
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None and 'extension/manifest.json' in z.namelist()
        print(path.resolve(), len(z.namelist()))

