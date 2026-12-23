"""No live network, long benchmarks or external browser required."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    import health
    import health_graphics
finally:
    sys.path.pop(0)


class HealthTests(unittest.TestCase):
    def test_idle_requires_signal_coverage(self):
        summary = health._idle_summary([9]*60, [0]*60, 60)
        self.assertIs(summary['quiet'], True)
        self.assertFalse(health._idle_summary([9]*52, [0]*60, 60)['quiet'])
        self.assertFalse(health._idle_summary([0]*60, [], 60)['quiet'])
        self.assertFalse(health._idle_summary([], [], 60)['quiet'])
        self.assertFalse(health._idle_summary([8]*56+[21]*4, [0]*60, 60)['quiet'])
        self.assertFalse(health._idle_summary([8]*60, [21]*12+[2]*48, 60)['quiet'])
        self.assertTrue(health._idle_summary([8]*57+[21]*3, [21]*11+[2]*49, 60)['quiet'])

    def test_preflight_and_interrupt(self):
        disk = Mock()
        disk.read.side_effect = ({'read':0,'write':0}, {'read':0,'write':0})
        cb = Mock()
        with patch.object(health, '_Disk', return_value=disk), \
             patch.object(health, '_ticks', side_effect=[(100,10),(200,105)]), \
             patch.object(health.time, 'sleep'), \
             patch.object(health.time, 'monotonic', side_effect=[0,0,0,1]):
            summary = health.preflight(1, cb)
            self.assertEqual(summary['cpu_median'], 5.0)
            self.assertTrue(summary['quiet'])
            disk.close.assert_called_once()
            self.assertEqual(cb.call_args.args[0], 1.0)
        disk = Mock()
        with patch.object(health, '_Disk', return_value=disk), \
             patch.object(health, '_ticks', return_value=None):
            with self.assertRaises(RuntimeError):
                health.preflight(10, Mock(side_effect=RuntimeError('stop')))
            disk.close.assert_called_once()

    def test_invalid_windows(self):
        for seconds in (0, -1, 301, 10.5):
            with self.assertRaises(ValueError):
                health.preflight(seconds)

    def test_mac_disk_deltas(self):
        raw = '''"Statistics"={"Operations (Read)"=6,"Operations (Write)"=4,
               "Bytes (Read)"=1048576,"Bytes (Write)"=3145728,
               "Total Time (Read)"=8000000,"Total Time (Write)"=12000000}'''
        item = health._mac_disk(raw*2)
        self.assertEqual(item['read'], 2097152)
        sample = health._io_diff({k:0 for k in item}, item, 2)
        self.assertEqual(sample['io_mib_s'],4)
        self.assertEqual(sample['disk_ms'],2)
        self.assertEqual(health._mac_disk(''),{})
        self.assertEqual(health._io_diff(item, {'write':0}, 1),{})
        self.assertEqual(health._io_diff(item, item, 0),{})

    def test_paging_and_invalid_ticks(self):
        self.assertAlmostEqual(health._io_diff({'page_out':2},{'page_out':13},2)['page_out_pages_s'],5.5)
        self.assertIsNone(health._busy(None,None))
        self.assertIsNone(health._busy((100,50),(100,50)))
        self.assertIsNone(health._busy((100,50),(150,170)))
        self.assertEqual(health._busy((100,50),(120,55)),75)

    def test_linux_samples(self):
        sample = {'/proc/meminfo':'MemTotal: 16777216 kB\nMemAvailable: 1048576 kB',
                  '/proc/vmstat':'pswpin 100\npswpout 800'}
        with patch.object(health, 'OS','Linux'), patch.object(health, '_text', side_effect=sample.get):
            self.assertEqual(health._memory(),dict(ram_gib=16,available_gib=1,swap_in=100,swap_out=800))

    def test_empty_and_escaped_render(self):
        html = health.render({}, {})
        self.assertIn('预检数据不足',html)
        self.assertIn('未测', html)
        self.assertNotIn('https://', html)
        self.assertNotIn('http://', html)
        self.assertNotIn('fetch(',html)
        self.assertNotIn('localStorage',html)
        bogus = 'driver</b><script>alert(1)</script>'
        html = health.render({'seconds':1}, {'device':{'gpu':bogus},'samples':[{'cpu_pct':10},{'cpu_pct':40}]})
        self.assertNotIn(bogus,html)
        self.assertIn('&lt;script&gt;',html)
        self.assertIn('<polyline', html)
        self.assertEqual(html.count('<script>'),1)

    def test_minimal_monitor(self):
        monitor = health.Monitor()
        def gpu():
            monitor._end.set()
            return {'gpu':'Lab','gpu_pct':40}
        with patch.object(health, '_Disk', return_value=Mock(read=lambda:{})), \
             patch.object(health,'_memory',return_value={'ram_gib':32}), \
             patch.object(health,'_gpu',side_effect=gpu), \
             patch.object(health,'_linux_cpu',return_value={}):
            monitor.start()
            monitor._worker.join(timeout=1)
            data = monitor.stop()
            self.assertEqual(data['device']['gpu'],'Lab')
            self.assertEqual(data['stats']['ram_gib']['median'],32)
            self.assertEqual(data['stats']['gpu_pct']['max'],40)
            self.assertNotIn('cpu_c',data['stats'])
            self.assertFalse(data['incomplete'])
            json.dumps(data,allow_nan=False)

    def test_long_timeline_retains_exact_statistics(self):
        monitor = health.Monitor()
        for i in range(9000):
            monitor._record({'elapsed_s':i, 'available_gib':1 if i==8191 else 12})
        data = monitor.stop()
        self.assertEqual(data['sample_count'], 9000)
        self.assertLessEqual(len(data['samples']),2048)
        self.assertEqual(data['sample_stride'],8)
        self.assertEqual(data['stats']['available_gib']['min'],1)
        self.assertEqual(data['stats']['elapsed_s']['median'],4499.5)
        self.assertEqual([r['elapsed_s'] for r in data['samples']],list(range(0,9000,8)))

    def test_hardware_probe_failures_are_optional(self):
        for cause in (OSError('unsupported'), RuntimeError('denied'), ValueError('broken data')):
            self.assertEqual(health._peek(Mock(side_effect=cause)),{})
        with patch.object(health,'OS','Darwin'), patch.object(health,'_command',return_value=''):
            self.assertEqual(health._gpu(),{})
            self.assertEqual(health._Disk().read(),{})

    @unittest.skipUnless(shutil.which('node'), 'Node.js is optional for the preview logic test')
    def test_preview_metrics_and_geometry(self):
        src = health_graphics.PREVIEW.split('<script>')[1].split('</script>')[0]
        # These routines can be checked without attaching to a browser or a GPU.
        lib = src[src.index("const scene="):src.index("const vertex=")]
        lib += src[src.index('function summarize('):src.index('function finish(')]
        check = """
        const assert=require('node:assert/strict');
        const meshes=island();
        assert.equal(meshes.length,4);
        for(const vertices of meshes){
           assert.equal(vertices.length%27,0);
           assert(vertices.length>0 && vertices.every(Number.isFinite));
        }
        const record={scene,width,height,seconds:15,ready_ms:100,frames_ms:[Array(750).fill(20)]};
        const m=summarize(record);
        assert.equal(m.fps,50);
        assert.equal(m.mid,20);
        assert.equal(m.slow,20);
        assert.equal(m.stalls,0);
        assert.throws(()=>summarize({...record,width:960}));
        assert.throws(()=>summarize({...record,ready_ms:0}));
        assert.throws(()=>summarize({...record,frames_ms:[[0,0,0]]}));
        assert.throws(()=>summarize({...record,frames_ms:[[1,2,3]]}));
        assert.throws(()=>summarize({...record,seconds:120}));
        const long=Array.from([20,40,50],x=>Array(120000/x).fill(x));
        const multi=summarize({...record,seconds:120,frames_ms:long});
        assert.equal(multi.mid,40);
        assert.equal(multi.fps,25);
        """
        for args,text in [(['--check','-'],src),(['-'],lib+check)]:
            subprocess.run([shutil.which('node')]+args,input=text.encode('utf8'),check=True,
                           stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15)


if __name__ == '__main__':
    unittest.main()
