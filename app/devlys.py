# DevLys 010 <-> normal Hindi, for the Section 14 Word files. Tested on every Hindi word of a real Section 14 file.
#   python3 devlys.py read  FILE.docx            print the text in normal Hindi, one line per paragraph
#   python3 devlys.py write IN.docx OUT.docx     turn normal Hindi text in a Word file into DevLys 010 (English stays in Times New Roman)
#   u2d("normal Hindi") -> DevLys letters,  d2u("DevLys letters") -> normal Hindi
import re,sys,zipfile,copy,xml.etree.ElementTree as T
M=[('ñ','॰'),('Q+Z','QZ+'),('sas','sa'),('aa','a'),(')Z','र्द्ध'),('ZZ','Z'),('=kk','=k'),('f=k','f='),
("‘",'"'),('å','०'),('_','ऋ'),('z','्र'),('Ÿk','त्त'),('Ÿ','त्त्'),('Ì','द्द'),
('fQ+','fQ+'),('d+','क़'),('[+k','ख़'),('t+','ज़'),('M+','ड़'),('<+','ढ़'),('Q+','फ़'),(';+','य़'),
('ÙkÙk','त्तत्त'),('Ùk','त्त'),('Ù','त्त्'),('Ük','श'),('Ü','श्'),('’k','श'),("'k",'श'),("’",'श्'),("'",'श्'),('"k','ष'),('"','ष्'),
('[k','ख'),('[','ख्'),('?k','घ'),('?','घ्'),('.k','ण'),('.','ण्'),('/k','ध'),('/','ध्'),('Hk','भ'),('H','भ्'),('Fk','थ'),('F','थ्'),
('{k','क्ष'),('{','क्ष्'),('=','त्र'),('«','त्र्'),('Kk','ज्ञ'),('K','ज्ञ'),('Jh','श्री'),('J','श्र'),(')','द्ध'),('|','द्य'),('}','द्व'),('ç','प्र'),('Á','प्र'),('æ','द्र'),('Ø','क्र'),('Ý','फ्र'),('#','रु'),(':','रू'),('Vª','ट्र'),('Mª','ड्र'),('ª','्र'),('ê','ट्ट'),('g`','हृ'),
('vks','ओ'),('vkS','औ'),('vk','आ'),('v','अ'),('bZ','ई'),('b','इ'),('m','उ'),('Å','ऊ'),(',s','ऐ'),(',','ए'),
('dk','का'),('D','क्'),('d','क'),('X','ग्'),('x','ग'),('p','च'),('P','च्'),('N','छ'),('t','ज'),('T','ज्'),('>','झ'),('V','ट'),('B','ठ'),('M','ड'),('<','ढ'),('r','त'),('R','त्'),('n','द'),('u','न'),('U','न्'),('i','प'),('I','प्'),('Q','फ'),('¶','फ्'),('c','ब'),('C','ब्'),('e','म'),('E','म्'),(';','य'),('¸','य्'),('j','र'),('y','ल'),('Y','ल्'),('G','ळ'),('o','व'),('O','व्'),('l','स'),('L','स्'),('g','ह'),('H','भ्'),
('ks','ो'),('kS','ौ'),('k','ा'),('h','ी'),('q','ु'),('w','ू'),('`','ृ'),('s','े'),('S','ै'),('a','ं'),('¡','ँ'),('W','ॅ'),('~','्'),
('A','।'),('&','-'),('-','.'),(']',','),('@','/'),('¼','('),('½',')'),('(',';'),('%',':'),('Þ','“'),('ß','”'),('\\','?')]
SRC={a:b for a,b in M if not (a in('ZZ','sas','aa',')Z','=kk','f=k','Q+Z','fQ+','‘'))}
KEYS=sorted(SRC,key=len,reverse=True)
import unicodedata
C="\u0915-\u0939\u0958-\u095f"; NK="\u093c"
CL=f"(?:[{C}]{NK}?\u094d)*[{C}]{NK}?"
nf=lambda x:unicodedata.normalize("NFC",x)
def d2u(s):
    o='';i=0
    while i<len(s):
        c=s[i]
        if c=='f': o+='\x01'; i+=1; continue
        if c=='Z': o+='\x02'; i+=1; continue
        for k in KEYS:
            if s.startswith(k,i): o+=SRC[k]; i+=len(k); break
        else: o+=c; i+=1
    o=re.sub(f'\x01({CL})',lambda m:m.group(1)+'ि',o)
    o=re.sub(f'({CL})([ािीुूृेैोौंँॅ]*)\x02',lambda m:'र्'+m.group(1)+m.group(2),o)
    o=o.replace('्ा','').replace('ॅंू','ूँ').replace('ँंू','ूँ').replace('ंॅू','ूँ').replace('ंे','ें').replace('ंै','ैं').replace('ंी','ीं').replace('्ो','ो')
    return nf(o.replace('आॅ','ऑ').replace('ाे','ो').replace('ाै','ौ').replace('अा','आ').replace('ाॅ','ॉ').replace('\x02','र्'))

# ---- the other way: normal Hindi -> DevLys 010
FULL={'क':'d','ख':'[k','ग':'x','घ':'?k','च':'p','छ':'N','ज':'t','झ':'>','ट':'V','ठ':'B','ड':'M','ढ':'<','ण':'.k','त':'r','थ':'Fk','द':'n','ध':'/k','न':'u','प':'i','फ':'Q','ब':'c','भ':'Hk','म':'e','य':';','र':'j','ल':'y','ळ':'G','व':'o','श':"'k",'ष':'"k','स':'l','ह':'g'}
HALF={'क':'D','ग':'X','च':'P','ज':'T','त':'R','न':'U','प':'I','फ':'¶','ब':'C','म':'E','य':'¸','ल':'Y','व':'O','स':'L'}
HALF.update({k:v[:-1] for k,v in FULL.items() if len(v)==2})
V='्'; NU='़'
LIG={'क्ष':'{k','त्र':'=','ज्ञ':'Kk','श्र':'J','द्ध':')','द्य':'|','द्व':'}','द्द':'Ì','प्र':'ç','द्र':'æ','क्र':'Ø','फ्र':'Ý','ट्र':'Vª','ड्र':'Mª','ट्ट':'ê','त्त':'Ùk'}
LIGH={'क्ष':'{','त्र':'«','ज्ञ':'K','त्त':'Ù'}
IND={'अ':'v','आ':'vk','इ':'b','ई':'bZ','उ':'m','ऊ':'Å','ऋ':'_','ए':',','ऐ':',s','ओ':'vks','औ':'vkS','ऑ':'vkW'}
MAT={'ा':'k','ी':'h','ु':'q','ू':'w','ृ':'`','े':'s','ै':'S','ो':'ks','ौ':'kS','ॉ':'kW','ं':'a','ँ':'¡','ॅ':'W'}
PUN={'।':'A','-':'&','.':'-',',':']','/':'@','(':'¼',')':'½',';':'(',':':'%','“':'Þ','”':'ß','?':'\\','०':'å',' ':' ','\u200c':''}
PUN.update({c:c for c in '0123456789'})
SYL=re.compile('((?:[क-ह]़?्)*[क-ह]़?)(्?)([ा-ौॅ]?)([ंँ]?)')
def cons(cl,half):
    "cl = consonants joined by virama"
    o='';i=0;n=len(cl)
    while i<n:
        three=cl[i:i+3]; last=i+3>=n
        if three in LIG:
            nx=cl[i+3:i+4]
            if last and not half: o+=LIG[three]; i+=3; continue
            if (nx==V or (last and half)) and three in LIGH: o+=LIGH[three]; i+=3+(nx==V); continue
        c=cl[i]; i+=1; nk=cl[i:i+1]==NU; i+=nk
        joined=cl[i:i+1]==V; i+=joined
        if joined and cl[i:]=='र' : o+=FULL[c]+('+' if nk else '')+('ª' if c in 'टठडढछ' else 'z'); break
        if joined or (half and i>=n):
            o+=HALF[c] if c in HALF and not nk else FULL[c]+('+' if nk else '')+'~'
        else: o+=FULL[c]+('+' if nk else '')
    return o
def u2d(s):
    s=unicodedata.normalize('NFD',s); o='';i=0
    while i<len(s):
        m=SYL.match(s,i)
        if m:
            cl,vi,ma,na=m.groups(); reph=cl.startswith('र्') and len(cl)>2
            if reph: cl=cl[2:]
            if not vi and cl=='र' and ma in 'ुू' and ma: b={'ु':'#','ू':':'}[ma]; ma=''
            elif not vi and cl=='ह' and ma=='ृ': b='g`'; ma=''
            else: b=cons(cl,bool(vi) and m.end()<len(s) and '\u0900'<=s[m.end()]<='\u097f' and s[m.end()] not in '।०')+('~' if vi and not (m.end()<len(s) and '\u0900'<=s[m.end()]<='\u097f' and s[m.end()] not in '।०') else '')
            if ma=='ि': b='f'+b; ma=''
            o+=b+(MAT[ma] if ma else '')+('Z' if reph else '')+(MAT[na] if na else ''); i=m.end(); continue
        c=s[i]; 
        for t in (IND,MAT,PUN):
            if c in t: o+=t[c]; break
        else: raise ValueError('no DevLys letter for %r in %r'%(c,s[max(0,i-10):i+10]))
        i+=1
    return o

W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'; w='{%s}'%W; XS='{http://www.w3.org/XML/1998/namespace}space'
F='DevLys 010'; SIZE={'22':'28','28':'36'}
RO='rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof'.split()
def classes(txt):
    "one letter per character: H = DevLys, L = Times New Roman, | = tab or line break"
    n=len(txt); c=[None]*n
    for m in re.finditer(r'\.{3,}|…+',txt):
        for i in range(*m.span()): c[i]='L'
    for i,ch in enumerate(txt):
        if ch in '\t\n': c[i]='|'
        elif c[i] is None and '\u0900'<=ch<='\u097f': c[i]='H'
        elif c[i] is None and (ch.isalpha() or ch in '"&—'): c[i]='L'
    if 'H' not in c: return ['L' if x!='|' else x for x in c]
    i=0
    while i<n:
        if c[i] is not None: i+=1; continue
        j=i
        while j<n and c[j] is None: j+=1
        a=c[i-1] if i else '|'; b=c[j] if j<n else '|'; a=None if a=='|' else a; b=None if b=='|' else b; g=txt[i:j]
        if a is None and b is None: k=['L']*len(g)
        elif a is None or b is None or a==b: k=[a or b]*len(g)
        elif a=='H': s=g.find(' '); s=len(g) if s<0 else s+1; k=['H']*s+['L']*(len(g)-s)
        else: s=g.rfind(' '); s=len(g) if s<0 else s; k=['L']*s+['H']*(len(g)-s)
        if b=='L':
            q=len(g)
            while q and g[q-1] in '“(': q-=1; k[q]='L'
        c[i:j]=k; i=j
    st=[]
    for i,ch in enumerate(txt):
        if ch=='(': st.append(i)
        elif ch==')' and st: c[i]=c[st.pop()]
    return c
def main(src,dst):
    z=zipfile.ZipFile(src); files={n:z.read(n) for n in z.namelist()}
    for k,u in re.findall(r'xmlns:(\w+)="([^"]+)"',files['word/document.xml'][:6000].decode('utf8','ignore')):
        if not re.match(r'ns\d',k): T.register_namespace(k,u)
    d=T.fromstring(files['word/document.xml'])
    for p in d.iter(w+'p'):
        runs=[r for r in p if r.tag==w+'r']; assert len(runs)==len(list(p.iter(w+'r')))
        at=[(r,e,ch) for r in runs for e in r if e.tag!=w+'rPr' for ch in ((e.text or '') if e.tag==w+'t' else '\t' if e.tag==w+'tab' else '\n')]
        cl=classes(''.join(x[2] for x in at)); k=0
        for r in runs:
            rp=r.find(w+'rPr'); parts=[]
            for e in r:
                if e.tag==w+'rPr': continue
                if e.tag!=w+'t': parts.append(('L',e)); k+=1; continue
                t=e.text or ''; q=cl[k:k+len(t)]; k+=len(t); i=0
                while i<len(t):
                    j=i
                    while j<len(t) and q[j]==q[i]: j+=1
                    parts.append((q[i],t[i:j])); i=j
            if not any(c=='H' for c,_ in parts): continue
            out=[]
            for c,v in parts:
                if not out or out[-1][0]!=c:
                    n=T.Element(w+'r'); q=copy.deepcopy(rp); n.append(q); out.append((c,n))
                    if c=='H':
                        f=q.find(w+'rFonts'); f.attrib.clear(); f.attrib.update({w+a:F for a in('ascii','hAnsi','eastAsia','cs')})
                        for s in('sz','szCs'): x=q.find(w+s); x.set(w+'val',SIZE[x.get(w+'val')])
                        i=max([i for i,x in enumerate(q) if x.tag[len(w):] in RO],default=-1); q.insert(i+1,T.Element(w+'noProof'))
                        for s in('cs','rtl','lang'):
                            for x in q.findall(w+s): q.remove(x)
                if isinstance(v,str):
                    if c=='H':
                        assert not re.match('[\u093c-\u094d\u0900-\u0903]',v),v
                        v=u2d(re.sub('(श्रीमान्)(जी)|(तद्)(धीन)',lambda m:(m[1] or m[3])+'\u200c'+(m[2] or m[4]),v))
                    t=T.Element(w+'t'); t.text=v; t.set(XS,'preserve'); v=t
                out[-1][1].append(v)
            i=list(p).index(r); p.remove(r)
            for m,(c,n) in enumerate(out): p.insert(i+m,n)
    files['word/document.xml']=T.tostring(d,encoding='UTF-8',xml_declaration=True)
    files['word/styles.xml']=files['word/styles.xml'].replace(b'w:cs="Mangal"',b'w:cs="Times New Roman"')
    with zipfile.ZipFile(dst,'w',zipfile.ZIP_DEFLATED) as o:
        for m in z.namelist(): o.writestr(m,files[m])
def read(f):
    for p in T.fromstring(zipfile.ZipFile(f).read('word/document.xml')).iter(w+'p'):
        seg=[]
        for r in p.iter(w+'r'):
            f_=r.find(f'{w}rPr/{w}rFonts'); D=f_ is not None and 'DevLys' in (f_.get(w+'ascii') or ''); t=''.join((e.text or '') if e.tag==w+'t' else '\t' if e.tag==w+'tab' else '' for e in r)
            if seg and seg[-1][0]==D: seg[-1][1]+=t
            else: seg.append([D,t])
        s=''.join(d2u(t) if D else t for D,t in seg)
        if s.strip(): print(s)
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='read': read(sys.argv[2])
    elif len(sys.argv)==4 and sys.argv[1]=='write': main(sys.argv[2],sys.argv[3])
    else: print(open(__file__,encoding='utf8').read().split('import re')[0])
