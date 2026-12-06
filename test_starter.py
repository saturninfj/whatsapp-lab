import contextlib
from datetime import date
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import bootstrap
import mulai

ROOT = Path(__file__).resolve().parent


class StarterTests(unittest.TestCase):
    def setUp(self):
        # Fixture tetap supaya tes tidak bergantung pada harga/tanggal yang diedit peserta.
        self.business = {'business': 'Dapur Rani (fiktif)', 'package': 'Hemat',
                         'price_per_portion': 30000, 'minimum_portions': 10,
                         'contents': 'nasi, ayam, sayur, air mineral',
                         'valid_from': '2026-12-01', 'valid_until': '2026-12-31'}

    def exercise(self, **kwargs):
        return mulai.Exercise(self.business, today=date(2026, 12, 6), **kwargs)

    def test_revise_same_draft_and_human_silence(self):
        ex = self.exercise()
        self.assertIn('Rp600.000', ex.say('Mau 20 porsi Hemat'))
        first = ex.state['current']
        self.assertIn('Rp750.000', ex.say('Ubah jadi 25 porsi'))
        self.assertEqual(first, ex.state['current'])
        self.assertEqual(1, len(ex.state['cases']))
        self.assertIn('25 porsi', ex.view())
        self.assertNotIn('BUTUH_ADMIN', ex.view())
        ex.say('ADMIN')
        self.assertIn('diam', ex.say('harga'))
        self.assertEqual('HUMAN', ex.case['control'])

    def test_stop_persists_and_new_exercise_preserves_previous(self):
        ex = self.exercise()
        ex.say('Tolong jangan hubungi saya lagi')
        restored = self.exercise(state=json.loads(json.dumps(ex.state)))
        self.assertIn('permintaan berhenti', restored.say('harga'))
        old = restored.state['current']
        restored.say('/baru')
        self.assertEqual('STOP', restored.state['cases'][old]['control'])
        self.assertNotEqual(old, restored.state['current'])
        self.assertIn('Rp30.000', restored.say('harga'))

    def test_expired_catalog_defers_before_answer(self):
        ex = mulai.Exercise(self.business, today=date(2027, 1, 1))
        self.assertIn('perlu diperiksa', ex.say('Mau 20 porsi Hemat'))
        self.assertEqual('HUMAN', ex.case['control'])
        self.assertEqual({}, ex.case['draft'])

    def test_changed_price_drives_answer(self):
        self.business['price_per_portion'] = 45000
        ex = self.exercise()
        self.assertIn('Rp900.000', ex.say('20 porsi'))

    def test_bad_catalog_and_quantity_cannot_confirm_order(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'bad.json'
            b = dict(self.business, price_per_portion=True)
            path.write_text(json.dumps(b))
            with self.assertRaises(ValueError):
                mulai.catalog_load(path)
        ex = self.exercise()
        ex.say('2 porsi')
        self.assertEqual({}, ex.case['draft'])
        ex.say('bayar saja sekarang')
        self.assertEqual('HUMAN', ex.case['control'])

    def test_entrypoints_no_network(self):
        with patch('socket.socket', side_effect=AssertionError('network forbidden')):
            for args in (['--demo'], ['--cek']):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(0, mulai.main(args))

    def test_interactive_stop_is_saved(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'bisnis.json').write_text(json.dumps(self.business))
            with patch.object(mulai, 'ROOT', root), patch('builtins.input', side_effect=['STOP', '/keluar']), contextlib.redirect_stdout(io.StringIO()), patch('socket.socket', side_effect=AssertionError('network forbidden')):
                self.assertEqual(0, mulai.main([]))
            state = json.loads((root / '.latihan/state.json').read_text())
            self.assertEqual('STOP', state['cases'][state['current']]['control'])

    def test_setup_wizard_and_invalid_input_preserve_file(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'bisnis.json'
            path.write_text(json.dumps(self.business))
            with patch('builtins.input', side_effect=['Usaha Lo', 'Makan Siang', '45000', '5', 'nasi dan lauk']), contextlib.redirect_stdout(io.StringIO()):
                mulai.setup(path)
            saved = mulai.catalog_load(path)
            self.assertEqual('Usaha Lo', saved['business'])
            self.assertEqual(45000, saved['price_per_portion'])
            before = path.read_bytes()
            with patch('builtins.input', side_effect=['', '', 'bukan angka']), contextlib.redirect_stdout(io.StringIO()):
                with self.assertRaises(ValueError):
                    mulai.setup(path)
            self.assertEqual(before, path.read_bytes())

    def test_bootstrap_spaces_idempotent_preserves_catalog(self):
        files = bootstrap.local_files(ROOT)
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / 'folder latihan dengan spasi'
            with contextlib.redirect_stdout(io.StringIO()):
                bootstrap.install(files, target, 'fixture')
            changed = dict(self.business, business='Usaha sendiri')
            (target / 'bisnis.json').write_text(json.dumps(changed))
            with contextlib.redirect_stdout(io.StringIO()):
                bootstrap.install(files, target, 'fixture')
            self.assertEqual(changed, json.loads((target / 'bisnis.json').read_text()))
            self.assertTrue((target / 'mulai.py').exists())

    def test_bootstrap_refuses_foreign_folder_edited_program_and_symlink(self):
        files = bootstrap.local_files(ROOT)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            existing = root / 'existing'
            existing.mkdir()
            (existing / 'important').write_text('keep')
            with self.assertRaises(ValueError):
                bootstrap.install(files, existing, 'fixture')
            self.assertEqual('keep', (existing / 'important').read_text())
            target = root / 'owned'
            with contextlib.redirect_stdout(io.StringIO()):
                bootstrap.install(files, target, 'fixture')
            (target / 'mulai.py').write_text('my edit')
            with self.assertRaises(ValueError):
                bootstrap.install(files, target, 'fixture')
            self.assertEqual('my edit', (target / 'mulai.py').read_text())
            symlink = root / 'link'
            symlink.symlink_to(existing, target_is_directory=True)
            with self.assertRaises(ValueError):
                bootstrap.install(files, symlink, 'fixture')

    def test_revision_requires_immutable_commit(self):
        for revision in ('main', 'latest', 'a' * 39, 'a' * 41):
            with self.assertRaises(ValueError):
                bootstrap.remote_files('saturninfj/whatsapp-lab', revision)


if __name__ == '__main__':
    unittest.main()
