"""Nov 1968 layouts: New Haven, Long Island, (TH&B is drawn separately as a strip)."""
import sys
sys.path.insert(0, '/home/claude/v68/vig')
from data import load_trains

COMM = {'10', '11', '13', '15', '16', '17'}
def _tabs(t): return {n for n, _ in t['tables']}
def nh_kind(t):
    tb = _tabs(t); a, b = t['stops'][0]['name'], t['stops'][-1]['name']
    ends = {a, b}
    if not t['no']: return None
    if tb <= COMM: return None
    if tb <= {'14', '15', '16'} : return None              # Boston-Providence/Stoughton locals
    if tb <= {'12'} or ends & {'Danbury', 'Pittsfield'}: return 'dan'
    if '18' in tb and ends & {'Waterbury'}: return 'wat'
    if tb == {'6'}: return 'wor'
    if ends == {'New York (Pennsylvania Station)', 'Boston (South Station)'}: return 'hg'
    if ends == {'New York (Grand Central Terminal)', 'Boston (South Station)'}: return 'shore'
    if 'Springfield Union Station' in ends and ends & {'New York (Grand Central Terminal)', 'New York (Pennsylvania Station)'}: return 'spr'
    if ends == {'New Haven', 'Springfield Union Station'}: return 'nhs'
    if ends & {'New London', 'Providence'} or ends == {'New London', 'Boston (South Station)'}: return 'nhnl'
    return 'main'

T = load_trains()
_k = {}
for t in T.values():
    if t['rr'] == 'NH' and t['stops']:
        k = nh_kind(t)
        if k: _k.setdefault(k, []).append(t['id'])

ORDER = ['NH']
CFG = {}
CFG['NH'] = dict(
    rr='NH', slug='nh', tab='New Haven', title='New Haven Railroad passenger service, November 1968',
    subtitle='The New York, New Haven and Hartford Railroad · Official Guide of the Railways, November 1968 · its last Guide before joining Penn Central (Jan 1, 1969)',
    size=(2340, 1280), unit=30, tag_demo='#C5432D', exclude=lambda t: nh_kind(t) is None,
    services=[
        dict(key='shore', trains=_k.get('shore', []), color='#E2581F', label='Shore Line: Grand Central–Boston'),
        dict(key='hg', trains=_k.get('hg', []), color='#1D1D1B', label='Hell Gate Bridge route: Penn Station–Boston (through cars from Washington)'),
        dict(key='spr', trains=_k.get('spr', []), color='#0B6E4F', label='New York–Hartford–Springfield'),
        dict(key='nhs', trains=_k.get('nhs', []), color='#6FB58F', label='New Haven–Springfield'),
        dict(key='main', trains=_k.get('main', []), color='#8A8A8A', label='New York–New Haven'),
        dict(key='nhnl', trains=_k.get('nhnl', []), color='#F2A65A', label='Shore Line locals (New Haven–New London–Providence–Boston)'),
        dict(key='wor', trains=_k.get('wor', []), color='#8B5A2B', label='Worcester–New London'),
        dict(key='dan', trains=_k.get('dan', []), color='#2C6FB7', label='Danbury–Pittsfield (Berkshire line)'),
        dict(key='wat', trains=_k.get('wat', []), color='#7A4FA3', label='Bridgeport–Waterbury'),
    ],
    nodes={'New York (Grand Central Terminal)': (9, 30), 'New York (Pennsylvania Station)': (9, 35), 'Stamford': (20, 30),
           'Norwalk and South Norwalk': (25, 30), 'Bridgeport': (32, 30), 'New Haven': (40, 30), 'New London': (54, 30),
           'Boston (South Station)': (69, 15), 'Springfield Union Station': (40, 12), 'Worcester': (54, 15),
           'Pittsfield': (28, 7), 'Danbury': (28, 21), 'Waterbury': (35, 22)},
    via={'New York|Stamford': [(12, 35), (20, 35)], 'New York|Stamford|New York-125th Street': [(14, 30)],
         'Danbury|Norwalk and South Norwalk': [(28, 27)], 'Waterbury|Bridgeport': [(35, 27)]},
    major=['New York (Grand Central Terminal)', 'New York (Pennsylvania Station)', 'Boston (South Station)', 'New Haven', 'Springfield Union Station',
           'Providence', 'Stamford', 'Bridgeport', 'New London', 'Hartford', 'Worcester', 'Danbury', 'Pittsfield', 'Waterbury', 'Norwalk and South Norwalk'],
    svc_place={'New York (Grand Central Terminal)': dict(dx=-16, dy=-60, anchor='end', up=True),
               'New York (Pennsylvania Station)': dict(dx=16, dy=30),
               'Boston (South Station)': dict(dx=-16, dy=-40, anchor='end', up=True),
               'Springfield Union Station': dict(dx=16, dy=22),
               'New Haven': dict(dx=14, dy=120),
               'New London': dict(dx=16, dy=40), 'Worcester': dict(dx=16, dy=22),
               'Pittsfield': dict(dx=100, dy=4), 'Danbury': 'none', 'Bridgeport': 'none', 'Waterbury': dict(dx=16, dy=22)},
    stubs={'New York (Pennsylvania Station)': dict(ang=-90, len=30, anchor='start', dx=-60, dy=60,
           entries=[('hg', '170–177: through to and from Washington on Penn Central'),
                    ('hg', '187: Saturday sleeping car on Penn Central 111 beyond New York')])},
    side={'Stamford': 'b', 'Norwalk and South Norwalk': 't', 'Bridgeport': 't', 'New Haven': 't', 'New London': 'r',
          'New York (Grand Central Terminal)': 'l', 'New York (Pennsylvania Station)': 'l', 'Boston (South Station)': 'r'},
    chain_side={'Worcester|New London': 'l', 'Stamford|Norwalk and South Norwalk': 'se', 'Norwalk and South Norwalk|Bridgeport': 'se',
                'Bridgeport|New Haven': 'se', 'New Haven|New London': 'se'}, order={},
    label_dxdy={'Stamford': (-46, 0), 'Norwalk and South Norwalk': (-34, 0), 'Bridgeport': (-30, 0), 'New Haven': (-52, 0)},
    rename={'New York (Grand Central Terminal)': 'Grand Central', 'New York (Pennsylvania Station)': 'Penn Station', 'New York-125th Street': '125th Street',
            'Boston (South Station)': 'Boston South Station', 'Springfield Union Station': 'Springfield', 'Norwalk and South Norwalk': 'South Norwalk'},
    legend_at=(60, 170), title_at=(30, 48),
    notes=['Commuter tables left out: Additional trains New York–Stamford (10), New Canaan (11), Boston locals to Franklin, Readville,',
           'Stoughton, Needham and Providence (13–17). New Canaan, Danbury and Waterbury branch trains that run only on the branch are kept.'],
)

def li_kind(t):
    if not t['no']: return None
    if t['no'] in ('5', '16'): return 'cb'
    a, b = t['stops'][0]['name'], t['stops'][-1]['name']
    if 'Greenport' in (a, b): return 'grn'
    return 'mtk'

CFG['LIRR'] = dict(
    rr='LIRR', slug='lirr', tab='Long Island', title='Long Island Rail Road: Montauk and Greenport trains, November 1968',
    subtitle='The Long Island Rail Road (Metropolitan Transportation Authority) · Official Guide of the Railways, November 1968 · Tables 2 and 3 (August 1968)',
    size=(1620, 720), unit=30, tag_demo='#C5432D', exclude=lambda t: li_kind(t) is None,
    services=[
        dict(key='cb', trains=['LIRR 5', 'LIRR 16'], color='#1D3F6E', label='The Cannon Ball 16/5 · Mon–Fri · parlor car'),
        dict(key='mtk', trains=[t['id'] for t in T.values() if t['rr'] == 'LIRR' and t['stops'] and li_kind(t) == 'mtk'], color='#3D6A8F',
             label='Montauk trains 4/9 (Mon–Fri) and weekend 4003–4016'),
        dict(key='grn', trains=[t['id'] for t in T.values() if t['rr'] == 'LIRR' and t['stops'] and li_kind(t) == 'grn'], color='#7FA7C9',
             label='Greenport trains 204/211 (Mon–Fri) and weekend 4204–4213'),
    ],
    nodes={'Jamaica': (16, 13), 'Westhampton': (24, 17), 'Montauk': (46, 17), 'Riverhead': (24, 8), 'Greenport': (40, 8)},
    via={}, order={'Jamaica|Westhampton': ['cb', 'mtk']},
    major=['Jamaica', 'Montauk', 'Greenport', 'Riverhead', 'Southampton', 'East Hampton', 'Westhampton'],
    svc_place={'Jamaica': dict(dx=-90, dy=-24, anchor='end'), 'Montauk': dict(dx=-10, dy=28, anchor='end'),
               'Greenport': dict(dx=10, dy=28, anchor='end')},
    stubs={}, side={'Jamaica': 'l', 'Montauk': 'r', 'Greenport': 'r'}, chain_side={}, rename={},
    texts=[(2, 15.2, 'All trains: change at Jamaica for Penn Station (Manhattan)', {'italic': True, 'anchor': 'start'}),
           (2, 15.7, 'and Flatbush Avenue (Brooklyn); the connecting trains are printed', {'italic': True, 'anchor': 'start'}),
           (2, 16.2, 'in each column, about 25 minutes from Jamaica.', {'italic': True, 'anchor': 'start'})],
    legend_at=(60, 520), title_at=(30, 48),
    notes=['Only the Guide\u2019s two LIRR timetables are drawn; the commuter network is listed in Table 1 (stations and frequency only).',
           'Weekend trains are numbered in the 4000s; Montauk trains run nonstop between Jamaica and Westhampton.'],
)
ORDER = ['NH', 'LIRR']
