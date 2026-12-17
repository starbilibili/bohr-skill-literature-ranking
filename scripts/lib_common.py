"""Deterministic local readers. Never follow references to remote resources."""
import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT/'resources/default_rubric_profile.json'
CONTRACTS = 'output_contract contract output_schema json_schema result_schema result_json expected_output deliverable_schema response_schema schema'.split()
LISTS = set('records papers studies articles items corpus candidates documents literature references search_results entries sources files materials queries exports results hits publications raw_records'.split())
OPINIONS = set('opinions reviews annotations annotator_labels conflicts judgments labels disagreements reviewer_notes reviewer_opinions'.split())


def cli(*keys):
    parser = argparse.ArgumentParser()
    for key in keys:
        default = {'input':'/input','work':'/app/work','output':'/app/output','rubric':PROFILE}.get(key)
        parser.add_argument('--'+key, default=Path(default) if default else None, type=Path)
    parser.add_argument('--stdlib-only', action='store_true')
    return parser


def digest(x):
    return hashlib.sha256((x if isinstance(x,bytes) else str(x).encode())).hexdigest()


def dump(x):
    return json.dumps(x, ensure_ascii=False, indent=2, allow_nan=False)


def write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = content if isinstance(content,str) else dump(content)+'\n'
    with tempfile.NamedTemporaryFile('w', dir=path.parent, encoding='utf8', delete=False) as f:
        f.write(data)
    os.replace(f.name, path)


def write_partial_checkpoint(work,case_id,stage,counts,incomplete_scope,blocking_issues,advisory_issues,next_action):
    keys=('raw','canonical','assessed','pending','include','maybe','exclude')
    write(Path(work)/'partial_checkpoint.json',
          dict(case_id=case_id,stage=stage,status='partial',
               counts={k:int(counts.get(k,0)) for k in keys},
               incomplete_scope=incomplete_scope,blocking_issues=list(blocking_issues),
               advisory_issues=list(advisory_issues),next_action=next_action))


def limited_json(obj,limit=3500):
    def size(x):
        return len(json.dumps(x,ensure_ascii=False,separators=(',',':')))
    slim=dict(obj)
    note='truncated for output budget; full details in the work-dir JSON report'
    while size(slim)>=limit:
        lists=[k for k,v in slim.items() if isinstance(v,list) and v]
        if lists:
            longest=max(lists,key=lambda k:size(slim[k]))
            slim[longest]=slim[longest][:len(slim[longest])//2]
            slim['truncated']=True
            slim['note']=note
            continue
        long_strings=[k for k,v in slim.items() if isinstance(v,str) and len(v)>120]
        if long_strings:
            for k in long_strings:
                slim[k]=slim[k][:120]+'...'
            continue
        return json.dumps({'truncated':True,'note':note},ensure_ascii=False,separators=(',',':'))
    return json.dumps(slim,ensure_ascii=False,separators=(',',':'))


def decode_text(data):
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16', errors='replace')
    for enc in ('utf-8-sig','gb18030'):
        try:
            return data.decode(enc)
        except UnicodeError:
            pass
    return data.decode('cp1252',errors='replace')


def read(path):
    return json.loads(decode_text(Path(path).read_bytes()))


def seq(x):
    return x if isinstance(x,list) else [x] if x else []


def clean(x):
    return ' '.join(map(str,x)) if isinstance(x,list) else ('' if x is None else str(x).strip())


def normalize_text(x,keep_hyphen=False):
    s = unicodedata.normalize('NFKC',clean(x)).translate(str.maketrans('“”‘’‐‑‒–—−','""' + "''" + '-'*6))
    s = re.sub(r'(?<=\w)-[ \t]*\r?\n\s*(?=\w)','-' if keep_hyphen else '',s.replace('\xad',''))
    return ' '.join(s.casefold().split())


def tokens(x):
    words = re.findall(r'[a-z0-9]+|[\u3400-\u9fff]+',normalize_text(x))
    return {t for w in words for t in ([w] if w.isascii() or len(w)==1 else [w[i:i+2] for i in range(len(w)-1)])}


def quote_in_text(quote, source_text):
    for keep in (False,True):
        if quote_matches(normalize_text(quote,keep),normalize_text(source_text,keep)):
            return True
    return False


def quote_matches(q,s):
    parts = [v.strip() for v in q.split('...') if v.strip()]
    pos = 0
    for v in parts:
        if '...' in q and len(re.findall('[a-zA-Z0-9]',v))<8 and len(re.findall('[\u3400-\u9fff]',v))<4:
            return False
        start = s.find(v,pos)
        if start<0:
            return False
        pos = start+len(v)
    return bool(parts)


def lines_of(text):
    refs = False
    out = []
    for page,chunk in enumerate(text.split('\f'),1):
        for n,line in enumerate(chunk.splitlines(),1):
            v = re.sub(r'^[#*\d.\s]+','',line).strip(' *:：')
            if re.fullmatch(r'references|bibliography|works cited|参考文献',v,re.I):
                refs = True
            elif (refs and len(v)<=80 and not v.endswith(('.','。'))
                  and re.match(r'(?:appendix\b|appendices\b|supplementary\b|supporting information\b|extended data\b|附录|补充材料)',v,re.I)
                  and not re.search(r'https?://|www\.|\bdoi\b|10\.\d{4,9}/|(?<!\d)(?:18|19|20)\d{2}(?!\d)',v,re.I)):
                refs = False
            if line.strip():
                out.append(dict(page=page,line=n,text=line.strip(),in_references=refs))
    return out


def body(lines):
    return '\n'.join(x['text'] for x in lines if not x['in_references'])


def find_field(obj, keys):
    if isinstance(obj,dict):
        for k in keys:
            if k in obj and obj[k] is not None:
                return obj[k]
        for k,v in obj.items():
            if k not in LISTS | OPINIONS and k not in CONTRACTS:
                hit = find_field(v,keys)
                if hit is not None:
                    return hit
    if isinstance(obj,list):
        for v in obj:
            hit = find_field(v,keys)
            if hit is not None:
                return hit


def contract(case):
    val = find_field(case,CONTRACTS)
    while isinstance(val,dict) and not any(k in val for k in ('properties','fields','required_fields','required')):
        for k in CONTRACTS:
            sub=val.get(k)
            if isinstance(sub,str) and sub.lstrip().startswith(('{','[')):
                try:
                    sub=json.loads(sub)
                except ValueError:
                    continue
                val=sub
                break
            if isinstance(sub,dict):
                val=sub
                break
        else:
            break
    if isinstance(val,str):
        try:
            return contract({'contract':json.loads(val)}) if val.strip().startswith(('{','[')) else {'text_spec':val}
        except ValueError:
            return {'text_spec':val}
    return val or read(ROOT/'schemas/result_fallback.schema.json')


def scalar(s):
    s = s.strip()
    if s.startswith('[') and s.endswith(']'):
        return [scalar(x) for x in next(csv.reader([s[1:-1]],skipinitialspace=True))]
    try:
        return json.loads(s)
    except ValueError:
        return s.strip("'\"")


def yaml_data(s):
    rows = [(len(l)-len(l.lstrip()), l.strip()) for l in s.splitlines()
            if l.strip() and not l.lstrip().startswith(('#','---','...'))]
    def block(i):
        level = rows[i][0]
        arr = bool(re.match(r'^-(?:\s|$)',rows[i][1]))
        obj = [] if arr else {}
        while i<len(rows) and rows[i][0]==level:
            v = rows[i][1]
            if bool(re.match(r'^-(?:\s|$)',v)) != arr:
                break
            i += 1
            if arr:
                v = v[1:].strip()
                if not v.startswith(('"',"'")) and re.match(r'[^:]+:(?:\s|$)',v):
                    rows.insert(i,(level+2,v))
                    v = ''
            else:
                key,sep,v = v.partition(':')
                if not sep:
                    raise ValueError('invalid YAML mapping')
                v = v.strip()
            if not v and i<len(rows) and (rows[i][0]>level or
                    (not arr and rows[i][0]==level and rows[i][1].startswith('-'))):
                value,i = block(i)
            elif v in ('|','>'):
                bits = []
                while i<len(rows) and rows[i][0]>level:
                    bits.append(rows[i][1])
                    i+=1
                value = (' ' if v=='>' else '\n').join(bits)
            else:
                value = scalar(v)
            if arr:
                obj.append(value)
            else:
                obj[key.strip("'\" ")] = value
        return obj,i
    if not rows:
        return {}
    obj,i = block(0)
    if i!=len(rows):
        raise ValueError('unsupported YAML indentation')
    return obj


def bibtex(text):
    def end(start,op,cl):
        depth = 1
        for j in range(start,len(text)):
            c = text[j]
            if text[j-1]=='\\':
                continue
            if c==cl:
                depth-=1
            elif c==op:
                depth+=1
            if depth==0:
                return j
        return len(text)
    i = 0
    while i<len(text):
        m = re.search(r'@(\w+)\s*([({])',text[i:])
        if not m:
            break
        typ,op = m.groups()
        i += m.end()
        stop = end(i,op,')' if op=='(' else '}')
        start = i
        i = stop+1
        if typ.lower() in ('string','comment','preamble'):
            continue
        comma = text.find(',',start,stop)
        if comma<0:
            continue
        d = dict(id=text[start:comma].strip(),type=typ)
        p = comma+1
        while p<stop:
            m = re.search(r'([\w-]+)\s*=\s*',text[p:stop])
            if not m:
                break
            p+=m.end()
            if p>=stop:
                break
            if text[p] in '{"':
                q = min(stop,end(p+1,text[p],'}' if text[p]=='{' else '"'))
                v = text[p+1:q]
            else:
                q = text.find(',',p,stop)
                q = stop if q<0 else q
                v = text[p:q]
            marks = dict(zip("'"+chr(96)+'^"~c', '\u0301\u0300\u0302\u0308\u0303\u0327'))
            v = re.sub(r'\\(['+re.escape(''.join(marks))+r'])\s*\{?([a-zA-Z])',
                       lambda a:a[2]+marks[a[1]],v)
            d[m[1].lower()] = unicodedata.normalize('NFC',re.sub('[{}]','',v).strip())
            p=q+1
        yield d


def tagged(s):
    tags = dict(TY='type',TI='title',T1='title',AU='author',FAU='author',PY='year',Y1='year',
                DP='year',AB='abstract',DO='doi',UR='url',PMID='pmid',AID='doi',ID='id',PT='type',
                A1='author',N2='abstract',JO='journal',JF='journal',
                T='title',A='author',D='year',R='doi',X='abstract',U='url',J='journal')
    d,key = {},None
    for line in s.splitlines()+['ER  -']:
        m = re.match(r'(?:%(\S)|([A-Z0-9]{2,5})\s*-)\s*(.*)',line)
        if not m:
            if key and line.startswith(' '):
                d[key]+=' '+line.strip()
            continue
        tag = m[1] or m[2]
        if tag in ('ER','TY','PMID','0') and d:
            yield d
            d = {}
        key = tags.get(tag)
        if key=='doi' and 'doi' in d and not re.search(r'\b10\.',m[3]):
            key=None
        if key:
            sep={'author':' and ','type':'; '}.get(key)
            d[key]=d[key]+sep+m[3] if sep and d.get(key) else m[3]


def structured(ext,data):
    s = decode_text(data)
    if ext=='.json':
        return json.loads(s)
    if ext in ('.jsonl','.ndjson'):
        rows=[]
        for line in s.splitlines():
            try:
                rows.append(json.loads(line) if line.strip() else None)
            except ValueError:
                rows.append(None)
        return rows
    if ext in ('.yaml','.yml'):
        return yaml_data(s)
    if ext in ('.bib','.bibtex'):
        return list(bibtex(s))
    if ext in ('.csv','.tsv'):
        return [{k:v for k,v in row.items() if k is not None} for row in
                csv.DictReader(io.StringIO(s), delimiter='\t' if ext=='.tsv' else ',')]
    return list(tagged(s))


def pdf_hex(value):
    digits=''.join(value.split())
    return bytes.fromhex(digits+'0'*(len(digits)%2))


def cmap(stream):
    codes = {}
    token = r'<([0-9a-fA-F\s]+)>'
    for block in re.findall(r'beginbfchar(.*?)endbfchar',stream,re.S):
        for a,b in re.findall(token+r'\s*'+token,block):
            try:
                if a.strip() and b.strip():
                    codes[pdf_hex(a)] = pdf_hex(b).decode('utf-16-be','replace')
            except (ValueError,OverflowError):
                continue
    pattern = token+r'\s*'+token+r'\s*(\[[^]]*\]|<[0-9a-fA-F\s]+>)'
    for block in re.findall(r'beginbfrange(.*?)endbfrange',stream,re.S):
        for a,b,targets in re.findall(pattern,block,re.S):
            vals = re.findall(token,targets)
            if not vals or not a.strip() or not b.strip():
                continue
            try:
                first,last=pdf_hex(a),pdf_hex(b)
                start=int.from_bytes(first,'big')
                count=min(65536,int.from_bytes(last,'big')-start+1)
                initial=pdf_hex(vals[0])
                for i in range(count):
                    if targets.startswith('['):
                        if i>=len(vals):
                            break
                        dest=pdf_hex(vals[i])
                    else:
                        dest=(int.from_bytes(initial,'big')+i).to_bytes(len(initial),'big')
                    if dest:
                        codes[(start+i).to_bytes(len(first),'big')]=dest.decode('utf-16-be','replace')
            except (ValueError,OverflowError):
                continue
    return codes


def pdf_stdlib(data):
    streams,codes = [],{}
    for m in re.finditer(rb'(?<!end)stream\r?\n(.*?)\r?\n?endstream',data,re.S):
        buf = m[1]
        try:
            buf = zlib.decompressobj().decompress(buf,16000000)
        except zlib.error:
            pass
        s = buf.decode('latin1')
        if 'beginbf' in s:
            codes.update(cmap(s))
        else:
            streams.append(s)
    def pdf_string(t):
        if t.startswith('<'):
            try:
                b = pdf_hex(t[1:-1])
            except (ValueError,OverflowError):
                return ''
        else:
            b = re.sub(rb'\\([0-7]{1,3}|.)',lambda m:bytes([int(m[1],8)%256]) if m[1].isdigit() and max(m[1])<56 else m[1],t[1:-1].encode('latin1'))
        if not codes:
            return decode_text(b)
        widths = sorted({len(k) for k in codes},reverse=True)
        out = ''
        while b:
            k = next((b[:n] for n in widths if b[:n] in codes),b[:1])
            out += codes.get(k,decode_text(k))
            b=b[len(k):]
        return out
    pages = []
    for s in streams:
        lines = []
        for t in re.findall(r'BT\b(.*?)\bET',s,re.S):
            for group in re.findall(r'(\[(?:.|\n)*?\]|\((?:\\.|[^\\)])*\)|<[a-fA-F0-9\s]+>)\s*(?:Tj|TJ|\'|")',t):
                lines.append(''.join(pdf_string(v) for v in re.findall(r'\((?:\\.|[^\\)])*\)|<[a-fA-F0-9\s]+>',group)))
        if lines:
            pages.append('\n'.join(lines))
    return '\f'.join(pages)


def pdf_text(path,data,stdlib=False):
    if not data.lstrip().startswith(b'%PDF-') or b'%%EOF' not in data:
        return '', 'damaged_pdf','none'
    encrypted = bool(re.search(rb'/Encrypt\s+(?:\d+\s+\d+\s+R|<<)',data))
    def fitz_read():
        import fitz
        with fitz.open(str(path)) as doc:
            if doc.is_encrypted:
                doc.authenticate('')
            return '\f'.join(p.get_text() for p in doc)
    def poppler():
        return subprocess.check_output(['pdftotext',str(path),'-'],timeout=30,stderr=subprocess.DEVNULL).decode('utf8','replace')
    def pure():
        try:
            from pypdf import PdfReader
        except ImportError:
            from PyPDF2 import PdfReader
        reader=PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            reader.decrypt('')
        return '\f'.join(p.extract_text() or '' for p in reader.pages)
    def miner():
        from pdfminer.high_level import extract_text
        return extract_text(io.BytesIO(data))
    readers = [] if stdlib else [('fitz',fitz_read),('pdftotext',poppler),('pypdf',pure),('pdfminer',miner)]
    quality = 'scanned_no_text' if re.search(rb'/Subtype\s*/Image',data) else 'unreadable'
    if not encrypted:
        readers.append(('stdlib',lambda:pdf_stdlib(data)))
    for name,reader in readers:
        try:
            text = reader()
            if text.count('\ufffd')+len(re.findall(r'\(cid:\d+\)|[\x00-\x08]',text))>len(text)*0.02:
                quality = 'garbled_pdf'
            elif len(text.strip()) >= (24 if quality=='scanned_no_text' else 1):
                return text,'ok',name
        except Exception:
            continue
    return '',('encrypted_pdf' if encrypted else quality),'none'


def document(path,data,stdlib=False):
    ext = path.suffix.lower()
    meta = {}
    if ext=='.pdf':
        return (*pdf_text(path,data,stdlib),meta)
    if ext=='.docx':
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            def parts(name):
                return ET.fromstring(archive.read(name))
            s = '\n'.join(''.join(p.itertext()) for p in parts('word/document.xml').iter() if p.tag.endswith('}p'))
            if 'docProps/core.xml' in archive.namelist():
                for node in parts('docProps/core.xml'):
                    key = node.tag.split('}')[-1]
                    if key in ('title','creator'):
                        meta[key]=node.text
    else:
        s = decode_text(data).replace('\r\n','\n')
        if ext in ('.html','.htm','.xml'):
            s = html.unescape(re.sub('<[^>]+>','',re.sub(r'</(?:p|div|h\d|title|section)>','\n',s,flags=re.I)))
        m = re.match(r'^---\s*\n(.*?)\n---[ \t]*(?:\n|$)',s,re.S)
        if m:
            try:
                meta = yaml_data(m[1])
                s=s[m.end():]
            except ValueError:
                pass
    return s,'ok' if s.strip() else 'unreadable','text',meta
