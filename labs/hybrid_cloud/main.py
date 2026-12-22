"""Compile a site plan to Terraform JSON and a connectivity register."""
import json
import sys
from pathlib import Path
from ipaddress import IPv4Network
from itertools import combinations

def compile_plan(sites):
    if not {'aws', 'azure', 'sydney'} <= sites.keys():
        raise ValueError('Missing cloud or hub')
    nets = {k: IPv4Network(v) for k, v in sites.items()}
    for a, b in combinations(nets, 2):
        if nets[a].overlaps(nets[b]):
            raise ValueError(f'Overlap: {a}, {b}')
    for net in nets.values():
        if not net.subnet_of(IPv4Network('10.0.0.0/8')) or not 16 <= net.prefixlen <= 23:
            raise ValueError('Lab uses /16 through /23 inside 10/8')
    rg = {'name':'pilot-lab-au', 'location':'australiaeast'}
    tf = {
        'terraform':{'required_providers':{
            'aws':{'source':'hashicorp/aws','version':'~> 5.0'},
            'azurerm':{'source':'hashicorp/azurerm','version':'~> 4.0'}}},
        'provider':{'aws':{'region':'ap-southeast-2'},'azurerm':{'features':[{}]}},
        'resource':{
            'aws_vpc':{'hub':{'cidr_block':sites['aws'],'enable_dns_hostnames':True}},
            'aws_subnet':{}, 'azurerm_resource_group':{'lab':rg},
            'azurerm_virtual_network':{'hub':{
                'location':rg['location'],'name':'pilot-hub',
                'resource_group_name':'${azurerm_resource_group.lab.name}',
                'address_space':[sites['azure']]}},
            'azurerm_subnet':{}}}
    for i, role in enumerate(('apps','ops')):
        aws, azure = (str(list(nets[k].subnets(new_prefix=24))[i]) for k in ('aws','azure'))
        tf['resource']['aws_subnet'][role] = {
            'vpc_id':'${aws_vpc.hub.id}', 'cidr_block':aws,
            'availability_zone':'ap-southeast-2'+'ab'[i]}
        tf['resource']['azurerm_subnet'][role] = {
            'resource_group_name':'${azurerm_resource_group.lab.name}',
            'virtual_network_name':'${azurerm_virtual_network.hub.name}',
            'address_prefixes':[azure], 'name':role}
    links = [{'peer':name,'local_as':65000,'remote_as':65001+i,
              'import_only':sites[name],'export_only':sites['sydney']}
             for i,name in enumerate(sorted(set(nets)-{'sydney'}))]
    return tf, links

if __name__ == '__main__':
    tf, links = compile_plan(json.loads(Path(sys.argv[1]).read_text()))
    print(json.dumps(links,indent=2), file=sys.stderr)
    print(json.dumps(tf,indent=2))
