"""Offline acceptance fixtures only. Never include known-good answers in model inputs."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import challenges
finally:
    sys.path.pop(0)


def patch(**fields):
    return json.dumps(fields, separators=(',', ':'))


_start = 'min(total,max(0,skip))'
_end = f'{_start}+min(100,max(1,take))'
_valid = '0 <= stock+delta <= 500'
_new = 'cents>=0 and not seen & (1 << oid)'
_net = '((amount*rate+50)//100)'
_ticks = 'min(30,3*tokens+rem+dt)'
_more = 'seq>top or (seq>top-8 and not mask & (1 << (top-seq)))'
_size = '(1 if width<600 else 2 if width<1000 else 4)'
_changed = '((selected ^ visible if selected & visible == visible else selected | visible) if toggle else selected)'
_y = 'max(0,min(offset,total*24-height))'
_action = 'not (paused ^ toggle)'
_hit = '(hp>0 and damage>0 and shield<=dt)'
_fire = '(key and not held and cool<=dt and ammo>0)'
_move = '(op==0 and not paused)'
_saved = '(op==3 and slot>=0)'
_unfold = '((x if direction==1 else 200-x)+dist)'

# These represent one of many correct implementations, never text-matching targets.
SOLUTIONS = {
    'code-01': patch(start=_start, stop=f'min(total,{_end})', more=f'{_end}<total'),
    'code-02': patch(stock=f'stock+delta if {_valid} else stock', refused=f'refused+(not {_valid})'),
    'code-03': patch(seen='seen if cents<0 else seen | (1<<oid)', orders=f'orders+({_new})',
                     gross=f'gross+cents if {_new} else gross'),
    'code-04': patch(failures='failures if wait>dt else 0 if ok else min(5,failures+1)',
                     wait='wait-dt if wait>dt else 0 if ok else 1<<min(4,failures)'),
    'code-05': patch(rows='rows+(byte==13 or (byte==10 and not cr) or (byte==-1 and dirty))',
                     cr='byte==13', dirty='byte>=0 and byte!=13 and byte!=10'),
    'code-06': patch(net=_net, used=f'min(points,{_net}//5)',
                     pay=f'{_net}-min(points,{_net}//5)+600*({_net}<5000)'),
    'code-07': patch(tokens=f'{_ticks}//3-(cost if {_ticks}>=cost*3 else 0)',
                     rem=f'{_ticks}%3', denied=f'denied+({_ticks}<3*cost)'),
    'code-08': patch(top='max(top,seq)',
                     mask='((mask<<min(8,seq-top))&255)|1 if seq>top else mask|(1<<(top-seq)) if seq>top-8 else mask',
                     accepted=f'accepted+({_more})'),
    'web-01': patch(cols=_size, card=f'(width+16)//{_size}-16'),
    'web-02': patch(index='(min(size-1,max(index,0))+step)%size if size else -1'),
    'web-03': patch(pages='max(1,(total+9)//10)',
                    page='max(1,min((total+9)//10,page if op==0 else 1 if op==1 else target))'),
    'web-04': patch(latest='rid if op==0 else latest', busy='1 if op==0 else 0 if rid==latest else busy',
                    result='value if busy and rid==latest and op==1 else result'),
    'web-05': patch(selected=_changed, checked=f'visible!=0 and ({_changed} & visible)==visible',
                    partial=f'0<({_changed} & visible)<visible'),
    'web-06': patch(y=_y, first=f'max(0,{_y}//24-2)', stop=f'min(total,({_y}+height+23)//24+2)'),
    'web-07': patch(focus='dst if op==0 or src==focus else src if op==2 and dst==focus else focus if op==2 else '
                          'focus-(src<focus<=dst)+(dst<=focus<src)'),
    'web-08': patch(focus='target if op==0 or (op==1 and depth<4) else history&15 if op==2 and depth else focus',
                    depth='depth+(op==1 and depth<4)-(op==2 and depth>0)',
                    history='history*16+focus if op==1 and depth<4 else history//16 if op==2 else history'),
    'game-01': patch(score='0 if reset else max(0,score+points)', best='best if reset else max(best,score+points)'),
    'game-02': patch(x='max(0,min(608,x+dx))', y='max(0,min(312,y+dy))'),
    'game-03': patch(paused='paused^toggle', left=f'max(0,left-dt) if {_action} else left',
                     x=f'x+speed*min(dt,left) if {_action} else x'),
    'game-04': patch(end='min(x+dx,wall-8) if x<wall else max(x+dx,wall+4)',
                     blocked='x<wall and x+dx>wall-8 or x>wall and x+dx<wall+4'),
    'game-05': patch(hp=f'100 if revive else max(0,hp-damage) if {_hit} else hp',
                     shield=f'3 if revive or ({_hit} and hp>damage) else max(0,shield-dt)'),
    'game-06': patch(ammo=f'6 if reload else ammo-{_fire}',
                     cool=f'5 if not reload and {_fire} else max(0,cool-dt)', held='key'),
    'game-07': patch(x=f'min(255,max(0,x+delta)) if {_move} else slot//2 if {_saved} else 0 if op==4 else x',
                     paused=f'1-paused if op==1 else slot%2 if {_saved} else 0 if op==4 else paused',
                     slot='2*x+paused if op==2 else -1 if op==5 else slot',
                     record=f'max(record,min(255,x+delta)) if {_move} else record'),
    'game-08': patch(x=f'100-abs({_unfold}%200-100)', direction=f'1 if {_unfold}%200<100 else -1',
                     hits='hits+((x if direction==1 else 100-x)+dist)//100'),
}


class ChallengeTests(unittest.TestCase):
    def test_public_contract(self):
        items = challenges.catalog()
        self.assertEqual(len(items), 24)
        self.assertEqual(list(SOLUTIONS), [x['id'] for x in items])
        for k in ('code', 'web', 'game'):
            self.assertEqual([x['difficulty'] for x in items if x['category'] == k],
                             ['easy']*2 + ['medium']*4 + ['hard']*2)
        items[0]["title"] = "modified"
        self.assertNotEqual(items, challenges.catalog())
        self.assertEqual(challenges.catalog(), json.loads(json.dumps(challenges.catalog())))

    def test_each_case_has_good_and_broken_patch(self):
        for task_id, row in challenges.CASES.items():
            with self.subTest(task_id=task_id):
                result = challenges.grade(task_id, SOLUTIONS[task_id])
                self.assertTrue(result['passed'], result)
                self.assertGreater(result['total'], 100)
                self.assertEqual(result['checks'], result['total'])
                wrong = challenges.grade(task_id, json.dumps(dict(zip(row.fields, row.old, strict=True))))
                self.assertFalse(wrong['passed'])
                self.assertLess(wrong['checks'], wrong['total'])
                self.assertIn('状态更新', wrong['reason'])

    def test_reject_sample_only_patch(self):
        # Both public transitions satisfy this faulty formula. It never clamps negative x.
        result = challenges.grade('game-02', patch(x='min(608,x+dx)', y='max(0,min(312,y+dy))'))
        self.assertFalse(result['passed'])
        self.assertLess(result['checks'], result['total'])

    def test_format_and_bounds(self):
        for answer in [None, 1, {}, [], '[]', '{}', '"""', 'null', '7', 'NaN', 'true',
                       '{"index":1}', '{"index":"0","index":"0"}', '{"index":"0","extra":"0"}',
                       '['*1500 + ']'*1500, ' '*5000, 'prefix'+SOLUTIONS['web-02']]:
            with self.subTest(answer=str(answer)[:35]):
                result = challenges.grade('web-02', answer)
                self.assertFalse(result['passed'])
                self.assertEqual(result['checks'], 0)
        self.assertFalse(challenges.grade('unknown', '{}')['passed'])
        self.assertTrue(challenges.grade('web-02', '```json\n'+SOLUTIONS['web-02']+'\n```')['passed'])

    def test_reject_unsupported_syntax_even_in_unused_branches(self):
        for text in ['open(size)', 'round(size)', 'a.b', 'x[0]', 'abs(size,1)', 'min(size)',
                     'pow(2,2)', '2**20', 'globals()', 'abs(index=0)', '0x04', '1.2', '1/2',
                     'var', 'step<<100', 'size//0', 'size+1000000000000', '1000000000001',
                     '-'*42+'5', '1+'*260+'0', '9 if 1 else open(size)', 'size\n#']:
            with self.subTest(text=text[:32]):
                result = challenges.grade('web-02', patch(index=text))
                self.assertFalse(result['passed'])
                self.assertNotIn('状态更新', result['reason'])

    def test_isolated_parallel_judging(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda k: challenges.grade(k, SOLUTIONS[k]), SOLUTIONS))
        self.assertTrue(all(row['passed'] for row in results))


if __name__ == '__main__':
    unittest.main()
