import importlib.util, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
S=Path(__file__).resolve().parents[1]/'scripts'/'public_inventory.py'
spec=importlib.util.spec_from_file_location('public_inventory',S); m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class InventoryTests(unittest.TestCase):
    def test_public_identifiers_only(self):
        self.assertEqual(m.ident('https://doi.org/10.9999/demo'),('doi','10.9999/demo'))
        self.assertEqual(m.ident('pmc123'),('pmcid','PMC123'))
        for bad in ['file:///private/test.xlsx','/local/data','PMC12/../secret','10.9999/a\" OR X']:
            with self.assertRaises(ValueError):m.ident(bad)
    def test_exact_identity(self):
        fixture={'hitCount':2,'resultList':{'result':[{'doi':'10.9999/other'},{'doi':'10.9999/demo','pmcid':'PMC123'}]}}
        with patch.object(m,'get_json',return_value=fixture): self.assertEqual(m.epmc_resolve('doi','10.9999/demo')['pmcid'],'PMC123')
        with patch.object(m,'get_json',return_value={'hitCount':0,'resultList':{'result':[]}}):self.assertEqual(m.epmc_resolve('doi','10.9999/demo')['status'],'unresolved_or_ambiguous')
    def test_list_versions_and_pagination(self):
        page1=b'<ListBucketResult><IsTruncated>true</IsTruncated><NextContinuationToken>token</NextContinuationToken><Contents><Key>PMC123.1/sample.xlsx</Key><Size>999</Size><ETag>example</ETag></Contents></ListBucketResult>'
        page2=b'<ListBucketResult><IsTruncated>false</IsTruncated><Contents><Key>PMC123.2/sample.xlsx</Key><Size>1000</Size></Contents><Contents><Key>PMC123.2/PMC123.2.txt</Key><Size>2</Size></Contents></ListBucketResult>'
        with patch.object(m,'request',side_effect=[page1,page2]):
            r=m.pmc_objects('PMC123');self.assertEqual(r['pages'],2);self.assertEqual(len(r['files']),3);self.assertEqual([f['kind'] for f in r['files']],['candidate_table_or_matrix','candidate_table_or_matrix','article']);self.assertEqual(r['files'][1]['version'],'PMC123.2')
    def test_biostudies_public_and_count(self):
        data={'accno':'S-EPMC123','section':{'files':[{'type':'file','path':'sample.csv','size':10}]}}
        info={'isPublic':True,'files':1,'httpLink':'https://ftp.ebi.ac.uk/pub/databases/biostudies/S-EPMC/123/S-EPMC123','modified':1234}
        with patch.object(m,'get_json',side_effect=[data,info]):
            r=m.bio_files('PMC123');self.assertEqual(r['status'],'listed'); self.assertEqual(r['files'][0]['url'],info['httpLink']+'/Files/sample.csv')
        with patch.object(m,'get_json',side_effect=[data,dict(info,isPublic=False)]):self.assertEqual(m.bio_files('PMC123')['status'],'unverified_or_nonpublic')
        with patch.object(m,'get_json',side_effect=[data,dict(info,files=2)]):self.assertEqual(m.bio_files('PMC123')['status'],'partial_or_unverified_count')
    def test_path_traversal_and_archives(self):
        self.assertFalse(m.safe_path('../bad.csv'));self.assertFalse(m.safe_path('/absolute.csv'));self.assertFalse(m.safe_path('a\\b.csv'));self.assertTrue(m.safe_path('folder/a.csv'));self.assertEqual(m.classify('data.csv.gz'),'archive_uninspected')
    def test_unresolved_does_not_access_sources(self):
        with patch.object(m,'epmc_resolve',return_value={'status':'unresolved_or_ambiguous'}),patch.object(m,'pmc_objects') as s,patch.object(m,'bio_files') as b:
            r=m.inventory('doi','10.9999/demo'); self.assertEqual(r['status'],'unresolved');s.assert_not_called();b.assert_not_called()
    def test_no_overwrite_or_fetch(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'inventory.json';f.write_text('keep')
            with patch.object(sys,'argv',['public_inventory.py','PMC123','--out',str(f)]),patch.object(m,'inventory') as call:
                with self.assertRaises(SystemExit) as err:m.main()
                self.assertEqual(err.exception.code,2);call.assert_not_called();self.assertEqual(f.read_text(),'keep')

if __name__=='__main__':unittest.main()
