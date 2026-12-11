#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sinh các bảng LaTeX từ dữ liệu phân tích trong data/*.txt và data/sql_tables.json.

Chạy từ thư mục gốc báo cáo:   python3 scripts/gen_tex.py
KHÔNG sửa tay các file trong generated/. Sửa dữ liệu ở data/ rồi chạy lại script.
"""
import re, json, os, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = lambda f: os.path.join(ROOT, 'data', f)
G = lambda f: os.path.join(ROOT, 'generated', f)


def esc(s):
    mp = {'\\': '\\textbackslash{}', '&': '\\&', '%': '\\%', '$': '\\$', '#': '\\#',
          '_': '\\_\\allowbreak{}', '{': '\\{', '}': '\\}', '~': '\\textasciitilde{}',
          '^': '\\textasciicircum{}'}
    return ''.join(mp.get(c, c) for c in s)


def code(s):
    """Định danh kỹ thuật, cho phép ngắt dòng sau gạch dưới."""
    return '\\code{' + esc(s) + '}'


def modref(s):
    """01-04 -> MOD-01-04"""
    return re.sub(r'(?<![\d-])(\d\d-\d\d)(?![\d-])', r'MOD-\1', s)


ACT = {'NH': ('ACT-01', 'Nhân viên nhận hàng'), 'CH': ('ACT-02', 'Nhân viên cất hàng'),
       'SH': ('ACT-03', 'Nhân viên soạn hàng'), 'DG': ('ACT-04', 'Nhân viên đóng gói, xuất hàng'),
       'KK': ('ACT-05', 'Nhân viên kiểm kê'), 'TK': ('ACT-06', 'Thủ kho, Trưởng ca'),
       'QL': ('ACT-07', 'Quản lý kho'), 'BG': ('ACT-08', 'Ban giám đốc'),
       'AD': ('ACT-09', 'Quản trị hệ thống'), 'ERP': ('ACT-10', 'ERP, kế toán'),
       'NCC': ('ACT-11', 'Nhà cung cấp'), 'KH': ('ACT-12', 'Khách hàng, cửa hàng'),
       'TMS': ('ACT-13', 'Vận chuyển, TMS'), 'TB': ('ACT-14', 'Máy quét, RFID, máy in'),
       'SSO': ('ACT-15', 'SSO, LDAP'), 'FCM': ('ACT-16', 'FCM, APNs'),
       'SCH': ('ACT-17', 'Scheduler'), 'HD': ('ACT-18', 'Hóa đơn điện tử, thuế'),
       'HT': ('', 'Hệ thống WMS (tự động)')}
PERM = {'NH': 'Nhân viên nhận hàng thực hiện; Thủ kho, Quản lý kho xem',
        'CH': 'Nhân viên cất hàng thực hiện; Thủ kho giao việc; Quản lý kho xem',
        'SH': 'Nhân viên soạn hàng thực hiện; Thủ kho giao việc; Quản lý kho xem',
        'DG': 'Nhân viên đóng gói, xuất hàng thực hiện; Thủ kho giao việc; Quản lý kho xem',
        'KK': 'Nhân viên kiểm kê thực hiện; Thủ kho giao việc; Quản lý kho xem',
        'TK': 'Thủ kho, Trưởng ca thực hiện; Quản lý kho xem hoặc xử lý ở cấp trên',
        'QL': 'Quản lý kho thực hiện; Thủ kho xem phần liên quan',
        'BG': 'Ban giám đốc xem, duyệt cấp D3',
        'AD': 'Quản trị hệ thống thực hiện; các vai trò khác không có quyền',
        'HT': 'Hệ thống tự chạy; Thủ kho, Quản lý kho xem kết quả',
        'ERP': 'Tài khoản kỹ thuật (API) của hệ thống ngoài, do Quản trị hệ thống cấp',
        'SCH': 'Tiến trình hệ thống theo lịch do Quản trị hệ thống cấu hình'}
PERM_OVR = {'07-02': 'Thủ kho duyệt cấp D1; Quản lý kho (D2) và Ban giám đốc (D3) nhận khi chuyển cấp',
            '07-03': 'Thủ kho duyệt cấp D1; Quản lý kho (D2) và Ban giám đốc (D3) nhận khi chuyển cấp',
            '05-01': 'Mọi vai trò xem, trừ nhân viên kiểm kê và Quản trị hệ thống',
            '07-17': 'Ban giám đốc duyệt cấp D3'}
for c in ['07-10', '07-11', '07-12', '07-13', '07-14', '07-15', '07-16']:
    PERM_OVR[c] = 'Quản lý kho duyệt cấp D2'
for c in ['07-01', '07-04', '07-05', '07-07', '07-08', '07-09']:
    PERM_OVR[c] = 'Thủ kho, Trưởng ca (cấp D1)'
PRIO = {'C': 'Cao', 'T': 'Trung bình', 'L': 'Thấp'}


def readlines(f):
    return [l.rstrip('\n') for l in open(D(f), encoding='utf-8') if l.strip()]


# ------------------------------------------------------------------ nạp dữ liệu
ENT = {}
for l in readlines('entities.txt'):
    i, n, d, t = l.split('|')
    ENT[int(i)] = dict(id=int(i), name=n, desc=d, tables=t.split(','), c=[], r=[], u=[], d=[])
SQL = {t['name']: t for t in json.load(open(D('sql_tables.json'), encoding='utf-8'))}
tab2ent = {t: e['id'] for e in ENT.values() for t in e['tables']}
assert set(tab2ent) == set(SQL), (set(SQL) - set(tab2ent), set(tab2ent) - set(SQL))

PH, MODS = [], []
curph = curcn = None
for l in readlines('modules.txt'):
    f = l.split('|')
    if f[0] == '#PH':
        curph = dict(code=f[1], name=f[2], goal=f[3], ents=[int(x) for x in f[4].split(',')], cns=[], mods=[])
        PH.append(curph)
    elif f[0] == '#CN':
        curcn = dict(code=f[1], name=f[2], mods=[])
        curph['cns'].append(curcn)
    else:
        assert len(f) == 11, f[0]
        m = dict(code=f[0], name=f[1], actors=f[2].split('+'), prio=PRIO[f[3]], src=f[4],
                 inp=[x.strip() for x in f[5].split(';')], steps=[x.strip() for x in f[6].split(';')],
                 exc=[x.strip() for x in f[7].split(';') if x.strip()],
                 out=[x.strip() for x in f[8].split(';')], note=f[10], ph=curph, cn=curcn)
        cr = {'c': [], 'r': [], 'u': [], 'd': []}
        for tok in f[9].split():
            cr[tok[0]] = [int(x) for x in tok[1:].split(',') if x]
        m['cr'] = cr
        for k in 'crud':
            for e in cr[k]:
                assert e in ENT, (m['code'], e)
                ENT[e][k].append(m['code'])
        curcn['mods'].append(m)
        curph['mods'].append(m)
        MODS.append(m)


def w(name, text):
    open(G(name), 'w', encoding='utf-8').write(text)


TH = lambda s: '{\\color{white}\\bfseries ' + s + '}'


def fit_cols(cols, total, tcs):
    """Co giãn độ rộng cột p{..cm} để tổng (kể cả khoảng đệm cột) đúng bằng total cm."""
    ws = [float(re.search(r'p\{([\d.]+)cm\}', c).group(1)) for c in cols]
    avail = total - len(cols) * 2 * tcs / 28.4528   # 1 cm = 28.4528 pt
    k = avail / sum(ws)
    return [re.sub(r'p\{[\d.]+cm\}', 'p{%.2fcm}' % (w_ * k), c) for c, w_ in zip(cols, ws)]


def longtable(cols, header, rows, caption, label, font='\\footnotesize', zebra=True, total=16.0, tcs=6.0):
    cols = fit_cols(cols, total, tcs)
    head = ' & '.join(TH(h) for h in header)
    # \begingroup ... \endgroup: cỡ chữ và màu dòng của bảng không tràn sang đoạn văn phía sau
    s = ['\\begingroup' + font + '\\setlength{\\tabcolsep}{%gpt}' % tcs,
         '\\setlength{\\LTpre}{6pt}\\setlength{\\LTpost}{6pt}']
    if zebra:
        s.append('\\rowcolors{2}{white}{gray100}')
    s.append('\\begin{longtable}{' + ''.join(cols) + '}')
    s.append('\\caption{' + caption + '}\\label{' + label + '}\\\\')
    s.append('\\rowcolor{daunavy}' + head + '\\\\\\endfirsthead')
    s.append('\\multicolumn{' + str(len(cols)) + '}{l}{\\small\\itshape Bảng \\thetable{} (tiếp theo)}\\\\')
    s.append('\\rowcolor{daunavy}' + head + '\\\\\\endhead')
    s.append('\\hline\\endfoot\\hline\\endlastfoot')
    s += [r + '\\\\' for r in rows]
    s.append('\\end{longtable}\\endgroup\\par')
    return '\n'.join(s) + '\n'


L = lambda wd: '>{\\raggedright\\arraybackslash}p{%s}' % wd
LC = lambda wd: '>{\\centering\\arraybackslash}p{%s}' % wd


def items(lst, kind='ipoul'):
    """Danh sách gọn trong ô bảng: dòng thụt treo, không dùng môi trường list."""
    out = []
    for i, x in enumerate(lst):
        mark = '%d.' % (i + 1) if kind == 'ipool' else '\\textbullet'
        out.append('\\ipoitem{%s}{%s}' % (mark, esc(modref(x))))
    return ''.join(out)


# ------------------------------------------------------------------ 2.1 tác nhân
act_rows = []
for i, (k, (cid, nm)) in enumerate([(k, v) for k, v in ACT.items() if k != 'HT']):
    kind = 'Chính (người dùng ứng dụng)' if i < 9 else 'Phụ (hệ thống, thiết bị)'
    mods = sorted({m['code'] for m in MODS if k in m['actors']})
    use = ', '.join('MOD-' + c for c in mods[:5]) + (', …' if len(mods) > 5 else '')
    act_rows.append(' & '.join([cid, '\\textbf{' + esc(nm) + '}', kind, str(len(mods)), use]))
w('tb-actors.tex', longtable([L('1.8cm'), L('4.0cm'), L('3.6cm'), LC('1.6cm'), L('4.8cm')],
                             ['Mã', 'Tác nhân', 'Loại', 'Số module', 'Module tiêu biểu'], act_rows,
                             'Danh sách 18 tác nhân của hệ thống', 'tab:actors'))

# ------------------------------------------------------------------ 2.2 FR, 2.3 NFR, 2.4 quy tắc
fr_rows, FR = [], []
for l in readlines('fr.txt'):
    i, n, d, p, s, m = l.split('|')
    FR.append(dict(id=i, name=n, mods=m.split(',')))
    fr_rows.append(' & '.join([i, '\\textbf{' + esc(n) + '}', esc(d), p, esc(s)]))
w('tb-fr.tex', longtable([L('1.25cm'), L('2.9cm'), L('5.8cm'), L('1.75cm'), L('3.6cm')],
                         ['Mã YC', 'Tên yêu cầu', 'Mô tả chi tiết', 'Ưu tiên', 'Nguồn'], fr_rows,
                         'Danh sách yêu cầu chức năng (FR)', 'tab:fr'))
nfr_rows = [' & '.join([a, '\\textbf{' + esc(b) + '}', esc(c), d])
            for a, b, c, d in (l.split('|') for l in readlines('nfr.txt'))]
w('tb-nfr.tex', longtable([L('1.6cm'), L('3.0cm'), L('9.0cm'), L('1.8cm')],
                          ['Mã', 'Nhóm', 'Mô tả yêu cầu', 'Ưu tiên'], nfr_rows,
                          'Danh sách yêu cầu phi chức năng (NFR)', 'tab:nfr'))
rule_rows = []
for a, b, c, d in (l.split('|') for l in readlines('rules.txt')):
    params = ', '.join(code(x.strip()) for x in c.split(','))
    rule_rows.append(' & '.join([esc(a), esc(b), params, esc(d)]))
w('tb-rules.tex', longtable([L('1.2cm'), L('4.4cm'), L('5.6cm'), L('4.3cm')],
                            ['Mã', 'Quy tắc nghiệp vụ', 'Tham số lưu trong CSDL', 'Giá trị mặc định'], rule_rows,
                            'Quy tắc nghiệp vụ cấu hình được theo từng kho', 'tab:rules'))

# ------------------------------------------------------------------ 3.1 đối tượng
SKIP = {'created_at', 'updated_at', 'created_by', 'updated_by', 'version_no'}


def attrs_of(e):
    t = SQL[e['tables'][0]]
    cols = [c['name'] for c in t['cols'] if c['name'] not in SKIP][:7]
    s = code(t['name']) + ': ' + ', '.join(code(c) for c in cols)
    if len(e['tables']) > 1:
        s += '\\par Bảng liên quan: ' + ', '.join(code(x) for x in e['tables'][1:])
    return s


def rel_of(e):
    out, inn = set(), set()
    for tn in e['tables']:
        for fk in SQL[tn]['fks']:
            o = tab2ent[fk[1]]
            if o != e['id']:
                out.add(o)
    for tn, t in SQL.items():
        if tab2ent[tn] == e['id']:
            continue
        for fk in t['fks']:
            if tab2ent[fk[1]] == e['id']:
                inn.add(tab2ent[tn])
    f = lambda s: ', '.join('ENT-%02d' % x for x in sorted(s)[:8]) + (', …' if len(s) > 8 else '')
    r = []
    if out:
        r.append('Tham chiếu: ' + f(out))
    if inn:
        r.append('Được tham chiếu: ' + f(inn))
    return '\\par '.join(r) if r else 'Không có khóa ngoại'


ent_rows = [' & '.join(['ENT-%02d' % e['id'], '\\textbf{' + esc(e['name']) + '}', esc(e['desc']),
                        attrs_of(e), rel_of(e)]) for e in ENT.values()]
w('tb-entities.tex', longtable([L('1.5cm'), L('2.4cm'), L('3.3cm'), L('5.4cm'), L('3.4cm')],
                               ['Mã đối tượng', 'Tên đối tượng', 'Mô tả', 'Thuộc tính chính',
                                'Quan hệ với đối tượng khác'], ent_rows,
                               'Danh sách đối tượng dữ liệu (30 đối tượng, ánh xạ 57 bảng)', 'tab:entities'))

# ------------------------------------------------------------------ 3.2 phân hệ
FRBY = collections.defaultdict(list)
for fr in FR:
    for m in fr['mods']:
        FRBY[m].append(fr['id'])
ph_rows = []
for p in PH:
    cns = '\\begin{ipoul}' + ''.join('\\item ' + c['code'] + ' ' + esc(c['name']) for c in p['cns']) + '\\end{ipoul}'
    ph_rows.append(' & '.join([
        'MOD-' + p['code'], '\\textbf{' + esc(p['name']) + '}', esc(p['goal']),
        ', '.join('ENT-%02d' % x for x in p['ents']),
        cns + '\\textit{FR: ' + ', '.join(x[3:] for x in sorted(FRBY[p['code']])) + '}']))
w('tb-phanhe.tex', longtable([L('1.8cm'), L('2.4cm'), L('4.0cm'), L('2.7cm'), L('5.1cm')],
                             ['Mã phân hệ', 'Tên phân hệ', 'Mục đích', 'Đối tượng liên quan',
                              'Chức năng chính thuộc phân hệ'], ph_rows,
                             'Danh sách phân hệ của hệ thống', 'tab:phanhe'))

# ------------------------------------------------------------------ 4.1 cây phân rã
# Mỗi phân hệ một cây dirtree, vẽ nhánh └── như mẫu: phân hệ -> nhóm chức năng -> module.
tree = []
for p in PH:
    tree.append('\\needspace{%d\\baselineskip}' % (len(p['mods']) + len(p['cns']) + 2))
    tree.append('{\\small\\dirtree{%')
    tree.append('.1 {\\sffamily\\bfseries\\color{daumaroon} MOD-%s %s} {\\footnotesize\\color{gray500}(%d module)}.'
                % (p['code'], esc(p['name']), len(p['mods'])))
    for c in p['cns']:
        tree.append('.2 \\textbf{%s %s}.' % (c['code'], esc(c['name'])))
        for m in c['mods']:
            tree.append('.3 \\code{MOD-%s} %s.' % (m['code'], esc(m['name'])))
    tree.append('}}\\medskip')
w('tree-41.tex', '\n'.join(tree) + '\n')


# ------------------------------------------------------------------ 4.2 IPO
def ent_names(lst):
    return ', '.join('ENT-%02d %s' % (e, esc(ENT[e]['name'])) for e in lst)


def actor_text(m):
    return '; '.join((ACT[a][0] + ' ' if ACT[a][0] else '') + esc(ACT[a][1]) for a in m['actors'])


def perm_text(m):
    if m['code'] in PERM_OVR:
        return esc(PERM_OVR[m['code']])
    seen = []
    for a in m['actors']:
        t = PERM.get(a)
        if t and t not in seen:
            seen.append(t)
    if not seen:
        seen = ['Theo ma trận phân quyền; hệ thống ngoài dùng tài khoản kỹ thuật']
    return '; '.join(esc(t) for t in seen[:2])


ipo = []
for p in PH:
    ipo.append('\\subsection{Phân hệ MOD-%s: %s}' % (p['code'], esc(p['name'])))
    ipo.append('\\noindent\\textit{%s.}\\par\\medskip' % esc(p['goal']))
    for c in p['cns']:
        ipo.append('\\subsubsection{%s %s}' % (c['code'], esc(c['name'])))
        for m in c['mods']:
            cr = m['cr']
            flow = []
            for k, lab in (('c', 'Tạo'), ('r', 'Đọc'), ('u', 'Cập nhật'), ('d', 'Xóa')):
                if cr[k]:
                    flow.append('\\textbf{%s:} %s' % (lab, ent_names(cr[k])))
            note = esc(m['note']) if m['note'] else ''
            src = 'Mã gốc trong tài liệu: ' + esc(m['src'])
            proc = items(m['steps'], 'ipool')
            if m['exc']:
                proc += '\\textit{Ngoại lệ:}\\par ' + items(m['exc'])
            rows = [('Mã module', '\\textbf{[MOD-%s]}' % m['code']),
                    ('Tên module', '\\textbf{%s}' % esc(m['name'])),
                    ('Thuộc phân hệ / Chức năng', 'MOD-%s %s \\textrightarrow{} %s %s' % (
                        p['code'], esc(p['name']), c['code'], esc(c['name']))),
                    ('Mức độ ưu tiên', m['prio'])]
            tb = ['\\needspace{10\\baselineskip}',
                  '\\noindent\\begin{minipage}{\\linewidth}\\footnotesize\\setlength{\\parskip}{0pt}'
                  '\\renewcommand{\\arraystretch}{1.12}',
                  '\\begin{tabularx}{\\linewidth}{@{}>{\\bfseries\\raggedright\\arraybackslash}p{3.6cm}X@{}}',
                  '\\toprule']
            for a, b in rows:
                tb.append('\\rowcolor{lightnavy}' + a + ' & ' + b + '\\\\')
            tb.append('\\midrule')
            tb.append('\\rowcolor{daunavy}' + TH('Hạng mục') + ' & ' + TH('Nội dung') + '\\\\')
            tb.append('Input & ' + items(m['inp']) + '\\\\')
            tb.append('Process & ' + proc + '\\\\')
            tb.append('Output & ' + items(m['out']) + '\\\\')
            tb.append('Actor & ' + actor_text(m) + '\\\\')
            tb.append('Quyền hạn & ' + perm_text(m) + '\\\\')
            tb.append('Luồng dữ liệu liên quan & ' + '\\par '.join(flow) + '\\\\')
            tb.append('Ghi chú / Ràng buộc & ' + (note + '\\par ' if note else '') + '\\textit{' + src + '}\\\\')
            tb.append('\\bottomrule\\end{tabularx}\\end{minipage}\\par\\vspace{10pt}')
            ipo.append('\n'.join(tb))
w('ipo-42.tex', '\n'.join(ipo) + '\n')

# ------------------------------------------------------------------ 5.1 CRUD
short = lambda cs: ', '.join(sorted(set(cs))) if cs else '–'
sum_rows = []
for e in ENT.values():
    cells = []
    for p in PH:
        s = ''
        for k, ch in (('c', 'C'), ('r', 'R'), ('u', 'U'), ('d', 'D')):
            if any(m['code'] in e[k] for m in p['mods']):
                s += ch
        cells.append(s or '·')
    sum_rows.append(' & '.join(['ENT-%02d' % e['id'], esc(e['name'])] + cells))
w('tb-crud-sum.tex', longtable([L('1.3cm'), L('3.9cm')] + [LC('0.85cm')] * 11,
                               ['Mã', 'Đối tượng'] + [p['code'] for p in PH], sum_rows,
                               'Ma trận CRUD tóm tắt theo phân hệ (cột là mã phân hệ MOD-xx)', 'tab:crudsum',
                               font='\\scriptsize', tcs=2.5))
NOTE = {11: 'Sổ cái bất biến: chỉ ghi thêm', 30: 'Bất biến, chỉ ghi thêm; Scheduler chỉ xóa log hết hạn lưu giữ',
        10: 'Chỉ cập nhật qua hàm lõi ghi giao dịch', 3: 'Đồng bộ từ ERP', 4: 'Đồng bộ từ ERP',
        14: 'Chỉ GRN đã duyệt mới cộng vào PO'}
crud_rows = [' & '.join(['ENT-%02d' % e['id'], '\\textbf{' + esc(e['name']) + '}', short(e['c']), short(e['r']),
                         short(e['u']), short(e['d']), esc(NOTE.get(e['id'], ''))]) for e in ENT.values()]
w('tb-crud.tex', longtable([L('1.4cm'), L('3.0cm'), L('4.4cm'), L('7.2cm'), L('4.4cm'), L('1.8cm'), L('2.4cm')],
                           ['Mã', 'Đối tượng', 'Tạo (C)', 'Đọc (R)', 'Cập nhật (U)', 'Xóa (D)', 'Ghi chú'], crud_rows,
                           'Ma trận CRUD chi tiết theo module (số hiệu xx-yy viết tắt của MOD-xx-yy)', 'tab:crud',
                           font='\\scriptsize', total=24.6, tcs=4))

# ------------------------------------------------------------------ 5.2 luồng dữ liệu
df_rows = []
for l in readlines('flows.txt'):
    i, n, a, b, d, c = l.split('|')
    df_rows.append(' & '.join([i, '\\textbf{' + esc(n) + '}', esc(modref(a)), esc(modref(b)), esc(d), esc(c)]))
w('tb-df.tex', longtable([L('1.55cm'), L('2.7cm'), L('2.3cm'), L('3.1cm'), L('3.5cm'), L('2.6cm')],
                         ['Mã luồng', 'Tên luồng', 'Từ', 'Đến', 'Dữ liệu trao đổi', 'Điều kiện'], df_rows,
                         'Danh sách luồng dữ liệu chính', 'tab:df'))

# ------------------------------------------------------------------ 6. thiết kế CSDL
TVI = {}
for l in readlines('tables.txt'):
    n, vi, d = l.split('|')
    TVI[n] = (vi, d)
assert set(TVI) == set(SQL), set(SQL) ^ set(TVI)
CDESC = {}
for l in readlines('col_desc.txt'):
    if l.startswith('#'):
        continue
    k, v = l.split('|', 1)
    CDESC[k.strip()] = v.strip()
ENUMS = json.load(open(D('sql_enums.json'), encoding='utf-8'))

# Năm cụm nghiệp vụ dùng cho cả 6.2 (nhóm bảng) và 6.3 (sơ đồ ERD).
CLUSTERS = [
    ('A', 'Kho, danh mục và người dùng',
     'warehouses warehouse_configs zones locations item_categories skus sku_barcodes suppliers customers '
     'reason_codes box_types vehicles_drivers label_templates roles permissions role_permissions '
     'sso_group_mappings users'),
    ('B', 'Nhập kho, cất hàng và tồn kho',
     'purchase_orders po_lines asns grns grn_lines lots pallets inventory_balances inventory_transactions'),
    ('C', 'Xuất kho và hàng trả',
     'outbound_orders outbound_order_lines pick_sessions pick_lines goods_issues packages return_orders_complaints'),
    ('D', 'Kiểm kê, điều chỉnh, phê duyệt và task',
     'cycle_count_sheets cycle_count_lines cycle_count_attempts stock_adjustments approval_requests '
     'approval_histories approval_delegations tasks'),
    ('E', 'Nhân lực, cảnh báo, tích hợp và nhật ký',
     'shifts shift_rosters shift_swap_requests overtime_requests overtime_participants cross_stage_transfers '
     'shift_handovers user_certifications safety_incidents devices offline_sync_batches alerts notifications '
     'integration_sync_logs audit_logs'),
]
CLUSTERS = [(k, n, t.split()) for k, n, t in CLUSTERS]
_all = [t for _, _, ts in CLUSTERS for t in ts]
assert sorted(_all) == sorted(SQL) and len(_all) == len(set(_all)), set(SQL) ^ set(_all)
TAB_CL = {t: k for k, _, ts in CLUSTERS for t in ts}


def fk_map(t):
    """cột -> (bảng, cột) được tham chiếu."""
    return {f[0]: (f[1], f[2]) for f in t['fks']}


def is_unique_col(t, c):
    if 'UNIQUE' in c['cons']:
        return True
    return any(re.fullmatch(r'UNIQUE\s*\(\s*%s\s*\)' % c['name'], u) for u in t['uniq'])


lc = lambda s: s[:1].lower() + s[1:]
PK_OF = {t['pk'][0]: tn for tn, t in SQL.items() if len(t['pk']) == 1}
MISSING = []
QTAG = re.compile(r'Q#\d+')


def clean_comment(s):
    s = re.sub(r'\[(MỚI|CẬP NHẬT)[^\]]*\]', '', s)
    s = re.sub(r'\[(Q-\d+\s*/\s*)?F\d+(,\s*F\d+)*\]', '', s)
    s = re.sub(r'\[Q#\d+[^\]]*\]', '', s)
    return s.strip(' -;,')


def enum_values(comment):
    """Chú thích dạng 'A, B, C' hoặc 'A hoặc B' -> danh sách giá trị; ngược lại None."""
    s = re.sub(r'\([^)]*\)', '', clean_comment(comment))
    parts = [p.strip() for p in re.split(r',| hoặc ', s) if p.strip()]
    if len(parts) >= 2 and all(re.fullmatch(r'[A-Za-z0-9_-]+', p) for p in parts):
        return parts
    return None


def col_desc(t, c, fks):
    n = c['name']
    d = CDESC.get(t['name'] + '.' + n) or CDESC.get(n)
    if not d:
        if n in t['pk'] and len(t['pk']) == 1:
            d = 'Khóa chính, định danh ' + lc(TVI[t['name']][0])
        elif n in fks:
            d = 'Tham chiếu ' + lc(TVI[fks[n][0]][0])
        elif n in PK_OF:
            d = 'Mã ' + lc(TVI[PK_OF[n]][0]) + ' (tham chiếu logic, không đặt khóa ngoại)'
        else:
            cc = clean_comment(c['comment'])
            d = cc if cc and not enum_values(c['comment']) else ''
    if not d:
        MISSING.append(t['name'] + '.' + n)
        d = '?'
    q = sorted(set(QTAG.findall(c['comment'])), key=lambda x: int(x[2:]))
    if q:
        d += ' [' + ', '.join(q) + ']'
    return d


def col_cons(t, c, fks):
    n, out = c['name'], []
    if n in t['pk']:
        out.append('PK')
    if n in fks:
        out.append('FK \\textrightarrow{} ' + code(fks[n][0]))
    if is_unique_col(t, c) and n not in t['pk']:
        out.append('UNIQUE')
    for k in c['cons']:
        if k.upper().startswith('CHECK'):
            out.append(code(re.sub(r'^CHECK\s*\((.*)\)$', r'\1', k)))
    base = re.sub(r'\[\]$', '', c['type'])
    if base in ENUMS:
        out.append('Giá trị: ' + ', '.join(code(v) for v in ENUMS[base]))
    else:
        ev = enum_values(c['comment'])
        if ev:
            out.append('Giá trị: ' + ', '.join(code(v) for v in ev))
    return '; '.join(out) if out else '–'


def fmt_default(dv):
    if not dv:
        return '–'
    return code(dv.strip("'") if dv.startswith("'") else dv)


# 6.1 danh sách bảng
t61 = []
for k, cname, tabs in CLUSTERS:
    t61.append('\\multicolumn{5}{l}{\\cellcolor{lightnavy}\\bfseries Nhóm %s. %s}' % (k, esc(cname)))
    for tn in tabs:
        t = SQL[tn]
        fks = sorted({f[1] for f in t['fks']})
        note = 'ENT-%02d' % tab2ent[tn]
        if len(t['pk']) > 1:
            note += '; bảng trung gian N--M'
        t61.append(' & '.join([code(tn), '\\textbf{' + esc(TVI[tn][0]) + '}\\par ' + esc(TVI[tn][1]),
                               ', '.join(code(x) for x in t['pk']),
                               ', '.join(code(x) for x in fks) if fks else '–', note]))
w('tb-tables.tex', longtable([L('3.4cm'), L('5.4cm'), L('2.6cm'), L('3.6cm'), L('2.0cm')],
                             ['Tên bảng', 'Mô tả', 'Khóa chính', 'Khóa ngoại tới bảng', 'Ghi chú'], t61,
                             'Danh sách %d bảng của CSDL ABest WMS' % len(SQL), 'tab:tables', zebra=False))

# 6.2 chi tiết thuộc tính
t62 = []
for k, cname, tabs in CLUSTERS:
    t62.append('\\subsection{Nhóm %s: %s}' % (k, esc(cname)))
    for tn in tabs:
        t = SQL[tn]
        fks = fk_map(t)
        rows = []
        for c in t['cols']:
            nm = code(c['name'])
            if c['name'] in t['pk']:
                nm = '\\textbf{' + nm + '}'
            null = 'Không' if (not c['null'] or c['name'] in t['pk']) else 'Có'
            rows.append(' & '.join([nm, code(c['type']), null, fmt_default(c['default']),
                                    esc(col_desc(t, c, fks)), col_cons(t, c, fks)]))
        extra = t['uniq'] + [x for x in t['checks']]
        t62.append('\\needspace{8\\baselineskip}\\noindent{\\sffamily\\bfseries\\color{daunavy}Bảng: %s} '
                   '\\textendash{} %s.\\par' % (code(tn), esc(TVI[tn][0] + ': ' + TVI[tn][1][0].lower() + TVI[tn][1][1:])))
        t62.append(longtable([L('3.3cm'), L('2.5cm'), LC('1.1cm'), L('2.1cm'), L('4.3cm'), L('3.2cm')],
                             ['Tên cột', 'Kiểu dữ liệu', 'Null', 'Default', 'Mô tả', 'Ràng buộc'], rows,
                             'Bảng %s (%s)' % (code(tn), esc(TVI[tn][0])), 'tab:t-' + tn.replace('_', '-'),
                             font='\\scriptsize', tcs=3.5))
        if extra:
            t62.append('{\\footnotesize\\noindent\\textit{Ràng buộc mức bảng:} ' +
                       '; '.join(code(x) for x in extra) + '\\par}\\medskip')
w('tb-columns.tex', '\n'.join(t62) + '\n')
assert not MISSING, 'Thiếu mô tả cột trong data/col_desc.txt: ' + ', '.join(MISSING)

# 6.3 quan hệ: gom theo cặp (bảng cha, bảng con)
REL = collections.OrderedDict()
for tn, t in SQL.items():
    for f in t['fks']:
        REL.setdefault((f[1], tn), []).append(f[0])
JUNCTION = {tn: [f[1] for f in t['fks'] if f[0] in t['pk']] for tn, t in SQL.items()
            if len(t['pk']) > 1 and sum(1 for f in t['fks'] if f[0] in t['pk']) >= 2}


def card(parent, child, cols):
    t = SQL[child]
    if all(is_unique_col(t, next(c for c in t['cols'] if c['name'] == x)) for x in cols):
        return '1 — 1'
    return '1 — N'


rel_rows = []
for k, cname, tabs in CLUSTERS:
    rel_rows.append('\\multicolumn{4}{l}{\\cellcolor{lightnavy}\\bfseries Bảng con thuộc nhóm %s. %s}' % (k, esc(cname)))
    for (p, c), cols in REL.items():
        if TAB_CL[c] != k:
            continue
        note = 'tự tham chiếu' if p == c else ''
        if c in JUNCTION:
            other = [x for x in JUNCTION[c] if x != p]
            note = 'trung gian N--M giữa %s và %s' % (code(p), code(other[0])) if other else note
        rel_rows.append(' & '.join(['{}[%s] %s [%s]' % (code(p), card(p, c, cols), code(c)),
                                    ', '.join(code(x) for x in cols), str(len(cols)), note]))
w('tb-relations.tex', longtable([L('7.4cm'), L('5.0cm'), LC('1.2cm'), L('3.0cm')],
                                ['Quan hệ (bảng cha — bảng con)', 'Cột khóa ngoại ở bảng con', 'Số FK', 'Ghi chú'],
                                rel_rows, 'Các quan hệ khóa ngoại trong CSDL', 'tab:relations',
                                font='\\scriptsize', tcs=3.5, zebra=False))
NM = [(a, b, c) for c, (a, b) in ((c, tuple(v)) for c, v in JUNCTION.items())]

# 6.3 sơ đồ ERD: tọa độ (cm) đặt tay.
#   '~ten'    : bảng ở nhóm khác, vẽ ô viền đứt;  'ten#2': vẽ lặp thêm một ô để tránh đường nối dài.
#   phần tử thứ 4 {'bar': h}: vẽ ô dạng cột dọc cao h cm, các bảng hai bên nối vào bằng đường ngang.
LAYOUT = {
    'A': [('warehouse_configs', 0, 0), ('warehouses', 4.2, 0), ('zones', 8.4, 0), ('locations', 12.6, 0),
          ('users', 4.2, -3.6), ('sso_group_mappings', 0, -7.0), ('roles', 4.2, -7.0),
          ('role_permissions', 8.4, -7.0), ('permissions', 12.6, -7.0),
          ('item_categories', 0, -10.2), ('skus', 4.2, -10.2), ('sku_barcodes', 8.4, -10.2),
          ('suppliers', 0, -13.2), ('customers', 4.2, -13.2), ('reason_codes', 8.4, -13.2),
          ('box_types', 12.6, -10.2), ('vehicles_drivers', 12.6, -13.2), ('label_templates', 12.6, -3.6)],
    'B': [('~suppliers', 0, 0), ('purchase_orders', 4.2, 0), ('po_lines', 8.4, 0), ('~skus', 12.6, 0),
          ('asns', 0, -3.8), ('grns', 4.2, -3.8), ('grn_lines', 8.4, -3.8), ('lots', 12.6, -3.8),
          ('~zones', 0, -7.8), ('~reason_codes', 4.2, -7.8), ('pallets', 8.4, -7.8), ('~suppliers#2', 12.6, -7.8),
          ('~locations', 4.2, -11.8), ('inventory_transactions', 8.4, -11.8), ('~skus#2', 12.6, -11.8),
          ('inventory_balances', 8.4, -16.0), ('~lots#2', 12.6, -16.0)],
    'C': [('~suppliers', 4.2, 3.6),
          ('~customers', 0, 0), ('outbound_orders', 4.2, 0), ('outbound_order_lines', 8.4, 0), ('~skus', 12.6, 0),
          ('return_orders_complaints', 0, -3.8), ('goods_issues', 4.2, -3.8), ('pick_lines', 8.4, -3.8),
          ('~lots', 12.6, -3.8),
          ('~pallets', 0, -7.8), ('packages', 4.2, -7.8), ('pick_sessions', 8.4, -7.8), ('~locations', 12.6, -7.8),
          ('~vehicles_drivers', 0, -11.4), ('~box_types', 4.2, -11.4), ('~reason_codes', 12.6, -11.4)],
    'D': [('cycle_count_sheets', 0, 0), ('cycle_count_lines', 4.2, 0), ('cycle_count_attempts', 8.4, 0),
          ('tasks', 12.6, 0),
          ('~locations', 0, -3.8), ('~skus', 4.2, -3.8), ('~lots', 8.4, -3.8), ('~zones', 12.6, -3.8),
          ('~reason_codes', 0, -7.6), ('stock_adjustments', 4.2, -7.6), ('~pallets', 8.4, -7.6),
          ('~users', 12.6, -7.6),
          ('approval_requests', 0, -11.8), ('approval_histories', 4.2, -11.8), ('approval_delegations', 8.4, -11.8)],
    'E': [('shift_rosters', 0, 0), ('shifts', 6.5, 0), ('shift_handovers', 13, 0),
          ('shift_swap_requests', 0, -3.0), ('overtime_requests', 0, -5.8), ('overtime_participants', 0, -8.6),
          ('user_certifications', 0, -11.4), ('safety_incidents', 0, -14.2),
          ('cross_stage_transfers', 13, -3.0), ('alerts', 13, -5.8), ('notifications', 13, -8.6),
          ('audit_logs', 13, -11.4), ('integration_sync_logs', 13, -14.2),
          ('~users', 6.5, -8.9, {'bar': 13.0}),
          ('~locations', 0, -17.8), ('devices', 6.5, -18.2), ('offline_sync_batches', 11.2, -18.2)],
}
# Cách vẽ riêng cho một số cạnh (nhóm, bảng con, bảng cha): tùy chọn TikZ và điểm neo hai đầu
EDGE = {('A', 'locations', 'warehouses'): dict(opt='bend right=18'),
        ('B', 'inventory_balances', 'pallets'): dict(opt='bend left=32'),
        ('C', 'packages', 'outbound_orders'): dict(a='north east', b='south east', opt='bend right=10'),
        ('C', 'goods_issues', 'vehicles_drivers'): dict(a='south west', b='north east'),
        ('D', 'tasks', 'users'): dict(opt='bend right=25'),
        ('D', 'stock_adjustments', 'users'): dict(opt='bend right=12'),
        ('D', 'approval_requests', 'users'): dict(opt='bend left=6'),
        ('E', 'shift_rosters', 'users'): dict(a='south east', b='north west'),
        ('E', 'shift_handovers', 'users'): dict(a='south west', b='north east'),
        ('E', 'offline_sync_batches', 'users'): dict(a='north', b='south east')}
NOEDGE_TO = {'A': set(), 'B': {'users', 'warehouses'}, 'C': {'users', 'warehouses'},
             'D': {'warehouses'}, 'E': {'warehouses'}}


def erd(k, title):
    nodes = collections.defaultdict(list)       # tên bảng -> [(id, x, y, ghost, bar)]
    s = ['\\begin{figure}[p]\\centering',
         '\\resizebox{\\linewidth}{!}{%',
         '\\begin{tikzpicture}[font=\\scriptsize, every node/.style={inner sep=2pt},'
         'tb/.style={draw=daunavy, line width=0.6pt, fill=white, rounded corners=1.5pt, align=left,'
         ' text width=3.4cm, anchor=center},'
         'gh/.style={draw=gray500, dashed, fill=gray100, rounded corners=1.5pt, align=center, text width=3.0cm},'
         'rel/.style={draw=gray700, line width=0.5pt},'
         'card/.style={font=\\tiny\\bfseries, text=daumaroon, fill=white, inner sep=0.6pt}]']
    for it in LAYOUT[k]:
        raw, x, y = it[:3]
        opts = it[3] if len(it) > 3 else {}
        ghost = raw.startswith('~')
        tn, _, dup = raw.lstrip('~').partition('#')
        nid = 'n' + tn.replace('_', '') + dup
        ghost = ghost or bool(dup)
        nodes[tn].append((nid, x, y, ghost, opts.get('bar')))
        if ghost:
            where = 'vẽ lặp' if TAB_CL[tn] == k else 'nhóm ' + TAB_CL[tn]
            extra = ', minimum height=%.1fcm' % opts['bar'] if opts.get('bar') else ''
            s.append('\\node[gh%s] (%s) at (%.2f,%.2f) {\\textit{%s}\\\\[-1pt]{\\tiny\\color{gray500}%s}};'
                     % (extra, nid, x, y, code(tn), where))
            continue
        t = SQL[tn]
        lines = ['\\textcolor{daumaroon}{PK} ' + code(c) for c in t['pk']]
        for c in fk_map(t):
            if c in t['pk']:
                lines[t['pk'].index(c)] += ' \\textcolor{daunavy}{(FK)}'
            else:
                lines.append('\\textcolor{daunavy}{FK} ' + code(c))
        s.append('\\node[tb] (%s) at (%.2f,%.2f) {{\\footnotesize\\bfseries\\color{daunavy}%s}\\\\[-1pt]'
                 '{\\tiny\\color{gray500}%s}\\\\[1pt]\\tiny %s};'
                 % (nid, x, y, code(tn), esc(TVI[tn][0]), '\\\\[-1.5pt]'.join(lines)))
    s.append('\\begin{pgfonlayer}{background}')
    drawn = set()
    for tn, lst in list(nodes.items()):
        for nid, x, y, ghost, _ in lst:
            if ghost:
                continue
            for f in SQL[tn]['fks']:
                p = f[1]
                if p not in nodes or p in NOEDGE_TO[k] or (tn, p) in drawn:
                    continue
                drawn.add((tn, p))
                cd = card(p, tn, REL[(p, tn)]).split(' — ')
                if p == tn:
                    s.append('\\draw[rel] (%s.east) to[out=0,in=-60,looseness=4] node[card,pos=0.85]{N} '
                             'node[card,pos=0.15]{1} (%s.south east);' % (nid, nid))
                    continue
                pid, px, py, _, bar = min(nodes[p], key=lambda n: (n[1] - x) ** 2 + (n[2] - y) ** 2)
                e = EDGE.get((k, tn, p), {})
                lab = 'node[card,pos=0.12]{%s} node[card,pos=0.88]{%s}' % (cd[1], cd[0])
                if bar and not e and abs(y - py) < bar / 2 - 0.3 and x != px:
                    side, pside = ('east', 'west') if x < px else ('west', 'east')
                    s.append('\\draw[rel] (%s.%s) -- %s (%s.%s -| %s.%s);' % (nid, side, lab, nid, side, pid, pside))
                    continue
                a = nid + ('.' + e['a'] if 'a' in e else '')
                b = pid + ('.' + e['b'] if 'b' in e else '')
                s.append('\\draw[rel] (%s) to[%s] %s (%s);' % (a, e.get('opt', ''), lab, b))
    s.append('\\end{pgfonlayer}')
    s.append('\\end{tikzpicture}}')
    s.append('\\caption{ERD nhóm %s: %s}\\label{fig:erd-%s}' % (k, esc(title), k.lower()))
    s.append('\\end{figure}')
    return '\n'.join(s) + '\n'


w('erd-63.tex', ''.join(erd(k, n) for k, n, _ in CLUSTERS))

# ------------------------------------------------------------------ số liệu cho văn bản
stats = dict(n_mod=len(MODS), n_ph=len(PH), n_cn=sum(len(p['cns']) for p in PH), n_fr=len(FR), n_ent=len(ENT),
             n_tab=len(SQL), n_df=len(readlines('flows.txt')), n_nfr=len(readlines('nfr.txt')),
             n_rule=len(readlines('rules.txt')), n_dag=sum(1 for m in MODS if '†' in m['src']),
             n_col=sum(len(t['cols']) for t in SQL.values()), n_fk=sum(len(t['fks']) for t in SQL.values()),
             n_rel=len(REL), n_enum=len(ENUMS))
w('stats.tex', ''.join('\\newcommand{\\st%s}{%d}\n' % (k.replace('_', ''), v) for k, v in stats.items()))
print(stats)
