from app.services.migration import migrate_asa

def test_asa_subset_to_panos_candidate():
    cfg='''object network WEB\n host 10.1.1.10\naccess-list OUT extended permit tcp any WEB eq 443\n'''
    result=migrate_asa(cfg)
    assert result['summary']['network_objects']==1
    assert result['summary']['acl_rules']==1
    assert '<config>' in result['panos_candidate_xml']
    assert result['production_ready'] is False

def test_unsupported_is_reported():
    result=migrate_asa('crypto ikev2 enable outside\n')
    assert result['summary']['unsupported_lines']==1
    assert result['manual_review']
